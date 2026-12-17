using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using Footlong;
using UnityEngine;
using UnityEngine.XR;

namespace PortTest
{
    // PlayStation VR2 on PC (experimental): adaptive triggers of the Sense controllers and the headset's vibration motor.
    //
    // Sony's PC software offers neither, and OpenXR has nothing for them. The only way in is the third-party "PSVR2
    // Toolkit" driver, which a player installs over Sony's SteamVR driver; it comes with a small library,
    // psvr2_toolkit_capi.dll, that an application calls:
    //   int  psvr2_toolkit_init()                       0 = connected
    //   bool psvr2_toolkit_get_driver_active()
    //   int  psvr2_toolkit_set_trigger_effect(uint8 controller (0 left, 1 right), const command*)   56-byte command
    //   int  psvr2_toolkit_set_hmd_rumble(uint8 hz)     0 = off, 10..25 Hz; no strength (needs a modified headset)
    //   void psvr2_toolkit_deinit()
    // Nothing of the toolkit is shipped with the game: the library is looked for where the toolkit puts it (the path
    // file it writes to the temp folder, then "PlayStation VR2 App\SteamVR_Plug-In\bin\win64" in the Steam libraries)
    // and loaded only when a headset is in use. Without it this class does nothing and the settings tab does not exist.
    //
    // The trigger command (the DualSense effect model, the same motor): mode int32, 4 unused bytes, 48 parameter bytes.
    //   0 off
    //   1 feedback      position 0-9, strength 0-8: the trigger pushes back from that position on
    //   2 weapon        start 2-7, end start+1..8, strength 0-8: resistance from start, gives way at end (a trigger break)
    //   3 vibration     position 0-9, amplitude 0-8, frequency Hz
    //   5 slope         start, end, start strength 1-8, end strength 1-8: resistance that grows along the pull
    // Positions are tenths of the trigger's travel. All calls go through a worker thread (the library waits on the
    // driver), and only when the wanted state changes, or when RecompPsvr2Triggers asks for an effect to be sent again.
    // Sending again: the toolkit's driver passes a command on to the controller only when it differs from the last one
    // it passed (TriggerEffectManager compares them), so an unchanged effect that something else replaced on the
    // controller is never put back by sending it once more. Sending again is therefore "off, then the effect" back to
    // back: the two normally land between two of the driver's reports to the controller (one every 10.7 ms), so only
    // the effect reaches it; at worst the off lasts one report. It is only done with the trigger at rest.
    //
    // Diagnostics (for testers with the hardware): psvr2_log.txt in the game's data folder records the search for the
    // library, every connection result and every command with its result code (RecompPsvr2Log).
    //   -pcvr-psvr2-test   once connected, play a fixed sequence instead of the game's effects: each trigger effect on
    //                      the left, then the right controller (2 s each), then the headset motor at 10, 15, 20 and
    //                      25 Hz (1 s each); every step is written to the log. Then the game's effects take over.
    public sealed class RecompPsvr2 : MonoBehaviour
    {
        public struct Effect : IEquatable<Effect>
        {
            public byte mode, a, b, c, d;

            public static Effect Off => default;
            public static Effect Feedback(int position, int strength) => strength <= 0 ? Off : new Effect { mode = 1, a = Zone(position, 0, 9), b = Zone(strength, 0, 8) };
            public static Effect Weapon(int start, int end, int strength)
            {
                if (strength <= 0) return Off;
                byte s = Zone(start, 2, 7);
                return new Effect { mode = 2, a = s, b = Zone(end, s + 1, 8), c = Zone(strength, 0, 8) };
            }
            public static Effect Vibration(int position, int amplitude, int hz) => amplitude <= 0 || hz <= 0 ? Off : new Effect { mode = 3, a = Zone(position, 0, 9), b = Zone(amplitude, 0, 8), c = Zone(hz, 1, 255) };
            public static Effect Slope(int start, int end, int startStrength, int endStrength)
            {
                if (endStrength <= 0) return Off;
                byte s = Zone(start, 0, 8);
                return new Effect { mode = 5, a = s, b = Zone(end, s + 1, 9), c = Zone(startStrength, 1, 8), d = Zone(endStrength, 1, 8) };
            }

