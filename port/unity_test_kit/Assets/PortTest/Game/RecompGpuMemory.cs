using System;
using System.Globalization;
using System.Runtime.InteropServices;
using System.Text;
using UnityEngine;

namespace PortTest
{
    // PORT (wp-recomp) - NOT recovered code: how full the graphics card's memory is (a PC-only matter).
    //
    // WHERE THE NUMBERS COME FROM: Windows' own accounting, through DXGI: IDXGIAdapter3.QueryVideoMemoryInfo for the
    //   adapter the game renders on (matched by PCI vendor and device id). It counts this process's graphics memory
    //   whatever API made it, so a Vulkan game is counted too; Unity's Vulkan back end reads the same per-process
    //   figures through VK_EXT_memory_budget, but does not hand them to scripts.
    //     dedicated used    this process's allocations in the card's own memory (the "local" segment group)
    //     budget            how much of the card's memory Windows lets this process use now; it shrinks when other
    //                       programs (the VR runtime's compositor, a video encoder, a browser) take card memory
    //     shared used       this process's graphics allocations in system memory (the "non-local" segment group): some
    //                       is normal (uploads); a jump means resources were moved out of the card's memory
    //     card              the card's dedicated memory (DXGI_ADAPTER_DESC1.DedicatedVideoMemory)
    //   All memory of the card in use by every program is not here: the debug start's sampler
    //   (debug_<stamp>_gpu.csv, Windows' "GPU Adapter Memory" counters) records that every 2 s.
    // THE ENGINE'S OWN SIGNAL: when the card is full Unity's Vulkan back end writes "Vulkan - Suboptimal memory type
    //   used for buffer/image because of low memory" to the engine log only. Those lines do not reach
    //   Application.logMessageReceived (a player's bundle had thousands of them in the engine log and none in the
    //   game's own log, which is written from that callback), so they cannot be counted here; the launcher's log zip
    //   counts them in the engine log (gui.py graphics_memory_facts).
    // ONE LINE PER SESSION, in every mode: "[Recomp] Graphics memory is full. The game uses U MB of its B MB budget on
    //   this C MB card. ..." the first time the dedicated use reaches FullFraction of the budget. Checked every
    //   NormalPollSeconds from RecompRuntime's Update until it has been written (one DXGI query; no allocation), and at
    //   every debug heartbeat; both on the main thread, and the flag is claimed atomically before the line is written,
    //   so it is written once even if a check ever ran elsewhere.
    // AT START, in every mode: "[Recomp] Graphics memory: <card> with C MB. ..." (the launcher's zip reads the size).
    // AFTER A GRAPHICS CHANGE, in every mode: "[Recomp] Graphics memory after Texture Quality Quarter Res: U MB of B MB
    //   budget." AfterSeconds after Texture Quality, Render Scale, or Anti-Aliasing changed in Recomp Graphics
    //   (RecompGraphics.Apply calls AfterChange). Changes within that time make one line that names each setting's last
    //   value; at most AfterLinesMost lines per session. Written from Tick (one DXGI query per line, nothing per frame).
    // Player-facing text (these lines, and what the launcher's zip says of them): short plain sentences.
    // DEBUG MODE (RecompDebugLog's heartbeat, once a second): "gpu memory dedicated U / budget B MB (P%), shared S MB,
    //   card C MB".
    // Nothing here throws into the game: every native call is guarded; when DXGI cannot be used the reason is logged
    //   once and it is never asked again.
    public static class RecompGpuMemory
    {
        public const double FullFraction = 0.95;
        const float NormalPollSeconds = 5f;
        const int LocalGroup = 0, NonLocalGroup = 1;   // DXGI_MEMORY_SEGMENT_GROUP

        // the probe: a lower threshold, so the one-time line can be seen on a PC with room to spare (< 0: FullFraction)
        internal static double TestFullFraction = -1;

        public struct Sample
        {
            public bool Valid;
            public ulong Budget, Used, SharedBudget, SharedUsed;
        }

        public static bool Available => adapter != IntPtr.Zero && !disabled;
        public static string CardName { get; private set; } = "";
        public static long CardMB { get; private set; }
        public static string Unavailable { get; private set; }
        public static bool FullLineWritten => fullClaimed != 0;
        public static string FullLine { get; private set; }
        public static Sample Last;