            static byte Zone(int v, int min, int max) => (byte)Mathf.Clamp(v, min, max);

            public bool Equals(Effect o) => mode == o.mode && a == o.a && b == o.b && c == o.c && d == o.d;
            public override bool Equals(object o) => o is Effect e && Equals(e);
            public override int GetHashCode() => mode | a << 8 | b << 16 | c << 24;

            public void Encode(byte[] command)
            {
                Array.Clear(command, 0, CommandBytes);
                command[0] = mode;       // int32, little endian
                command[8] = a;
                command[9] = b;
                command[10] = c;
                command[11] = d;
            }

            public override string ToString()
            {
                switch (mode)
                {
                    case 0: return "off";
                    case 1: return $"feedback from {a} strength {b}";
                    case 2: return $"weapon {a}-{b} strength {c}";
                    case 3: return $"vibration at {a} amplitude {b} {c} Hz";
                    case 5: return $"slope {a}-{b} strength {c}-{d}";
                    default: return "mode " + mode;
                }
            }
        }

        public const int CommandBytes = 56;

        /// <summary>What talks to the driver: the toolkit's library, or a recorder in tests.</summary>
        public interface IBackend
        {
            /// <summary>Connect; false with a reason when the driver cannot be reached now.</summary>
            bool Connect(out string note);
            int SetTrigger(int controller, byte[] command);
            /// <summary>Make the driver apply this (unchanged) command to the controller again.</summary>
            int SetTriggerAgain(int controller, byte[] command);
            int SetRumble(byte hz);
            void Close();
        }

        /// <summary>Test seam: used instead of the toolkit's library (set before the first frame, or call Restart).</summary>
        public static IBackend TestBackend;

        /// <summary>True while the toolkit's driver is connected: the settings tab exists and effects are sent.</summary>
        public static bool Available { get; private set; }

        public static string Status { get; private set; } = "not looked for";

        public static event Action AvailabilityChanged;

        static RecompPsvr2 instance;
        static bool reasonLogged;
        static readonly object gate = new object();
        static Thread worker;
        static volatile bool stop;
        static readonly AutoResetEvent wake = new AutoResetEvent(false);
        static IBackend backend;
        static volatile bool connected;
        static volatile string workerStatus = "starting";
        static string lastNote;
        static bool haveLoggedSettings, loggedTriggers, loggedRumble;
        static float loggedTriggerStrength, loggedRumbleStrength;
        static bool testWanted;
        static float devicesLoggedAt = -1f;
        static System.Collections.IEnumerator testRun;
        // wanted (main thread writes, worker reads under the lock)
        static Effect wantLeft, wantRight;
        static byte wantRumble;
        static readonly string[] againWhy = new string[2];     // send this controller's effect again, and why (null: no)
        static readonly bool[] againQuiet = new bool[2];       // ... without a log line

        public static Effect WantedLeft { get { lock (gate) return wantLeft; } }
        public static Effect WantedRight { get { lock (gate) return wantRight; } }
        public static int WantedRumbleHz { get { lock (gate) return wantRumble; } }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (instance != null) return;
            var go = new GameObject("Recomp.Psvr2");
            DontDestroyOnLoad(go);
            instance = go.AddComponent<RecompPsvr2>();
            Application.quitting += Shutdown;
            Restart();
        }

        /// <summary>Drop the connection and look again (tests: after setting TestBackend).</summary>
        public static void Restart()
        {
            Shutdown();
            stop = false;
            connected = false;
            Available = false;
            bool wanted = TestBackend != null || (XRSettings.isDeviceActive && Array.IndexOf(Environment.GetCommandLineArgs(), "-pcvr-no-psvr2") < 0);
            if (!wanted)
            {
                Status = workerStatus = TestBackend == null && !XRSettings.isDeviceActive ? "no headset in use" : "switched off (-pcvr-no-psvr2)";
                return;
            }
            backend = TestBackend ?? new ToolkitBackend();
            workerStatus = "looking for the PSVR2 Toolkit";
            if (TestBackend == null)
            {
                RecompPsvr2Log.Begin();
                var st = RecompSettings.Current;
                RecompPsvr2Log.Line($"settings: adaptive triggers {(st.psvr2Triggers ? "on" : "off")} strength {st.psvr2TriggerStrength}%, headset vibration {(st.psvr2Rumble ? "on" : "off")} strength {st.psvr2RumbleStrength}%");
                haveLoggedSettings = true;
                loggedTriggers = st.psvr2Triggers;
                loggedTriggerStrength = st.psvr2TriggerStrength;
                loggedRumble = st.psvr2Rumble;
                loggedRumbleStrength = st.psvr2RumbleStrength;
                testWanted = Array.IndexOf(Environment.GetCommandLineArgs(), "-pcvr-psvr2-test") >= 0;
                devicesLoggedAt = -1f;
            }
            worker = new Thread(Work) { IsBackground = true, Name = "Recomp.Psvr2" };
            worker.Start();
        }

        static void Shutdown()
        {
            var t = worker;
            if (t == null) return;
            stop = true;
            wake.Set();
            if (!t.Join(1500)) Debug.Log("[Recomp] psvr2: the driver did not answer while closing");
            worker = null;
        }

        static void Work()
        {
            var cmd = new byte[CommandBytes];
            Effect sentLeft = default, sentRight = default;
            byte sentRumble = 0;
            bool dirtyAll = false;
            int failures = 0;
            DateTime nextTry = DateTime.MinValue;
            int retrySec = 5;
            var b = backend;
            bool isTest = TestBackend != null;
            while (!stop)
            {
                if (!connected)
                {
                    if (DateTime.UtcNow >= nextTry)
                    {
                        string note;
                        bool ok;
                        try { ok = b.Connect(out note); }
                        catch (Exception ex) { ok = false; note = ex.GetType().Name + ": " + ex.Message; }
                        workerStatus = ok ? "connected" : note;
                        if (note != lastNote)
                        {
                            lastNote = note;
                            RecompPsvr2Log.Line((ok ? "CONNECTED: " : "not connected: ") + note);
                        }
                        if (ok)
                        {
                            connected = true;
                            dirtyAll = true;
                            failures = 0;
                            retrySec = 5;
                        }
                        else if (!isTest)
                        {
                            string sysName = RecompSenseThumb.SystemName;
                            if (sysName != null && !RecompSenseThumb.IsSenseSystemName(sysName))
                            {
                                // Confirmed non-PSVR2 headset: stop polling Steam libraries/registry forever.
                                while (!stop) wake.WaitOne(1000);
                                break;
                            }
                            nextTry = DateTime.UtcNow.AddSeconds(retrySec);
                            retrySec = retrySec < 30 ? retrySec * 2 : 60;
                        }
                        else nextTry = DateTime.UtcNow.AddSeconds(5);
                    }
                    if (!connected) { wake.WaitOne(1000); continue; }
                }
                Effect l, r;
                byte hz;
                string againL, againR;
                bool quietL, quietR;
                lock (gate)
                {
                    l = wantLeft; r = wantRight; hz = wantRumble;
                    againL = againWhy[0]; againR = againWhy[1]; quietL = againQuiet[0]; quietR = againQuiet[1];
                    againWhy[0] = againWhy[1] = null;
                }
                try
                {
                    int rc = 0;
                    if (dirtyAll || !l.Equals(sentLeft)) { l.Encode(cmd); int r1 = b.SetTrigger(0, cmd); rc |= r1; sentLeft = l; RecompPsvr2Log.Line($"send left trigger: {l} -> result {r1}"); }
                    else if (againL != null && l.mode != 0) { l.Encode(cmd); int r1 = b.SetTriggerAgain(0, cmd); rc |= r1; if (!quietL) RecompPsvr2Log.Line($"send left trigger again ({againL}): {l} -> result {r1}"); }
                    if (dirtyAll || !r.Equals(sentRight)) { r.Encode(cmd); int r2 = b.SetTrigger(1, cmd); rc |= r2; sentRight = r; RecompPsvr2Log.Line($"send right trigger: {r} -> result {r2}"); }
                    else if (againR != null && r.mode != 0) { r.Encode(cmd); int r2 = b.SetTriggerAgain(1, cmd); rc |= r2; if (!quietR) RecompPsvr2Log.Line($"send right trigger again ({againR}): {r} -> result {r2}"); }
                    if (dirtyAll || hz != sentRumble) { int r3 = b.SetRumble(hz); rc |= r3; sentRumble = hz; RecompPsvr2Log.Line($"send headset motor: {(hz == 0 ? "off" : hz + " Hz")} -> result {r3}"); }
                    dirtyAll = false;
                    failures = rc != 0 ? failures + 1 : 0;
                }
                catch (Exception ex)
                {
                    failures = 100;
                    workerStatus = "stopped: " + ex.GetType().Name + ": " + ex.Message;
                    RecompPsvr2Log.Line("EXCEPTION while sending: " + ex);
                }
                if (failures >= 20)
                {
                    // the driver went away (SteamVR closed, headset off): close and look again later
                    if (!workerStatus.StartsWith("stopped")) workerStatus = "the driver stopped answering";
                    RecompPsvr2Log.Line("connection dropped after 20 failed sends in a row: " + workerStatus + " (looking again in 5 s)");
                    lastNote = null;
                    try { b.Close(); } catch (Exception) { }
                    connected = false;
                    nextTry = DateTime.UtcNow.AddSeconds(5);
                    continue;
                }
                wake.WaitOne(250);
            }
            if (connected)
            {
                try
                {
                    Effect.Off.Encode(cmd);
                    b.SetTrigger(0, cmd);
                    b.SetTrigger(1, cmd);
                    b.SetRumble(0);
                    b.Close();
                }
                catch (Exception) { }
                connected = false;
            }
        }