        static bool booted, disabled;
        static int fullClaimed;
        static IntPtr adapter;
        static QueryVideoMemoryInfoFn query;
        static float nextPoll;
        static readonly object dxgiGate = new object();
        static int pollInFlight;
        static volatile string pendingFullLog;

        [StructLayout(LayoutKind.Sequential)]
        struct VideoMemoryInfo { public ulong Budget, CurrentUsage, AvailableForReservation, CurrentReservation; }

        [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate int QueryInterfaceFn(IntPtr self, ref Guid iid, out IntPtr obj);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate uint ReleaseFn(IntPtr self);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate int EnumAdapters1Fn(IntPtr self, uint index, out IntPtr adapter);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate int GetDesc1Fn(IntPtr self, IntPtr desc);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate int QueryVideoMemoryInfoFn(IntPtr self, uint node, int group, out VideoMemoryInfo info);

        [DllImport("dxgi.dll")] static extern int CreateDXGIFactory1(ref Guid iid, out IntPtr factory);

        static readonly Guid IidFactory1 = new Guid("770aae78-f26f-4dba-a829-253c83d1b387");
        static readonly Guid IidAdapter3 = new Guid("645967a4-1392-4310-a798-8053ce3e93fd");

        // vtable slots: IUnknown 0-2, IDXGIObject 3-6, IDXGIFactory 7-11, IDXGIFactory1 12 EnumAdapters1;
        // IDXGIAdapter 7-9, IDXGIAdapter1 10 GetDesc1, IDXGIAdapter2 11, IDXGIAdapter3 12-17 (14 QueryVideoMemoryInfo)
        static T Slot<T>(IntPtr obj, int index) where T : class
        {
            IntPtr vtable = Marshal.ReadIntPtr(obj);
            return Marshal.GetDelegateForFunctionPointer(Marshal.ReadIntPtr(vtable, index * IntPtr.Size), typeof(T)) as T;
        }

        static void Release(IntPtr obj)
        {
            if (obj != IntPtr.Zero) try { Slot<ReleaseFn>(obj, 2)(obj); } catch (Exception) { }
        }

        // ============================================================================================ start
        public static void Boot()
        {
            if (booted) return;
            booted = true;
            try { Open(); }
            catch (Exception e) { Disable("DXGI not usable: " + e.GetType().Name); }
            var s = Read();
            long unityMB = 0;
            try { unityMB = SystemInfo.graphicsMemorySize; } catch (Exception) { }
            if (s.Valid)
                Debug.Log(StartLine(CardName, CardMB, MB(s.Budget), MB(s.Used)));
            else
                Debug.Log($"[Recomp] Graphics memory: a card with {unityMB} MB. The game cannot measure its use. {Cap(Unavailable ?? "no reading")}.");
            nextPoll = Time.realtimeSinceStartup + NormalPollSeconds;
        }

        static void Open()
        {
            int vendor = SystemInfo.graphicsDeviceVendorID, device = SystemInfo.graphicsDeviceID;
            Guid iid = IidFactory1;
            if (CreateDXGIFactory1(ref iid, out IntPtr factory) < 0 || factory == IntPtr.Zero) { Disable("CreateDXGIFactory1 failed"); return; }
            try
            {
                var enumAdapters = Slot<EnumAdapters1Fn>(factory, 12);
                IntPtr desc = Marshal.AllocHGlobal(512);
                try
                {
                    for (uint i = 0; i < 16; i++)
                    {
                        if (enumAdapters(factory, i, out IntPtr a) < 0 || a == IntPtr.Zero) break;
                        try
                        {
                            for (int k = 0; k < 512; k += 8) Marshal.WriteInt64(desc, k, 0);
                            if (Slot<GetDesc1Fn>(a, 10)(a, desc) < 0) continue;
                            // DXGI_ADAPTER_DESC1: Description WCHAR[128] @0, VendorId @256, DeviceId @260, ...,
                            // DedicatedVideoMemory SIZE_T @272, ..., Flags @304 (2 = software adapter)
                            int v = Marshal.ReadInt32(desc, 256), d = Marshal.ReadInt32(desc, 260), flags = Marshal.ReadInt32(desc, 304);
                            if ((flags & 2) != 0 || v != vendor || d != device) continue;
                            Guid i3 = IidAdapter3;
                            if (Slot<QueryInterfaceFn>(a, 0)(a, ref i3, out IntPtr a3) < 0 || a3 == IntPtr.Zero) { Disable("the adapter has no IDXGIAdapter3, which needs Windows 10 or later"); return; }
                            adapter = a3;
                            query = Slot<QueryVideoMemoryInfoFn>(a3, 14);
                            CardName = (Marshal.PtrToStringUni(desc, 128) ?? "").TrimEnd('\0').Trim();
                            CardMB = (long)((ulong)Marshal.ReadInt64(desc, 272) >> 20);
                            return;
                        }
                        finally { Release(a); }   // the IDXGIAdapter3 reference (QueryInterface) is the one kept
                    }
                }
                finally { Marshal.FreeHGlobal(desc); }
                Disable($"no DXGI adapter matches the card the game renders on, {vendor:X4}:{device:X4}");
            }
            finally { Release(factory); }
        }

        static void Disable(string why)
        {
            if (disabled) return;
            disabled = true;
            Unavailable = why;
            if (booted && adapter != IntPtr.Zero) Debug.Log("[Recomp] Graphics memory: no longer measured. " + Cap(why) + ".");
        }

        static long MB(ulong bytes) => (long)(bytes >> 20);

        static string Cap(string t) => string.IsNullOrEmpty(t) ? t : char.ToUpperInvariant(t[0]) + t.Substring(1);

        // ============================================================================================ reading
        public static Sample Read()
        {
            var s = new Sample();
            if (adapter == IntPtr.Zero || disabled || query == null) return s;
            try
            {
                VideoMemoryInfo local, shared;
                lock (dxgiGate)
                {
                    if (adapter == IntPtr.Zero || disabled || query == null) return s;
                    if (query(adapter, 0, LocalGroup, out local) < 0) { Disable("QueryVideoMemoryInfo failed"); return s; }
                    query(adapter, 0, NonLocalGroup, out shared);
                }
                s.Valid = true;
                s.Budget = local.Budget;
                s.Used = local.CurrentUsage;
                s.SharedBudget = shared.Budget;
                s.SharedUsed = shared.CurrentUsage;
                Last = s;
            }
            catch (Exception e) { Disable("QueryVideoMemoryInfo threw " + e.GetType().Name); }
            return s;
        }

        // the one line per session, the first time the dedicated use reaches the threshold
        static void Check(Sample s)
        {
            if (fullClaimed != 0 || !s.Valid || s.Budget == 0) return;
            double limit = TestFullFraction >= 0 ? TestFullFraction : FullFraction;
            if (s.Used < s.Budget * limit) return;
            if (System.Threading.Interlocked.CompareExchange(ref fullClaimed, 1, 0) != 0) return;   // once per session
            FullLine = FullText(MB(s.Used), MB(s.Budget), CardMB);
            Debug.LogWarning(FullLine);
        }

        static void CheckAsync(Sample s)
        {
            if (fullClaimed != 0 || !s.Valid || s.Budget == 0) return;
            double limit = TestFullFraction >= 0 ? TestFullFraction : FullFraction;
            if (s.Used < s.Budget * limit) return;
            if (System.Threading.Interlocked.CompareExchange(ref fullClaimed, 1, 0) != 0) return;
            string line = FullText(MB(s.Used), MB(s.Budget), CardMB);
            FullLine = line;
            pendingFullLog = line;
        }

        public const string StartPrefix = "[Recomp] Graphics memory: ";
        public const string FullPrefix = "[Recomp] Graphics memory is full. ";

        internal static string StartLine(string card, long cardMB, long budgetMB, long usedMB) =>
            $"{StartPrefix}{(string.IsNullOrEmpty(card) ? "a card" : card)} with {cardMB} MB. The game's budget is {budgetMB} MB. It uses {usedMB} MB now.";

        internal static string FullText(long usedMB, long budgetMB, long cardMB) =>
            $"{FullPrefix}The game uses {usedMB} MB of its {budgetMB} MB budget on this {cardMB} MB card. The picture may slow down or freeze. Texture Quality in Recomp Graphics can lower it.";

        // ============================================================================================ after a change
        public const string AfterPrefix = "[Recomp] Graphics memory after ";
        public const float AfterSeconds = 5f;
        public const int AfterLinesMost = 20;

        public static int AfterLines { get; private set; }
        public static string AfterLine { get; private set; }

        static readonly System.Collections.Generic.List<string> afterSettings = new System.Collections.Generic.List<string>();
        static readonly System.Collections.Generic.List<string> afterValues = new System.Collections.Generic.List<string>();
        static float afterAt = -1f;

        // a Recomp Graphics setting changed (main thread, RecompGraphics.Apply): one line AfterSeconds after the last change
        public static void AfterChange(string setting, string value)
        {
            if (AfterLines >= AfterLinesMost || disabled || adapter == IntPtr.Zero) return;
            int i = afterSettings.IndexOf(setting);
            if (i >= 0) afterValues[i] = value;
            else { afterSettings.Add(setting); afterValues.Add(value); }
            afterAt = Time.realtimeSinceStartup + AfterSeconds;
        }

        static void WriteAfter()
        {
            afterAt = -1f;
            var parts = new string[afterSettings.Count];
            for (int i = 0; i < parts.Length; i++) parts[i] = afterSettings[i] + " " + afterValues[i];
            afterSettings.Clear();
            afterValues.Clear();
            var s = Read();
            if (!s.Valid || parts.Length == 0) return;
            AfterLines++;
            AfterLine = AfterText(parts, MB(s.Used), MB(s.Budget));
            Debug.Log(AfterLine);
            Check(s);
        }

        internal static string AfterText(string[] changes, long usedMB, long budgetMB)
        {
            string what = changes.Length <= 2 ? string.Join(" and ", changes)
                : string.Join(", ", changes, 0, changes.Length - 1) + ", and " + changes[changes.Length - 1];
            return $"{AfterPrefix}{what}: {usedMB} MB of {budgetMB} MB budget.";
        }

        // every frame from RecompRuntime.Update: a query every NormalPollSeconds until the full line is written, and the
        // line after a change when it is due
        public static void Tick()
        {
            string logNow = System.Threading.Interlocked.Exchange(ref pendingFullLog, null);
            if (logNow != null) Debug.LogWarning(logNow);
            if (disabled || adapter == IntPtr.Zero) return;
            float now = Time.realtimeSinceStartup;
            if (afterAt >= 0f && now >= afterAt) WriteAfter();
            if (FullLineWritten || now < nextPoll) return;
            nextPoll = now + NormalPollSeconds;
            if (TestFullFraction >= 0)
            {
                Check(Read());
                return;
            }
            if (System.Threading.Interlocked.CompareExchange(ref pollInFlight, 1, 0) == 0)
            {
                System.Threading.ThreadPool.QueueUserWorkItem(_ =>
                {
                    try { CheckAsync(Read()); }
                    finally { System.Threading.Interlocked.Exchange(ref pollInFlight, 0); }
                });
            }
        }

        // the debug heartbeat's part (once a second)
        public static void AppendHeartbeat(StringBuilder sb)
        {
            if (adapter == IntPtr.Zero || disabled)
            {
                sb.Append("; gpu memory not measured");
                return;
            }
            var s = Read();
            if (!s.Valid)
            {
                sb.Append("; gpu memory not measured");
                return;
            }
            Check(s);
            var ci = CultureInfo.InvariantCulture;
            sb.Append("; gpu memory dedicated ").Append(MB(s.Used)).Append(" / budget ").Append(MB(s.Budget)).Append(" MB (")
              .Append((s.Budget > 0 ? 100.0 * s.Used / s.Budget : 0).ToString("0", ci)).Append("%), shared ").Append(MB(s.SharedUsed))
              .Append(" MB, card ").Append(CardMB).Append(" MB").Append(FullLineWritten ? ", full" : "");
        }
    }
}