        /// <summary>What the triggers and the headset motor should do now (main thread). Sent when it differs from what was sent.</summary>
        public static void Want(Effect left, Effect right, int rumbleHz)
        {
            byte hz = rumbleHz <= 0 ? (byte)0 : (byte)Mathf.Clamp(rumbleHz, 10, 25);
            bool changed;
            lock (gate)
            {
                changed = !left.Equals(wantLeft) || !right.Equals(wantRight) || hz != wantRumble;
                wantLeft = left;
                wantRight = right;
                wantRumble = hz;
            }
            if (changed) wake.Set();
        }

        /// <summary>Send a controller's wanted effect again although it has not changed (main thread; nothing is sent
        /// while it is off, or when it changes before the worker gets to it). quiet: no log line.</summary>
        public static void SendAgain(int controller, string why, bool quiet = false)
        {
            if (controller < 0 || controller > 1) return;
            lock (gate)
            {
                againWhy[controller] = why ?? "asked";
                againQuiet[controller] = quiet;
            }
            wake.Set();
        }

        void Update()
        {
            // the headset's display starts after the first scene has loaded (Install ran before it and found "no
            // headset in use"): begin looking for the toolkit as soon as the headset is in use
            if (worker == null && TestBackend == null && workerStatus == "no headset in use" && XRSettings.isDeviceActive)
            {
                Debug.Log("[Recomp] psvr2: the headset is in use now; looking for the PSVR2 Toolkit");
                Restart();
            }
            bool now = connected;
            string status = workerStatus;
            if (now != Available || status != Status)
            {
                bool flipped = now != Available;
                Available = now;
                Status = status;
                if (flipped)
                {
                    Debug.Log("[Recomp] psvr2: " + (now ? "PSVR2 Toolkit driver connected: adaptive triggers and headset vibration available" : "driver not connected: " + status));
                    try { AvailabilityChanged?.Invoke(); } catch (Exception ex) { Debug.LogException(ex); }
                }
                else if (!now && !reasonLogged && status != "looking for the PSVR2 Toolkit")
                {
                    // never connected: say once in the game's log why the PSVR2 tab is not there (details: psvr2_log.txt)
                    reasonLogged = true;
                    Debug.Log("[Recomp] psvr2: not available: " + status + " (details: " + (RecompPsvr2Log.Path ?? "psvr2_log.txt") + ")");
                }
            }
            if (RecompPsvr2Log.Open)
            {
                // the devices the runtime reports are often not there yet at start: write them once, 10 s in
                if (devicesLoggedAt < 0f && Time.realtimeSinceStartup > 10f)
                {
                    devicesLoggedAt = Time.realtimeSinceStartup;
                    RecompPsvr2Log.Line("XR after start-up: " + RecompPsvr2Log.XrSummary());
                }
                var c = RecompSettings.Current;
                if (!haveLoggedSettings || c.psvr2Triggers != loggedTriggers || c.psvr2TriggerStrength != loggedTriggerStrength
                    || c.psvr2Rumble != loggedRumble || c.psvr2RumbleStrength != loggedRumbleStrength)
                {
                    haveLoggedSettings = true;
                    loggedTriggers = c.psvr2Triggers;
                    loggedTriggerStrength = c.psvr2TriggerStrength;
                    loggedRumble = c.psvr2Rumble;
                    loggedRumbleStrength = c.psvr2RumbleStrength;
                    RecompPsvr2Log.Line($"settings changed: adaptive triggers {(c.psvr2Triggers ? "on" : "off")} strength {c.psvr2TriggerStrength}%, headset vibration {(c.psvr2Rumble ? "on" : "off")} strength {c.psvr2RumbleStrength}%");
                }
            }
            if (!now)
            {
                RecompPsvr2Triggers.Idle();
                testRun = null;
                return;
            }
            if (testWanted && testRun == null)
            {
                testWanted = false;
                testRun = TestSequence();
            }
            if (testRun != null)
            {
                if (!testRun.MoveNext()) testRun = null;
                return;
            }
            var s = RecompSettings.Current;
            RecompPsvr2Triggers.Tick(s.psvr2Triggers, s.psvr2TriggerStrength / 100f, s.psvr2Rumble, s.psvr2RumbleStrength / 100f);
        }

        // -pcvr-psvr2-test: every effect in turn, so a tester can say which ones they felt (each step is in the log)
        static System.Collections.IEnumerator TestSequence()
        {
            RecompPsvr2Log.Line("TEST SEQUENCE (-pcvr-psvr2-test): starts in 5 s. Hold both controllers and pull each trigger slowly through its travel during every step.");
            float until = Time.realtimeSinceStartup + 5f;
            while (Time.realtimeSinceStartup < until) yield return null;
            var steps = new (string name, Effect effect)[]
            {
                ("feedback: pushes back from position 3 on, strength 8 (a hard stop about a third of the way)", Effect.Feedback(3, 8)),
                ("weapon: resistance from position 4, gives way at 6, strength 8 (a wall that breaks, like a gun trigger)", Effect.Weapon(4, 6, 8)),
                ("weapon, weak: the same at strength 2", Effect.Weapon(4, 6, 2)),
                ("slope: resistance growing from position 1 to 8, strength 2 to 8 (a long heavy pull)", Effect.Slope(1, 8, 2, 8)),
                ("vibration: from position 2 on, amplitude 8, 20 Hz (buzzes while the trigger is pulled)", Effect.Vibration(2, 8, 20)),
                ("off: no resistance", Effect.Off),
            };
            for (int hand = 0; hand < 2; hand++)
            {
                foreach (var step in steps)
                {
                    RecompPsvr2Log.Line($"TEST {(hand == 0 ? "LEFT" : "RIGHT")} controller, 2 s: {step.name}");
                    Want(hand == 0 ? step.effect : Effect.Off, hand == 1 ? step.effect : Effect.Off, 0);
                    until = Time.realtimeSinceStartup + 2f;
                    while (Time.realtimeSinceStartup < until) yield return null;
                }
            }
            foreach (int hz in new[] { 10, 15, 20, 25 })
            {
                RecompPsvr2Log.Line($"TEST headset motor, 1 s at {hz} Hz (needs a headset modified as the toolkit describes)");
                Want(Effect.Off, Effect.Off, hz);
                until = Time.realtimeSinceStartup + 1f;
                while (Time.realtimeSinceStartup < until) yield return null;
                Want(Effect.Off, Effect.Off, 0);
                until = Time.realtimeSinceStartup + 0.5f;
                while (Time.realtimeSinceStartup < until) yield return null;
            }
            RecompPsvr2Log.Line("TEST SEQUENCE done: the game's own effects from here on");
        }

        // ------------------------------------------------------------------ the toolkit's library

        sealed class ToolkitBackend : IBackend
        {
            [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
            static extern IntPtr LoadLibraryExW(string path, IntPtr file, uint flags);

            [DllImport("kernel32.dll", CharSet = CharSet.Ansi, SetLastError = true)]
            static extern IntPtr GetProcAddress(IntPtr module, string name);

            [DllImport("advapi32.dll", CharSet = CharSet.Unicode)]
            static extern int RegGetValueW(IntPtr key, string subKey, string value, uint flags, IntPtr type, StringBuilder data, ref uint size);

            [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
            delegate int InitFn();

            [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
            delegate void DeinitFn();

            [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
            [return: MarshalAs(UnmanagedType.I1)]
            delegate bool ActiveFn();

            [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
            delegate int TriggerFn(byte controller, byte[] command);

            [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
            delegate int RumbleFn(byte hz);

            const string Library = "psvr2_toolkit_capi.dll";
            IntPtr module;
            string libraryPath;
            InitFn init;
            DeinitFn deinit;
            ActiveFn active;
            TriggerFn trigger;
            RumbleFn rumble;
            bool inited;
            bool searchLogged;

            T Fn<T>(string name) where T : Delegate
            {
                IntPtr p = GetProcAddress(module, name);
                if (p == IntPtr.Zero) throw new InvalidOperationException(name + " not in " + Library + " (another toolkit version?)");
                return Marshal.GetDelegateForFunctionPointer<T>(p);
            }

            public bool Connect(out string note)
            {
                if (module == IntPtr.Zero)
                {
                    libraryPath = Find(out string looked, !searchLogged);
                    searchLogged = true;
                    if (libraryPath == null) { note = "PSVR2 Toolkit not found (" + looked + ")"; return false; }
                    try
                    {
                        var fi = new FileInfo(libraryPath);
                        RecompPsvr2Log.Line($"library: {libraryPath}, {fi.Length} bytes, modified {fi.LastWriteTimeUtc:yyyy-MM-dd HH:mm} UTC");
                        string dir = Path.GetDirectoryName(libraryPath);
                        foreach (var other in new[] { "driver_playstation_vr2.dll", "driver_playstation_vr2_orig.dll", "libcrossipc.dll", "libusb-1.0.dll" })
                        {
                            var o = new FileInfo(Path.Combine(dir, other));
                            RecompPsvr2Log.Line(o.Exists ? $"  beside it: {other}, {o.Length} bytes, modified {o.LastWriteTimeUtc:yyyy-MM-dd HH:mm} UTC" : $"  beside it: {other} is NOT there");
                        }
                    }
                    catch (Exception ex) { RecompPsvr2Log.Line("library details not readable: " + ex.Message); }
                    module = LoadLibraryExW(libraryPath, IntPtr.Zero, 0x8);   // LOAD_WITH_ALTERED_SEARCH_PATH: its own folder first
                    if (module == IntPtr.Zero) { note = $"could not load {libraryPath} (Windows error {Marshal.GetLastWin32Error()})"; libraryPath = null; return false; }
                    RecompPsvr2Log.Line("library loaded; looking up its five functions");
                    init = Fn<InitFn>("psvr2_toolkit_init");
                    deinit = Fn<DeinitFn>("psvr2_toolkit_deinit");
                    active = Fn<ActiveFn>("psvr2_toolkit_get_driver_active");
                    trigger = Fn<TriggerFn>("psvr2_toolkit_set_trigger_effect");
                    rumble = Fn<RumbleFn>("psvr2_toolkit_set_hmd_rumble");
                }
                if (!inited)
                {
                    int rc = init();
                    if (rc != 0) { note = $"PSVR2 Toolkit: init answered {rc} ({Meaning(rc)})"; return false; }
                    RecompPsvr2Log.Line("psvr2_toolkit_init answered 0 (ok)");
                    inited = true;
                }
                if (!active())
                {
                    note = "PSVR2 Toolkit found, its driver is not active (no PSVR2 headset in SteamVR)";
                    return false;
                }
                note = "connected (" + libraryPath + ")";
                return true;
            }

            static string Meaning(int rc)
            {
                switch (rc)
                {
                    case -1: return "driver not active";
                    case -2: return "no free slot";
                    case -3: return "timeout";
                    case -4: return "invalid parameter";
                    default: return "unknown";
                }
            }

            public int SetTrigger(int controller, byte[] command) => trigger((byte)controller, command);

            readonly byte[] offCommand = new byte[CommandBytes];

            // the driver passes on only a command that differs from its last one: off first, then the effect
            public int SetTriggerAgain(int controller, byte[] command)
            {
                int rc = trigger((byte)controller, offCommand);
                return rc != 0 ? rc : trigger((byte)controller, command);
            }

            public int SetRumble(byte hz)
            {
                int rc = rumble(hz);
                return rc == -4 ? 0 : rc;   // "invalid parameter" is not the driver going away
            }

            public void Close()
            {
                if (inited)
                {
                    inited = false;
                    deinit();
                }
            }

            // where the toolkit's library is: the path file the toolkit's own loader reads, then the Steam libraries
            static string Find(out string looked, bool logDetails)
            {
                var tried = new List<string>();
                try
                {
                    string pathFile = Path.Combine(Path.GetTempPath(), "psvr2tk_capi_path.txt");
                    tried.Add(pathFile);
                    if (logDetails) RecompPsvr2Log.Line("looking for the path file the toolkit writes: " + pathFile + (File.Exists(pathFile) ? " (there)" : " (not there)"));
                    if (File.Exists(pathFile))
                    {
                        string p = File.ReadAllText(pathFile).Trim().Trim('"');
                        if (Directory.Exists(p)) p = Path.Combine(p, Library);
                        if (File.Exists(p)) { looked = p; return p; }
                    }
                }
                catch (Exception) { }
                const string relative = @"steamapps\common\PlayStation VR2 App\SteamVR_Plug-In\bin\win64";
                var roots = new List<string>();
                void Add(string r) { if (!string.IsNullOrEmpty(r) && !roots.Contains(r)) roots.Add(r); }
                Add(Reg(new IntPtr(unchecked((int)0x80000001)), @"Software\Valve\Steam", "SteamPath"));                    // HKCU
                Add(Reg(new IntPtr(unchecked((int)0x80000002)), @"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"));      // HKLM
                Add(Reg(new IntPtr(unchecked((int)0x80000002)), @"SOFTWARE\Valve\Steam", "InstallPath"));
                try { Add(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86), "Steam")); } catch (Exception) { }   // Steam's default place
                foreach (var root in roots.ToArray())
                {
                    try
                    {
                        string vdf = Path.Combine(root.Replace('/', '\\'), @"steamapps\libraryfolders.vdf");
                        if (!File.Exists(vdf)) continue;
                        foreach (Match m in Regex.Matches(File.ReadAllText(vdf), "\"path\"\\s+\"([^\"]+)\"")) Add(m.Groups[1].Value.Replace(@"\\", @"\"));
                    }
                    catch (Exception) { }
                }
                foreach (var root in roots)
                {
                    try
                    {
                        string p = Path.Combine(Path.Combine(root.Replace('/', '\\'), relative), Library);
                        tried.Add(p);
                        if (logDetails) RecompPsvr2Log.Line("looking in a Steam library: " + p + (File.Exists(p) ? " (there)" : " (not there)"));
                        if (File.Exists(p)) { looked = p; return p; }
                    }
                    catch (Exception) { }
                }
                looked = "looked in " + tried.Count + " places";
                return null;
            }

            static string Reg(IntPtr hive, string key, string value)
            {
                try
                {
                    var sb = new StringBuilder(1024);
                    uint size = (uint)(sb.Capacity * 2);
                    return RegGetValueW(hive, key, value, 0x2 /* RRF_RT_REG_SZ */, IntPtr.Zero, sb, ref size) == 0 ? sb.ToString() : null;
                }
                catch (Exception)
                {
                    return null;
                }
            }
        }
    }
}
