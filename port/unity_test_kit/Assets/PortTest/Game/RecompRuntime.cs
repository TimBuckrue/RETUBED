using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using UnityEngine;
using UnityEngine.XR;

namespace PortTest
{
    // PORT (wp-recomp, port/REPAIRS.md #400) - NOT recovered code: applies the Recomp settings (RecompSettings) on PC.
    //  * At boot (BeforeSceneLoad, before the first scene): loads recomp_settings.json, applies the window settings
    //    (only if the file exists, and only under the rule below), starts the spectator camera if it is on (not in an
    //    automated run: -porttest-auto or a Unity screen argument; there it stays off unless turned on in the run), and
    //    decides whether the OpenXR eye gaze input is in this session (RecompEyeGaze), and keeps URP's post-processing
    //    off the runtime's lens mesh (RecompVisibilityMesh).
    //  * Graphics levers (RecompGraphics): the build's values are read at boot (BeforeSceneLoad: the project's
    //    RenderParity values are in force from start-up), then the saved levers are applied (automated runs: defaults).
    //  * Every frame (one DontDestroyOnLoad object "Recomp (port)"): keeps the spectator camera present or absent,
    //    keeps the XR mirror blit mode as wanted, saves a pending change 0.5 s after the last one.
    //
    // WINDOW RULE: the saved window settings (mode, resolution, refresh rate) are NOT applied, at boot or on change, when
    //   - the command line has a Unity screen argument (-screen-fullscreen, -screen-width, -screen-height,
    //     -window-mode, -popupwindow; the automated runs pass -screen-fullscreen 0 -screen-width 960 -screen-height 540):
    //     the command line wins; or
    //   - the command line has -porttest-auto (an automated run; play.py's own -porttest-boot / -porttest-content /
    //     -porttest-gap-continue / -porttest-heldperf-watch do NOT block, they are on every hand-played run); or
    //   - no XR display is running (no headset / no XR runtime: run_boot.py's desktop-only set-up); or
    //   - a probe asked for it (BlockWindow: RecompProbe, which changes the rows but must not change the window).
    //   The page still works then (values are shown, changed and saved); the log says why they are not applied.
    //
    // XR MIRROR: URP draws the desktop mirror at the end of every XR camera stack (XRSystem.RenderMirrorView ->
    //   XRMirrorView: display.GetPreferredMirrorBlitMode(), then display.GetMirrorViewBlitDesc(mode)), so the
    //   preferred mirror blit mode of the running XRDisplaySubsystem decides what the window shows.
    //   XRSettings.gameViewRenderMode is not read on that path. Nothing in the project sets the mode, so the build shows
    //   the provider's choice for XRMirrorViewBlitMode.Default; this class records that mode at start-up, sets RightEye
    //   while no Mirror Eye is chosen (the default, user 2026-12-15; the build's Default showed the Left eye) or the
    //   chosen eye, sets None while the spectator camera is on (no mirror blit under the spectator picture), and logs
    //   once which eye Default shows and whether the provider (OpenXR) gives different blits for LeftEye and RightEye.
    //   Where it does not (MirrorEyesHonored false) and nothing is chosen, the build's own mode is put back and left
    //   alone, as before the Right default. Mirror View (Full or Cropped) also sets None: RecompMirrorFull then draws
    //   the eye's picture itself, more of it than the provider's blit shows.
    [DefaultExecutionOrder(-500)]
    public sealed class RecompRuntime : MonoBehaviour
    {
        const float BootXrWait = 3f;

        static RecompRuntime instance;
        static readonly List<XRDisplaySubsystem> displays = new List<XRDisplaySubsystem>();
        static readonly string[] ScreenArgs = { "-screen-fullscreen", "-screen-width", "-screen-height", "-window-mode", "-popupwindow" };

        // the display's resolution when the game started (Borderless Windowed uses it; Full Screen's default)
        public static Vector2Int NativeSize { get; private set; }

        // null: window settings are applied; else why not (see WINDOW RULE)
        public static string WindowBlockedReason { get; private set; } = "not evaluated yet";

        public static string LastWindowApply { get; private set; }

        // the preferred mirror blit mode the XR display had before this class touched it (int.MinValue: no display seen)
        public static int BootMirrorMode { get; private set; } = int.MinValue;

        // "Left" / "Right" / "unknown (...)": which eye the build's own mirror (BootMirrorMode) shows; null until measured
        public static string MirrorDefaultEye { get; private set; }

        // whether GetMirrorViewBlitDesc gives different blits for LeftEye and RightEye; null until measured
        public static bool? MirrorEyesHonored { get; private set; }

        public static int LastMirrorModeSet { get; private set; } = int.MinValue;

        static bool bootWindowPending;
        static float bootTime;
        static string lastWindowKey;
        static int lastWindowFrame;
        static float saveAt = -1f;
        static XRDisplaySubsystem lastDisplay;
        static int mirrorProbeFrame = -1;
        static bool mirrorProbed;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void Boot()
        {
            if (instance != null) return;
            var info = Screen.mainWindowDisplayInfo;
            NativeSize = info.width > 0 && info.height > 0 ? new Vector2Int(info.width, info.height)
                : new Vector2Int(Screen.currentResolution.width, Screen.currentResolution.height);
            var s = RecompSettings.Current;
            Debug.Log($"[Recomp] boot: settings {(RecompSettings.LoadedFromFile ? "from " + RecompSettings.FilePath : "defaults (no " + RecompSettings.FilePath + ")")}: {s}; " +
                      $"display {NativeSize.x}x{NativeSize.y}, window {Screen.width}x{Screen.height} {Screen.fullScreenMode}");
            var go = new GameObject("Recomp (port)");
            DontDestroyOnLoad(go);
            instance = go.AddComponent<RecompRuntime>();
            bootTime = Time.realtimeSinceStartup;
            // -porttest-keep-recomp: an automated run that uses the saved settings (documentation screenshots)
            if (AutomatedRun() && (s.spectator || !s.GraphicsAreDefault) && Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-keep-recomp") < 0)
            {
                // in memory only: automated runs keep today's picture (the probe sets what it tests)
                s.spectator = false;
                s.ResetGraphics();
                Debug.Log("[Recomp] boot: saved spectator camera / graphics not used - automated run");
            }
            // the OpenXR eye gaze input: only when foveation follows the eyes (before the plugin creates its actions)
            RecompEyeGaze.Boot(s);
            // the mouse pointer over the game window: hidden while the mouse is still
            RecompCursorHide.Boot();
            // a VR session lost in a frozen OpenXR shutdown ends the game with its reason on record
            RecompXrLossGuard.Boot();
            // URP's post-processing covers each eye's whole picture, not the runtime's lens mesh (before the first XR frame)
            RecompVisibilityMesh.Boot();
            // how full the graphics card is: its size at start, one line if it fills up
            RecompGpuMemory.Boot();
            frameLimitsOff = AutomatedRun();
            if (frameLimitsOff) Debug.Log("[Recomp] boot: frame cap / VSync not applied - automated run (the settings are kept; a probe turns them on with TestFrameLimits)");
            RecompGraphics.CaptureBase();
            bootWindowPending = true;
            TryBootWindow();
            ApplyCurrent();
        }

        // ------------------------------------------------------------------ window

        // an automated run: -porttest-auto or a Unity screen argument on the command line
        public static bool AutomatedRun()
        {
            foreach (var a in Environment.GetCommandLineArgs())
            {
                if (string.Equals(a, "-porttest-auto", StringComparison.OrdinalIgnoreCase)) return true;
                foreach (var k in ScreenArgs)
                    if (string.Equals(a, k, StringComparison.OrdinalIgnoreCase)) return true;
            }
            return false;
        }

        public static string ComputeWindowBlockedReason()
        {
            if (forcedBlock != null) return forcedBlock;
            foreach (var a in Environment.GetCommandLineArgs())
            {
                if (string.Equals(a, "-porttest-auto", StringComparison.OrdinalIgnoreCase)) return "automated run (-porttest-auto on the command line)";
                foreach (var k in ScreenArgs)
                    if (string.Equals(a, k, StringComparison.OrdinalIgnoreCase)) return $"command-line screen argument {a}";
            }
            if (ActiveDisplay() == null) return "no XR device (no running XR display)";
            return null;
        }

        static string forcedBlock;

        // stop applying window settings from now on (a probe); the reason is reported as WindowBlockedReason
        public static void BlockWindow(string reason)
        {
            forcedBlock = reason ?? "blocked";
            WindowBlockedReason = forcedBlock;
            bootWindowPending = false;
        }

        static void TryBootWindow()
        {
            if (!bootWindowPending) return;
            string reason = ComputeWindowBlockedReason();
            // XR is normally started before the first scene (XRGeneralSettings, BeforeSplashScreen); allow it a moment
            if (reason != null && reason.StartsWith("no XR") && Time.realtimeSinceStartup - bootTime < BootXrWait) return;
            bootWindowPending = false;
            WindowBlockedReason = reason;
            if (reason != null)
            {
                Debug.Log($"[Recomp] window: saved settings not applied - {reason}");
                return;
            }
            if (!RecompSettings.LoadedFromFile)
            {
                lastWindowKey = WindowKey(RecompSettings.Current);
                Debug.Log("[Recomp] window: no saved settings - the window is left as the player started it");
                return;
            }
            ApplyWindow(force: true);
        }

        static string WindowKey(RecompSettings s) =>
            $"{s.windowMode}|{s.width}x{s.height}|{s.refreshNumerator}/{s.refreshDenominator}|{(s.windowMode == (int)RecompSettings.WindowMode.Windowed ? $"{s.windowedWidth}x{s.windowedHeight}" : "")}";

        static void ApplyWindow(bool force)
        {
            if (WindowBlockedReason != null || bootWindowPending) return;
            var s = RecompSettings.Current;
            string key = WindowKey(s);
            if (!force && key == lastWindowKey) return;
            lastWindowKey = key;
            // At boot (force) a window that already is as saved is left alone. Screen.SetResolution re-creates the
            // window's swapchain even when nothing changes, and the boot apply lands right as the XR display starts:
            // a player's game died in the graphics driver there, in a swapchain call (issue 13, 2026-12-26)
            if (force && WindowIsAsSaved(s, out string same))
            {
                LastWindowApply = same;
                Debug.Log("[Recomp] window: " + same + ", as the window already is (not set again)");
                return;
            }
            lastWindowFrame = Time.frameCount;
            try
            {
                switch ((RecompSettings.WindowMode)s.windowMode)
                {
                    case RecompSettings.WindowMode.FullScreen:
                    {
                        var sizes = FullScreenSizes();
                        var size = sizes[SelectedSizeIndex(sizes)];
                        var rates = RatesFor(size);
                        var rate = rates[SelectedRateIndex(rates)];
                        Screen.SetResolution(size.x, size.y, FullScreenMode.ExclusiveFullScreen, rate);
                        LastWindowApply = $"Full Screen (exclusive) {size.x}x{size.y} @ {RateLabel(rate)}";
                        break;
                    }
                    case RecompSettings.WindowMode.BorderlessWindowed:
                        Screen.SetResolution(NativeSize.x, NativeSize.y, FullScreenMode.FullScreenWindow);
                        LastWindowApply = $"Borderless Windowed {NativeSize.x}x{NativeSize.y}";
                        break;
                    default:
                    {
                        int w = Mathf.Min(s.windowedWidth, NativeSize.x > 0 ? NativeSize.x : s.windowedWidth);
                        int h = Mathf.Min(s.windowedHeight, NativeSize.y > 0 ? NativeSize.y : s.windowedHeight);
                        Screen.SetResolution(w, h, FullScreenMode.Windowed);
                        LastWindowApply = $"Windowed {w}x{h}";
                        break;
                    }
                }
                Debug.Log("[Recomp] window: " + LastWindowApply);
            }
            catch (Exception ex)
            {
                Debug.LogWarning("[Recomp] window: could not apply: " + ex.Message);
            }
        }

        // whether the window is already what the saved settings ask for. Full Screen (exclusive) is always set again:
        // its refresh rate is not read back reliably
        static bool WindowIsAsSaved(RecompSettings s, out string what)
        {
            what = null;
            switch ((RecompSettings.WindowMode)s.windowMode)
            {
                case RecompSettings.WindowMode.FullScreen:
                    return false;
                case RecompSettings.WindowMode.BorderlessWindowed:
                    what = $"Borderless Windowed {NativeSize.x}x{NativeSize.y}";
                    return Screen.fullScreenMode == FullScreenMode.FullScreenWindow && Screen.width == NativeSize.x && Screen.height == NativeSize.y;
                default:
                {
                    int w = Mathf.Min(s.windowedWidth, NativeSize.x > 0 ? NativeSize.x : s.windowedWidth);
                    int h = Mathf.Min(s.windowedHeight, NativeSize.y > 0 ? NativeSize.y : s.windowedHeight);
                    what = $"Windowed {w}x{h}";
                    return Screen.fullScreenMode == FullScreenMode.Windowed && Screen.width == w && Screen.height == h;
                }
            }
        }

        // every distinct full-screen size the display offers (Screen.resolutions) plus the native size, ascending by area.
        // Never empty.
        public static List<Vector2Int> FullScreenSizes()
        {
            var all = new List<Vector2Int>();
            foreach (var r in Screen.resolutions)
            {
                var v = new Vector2Int(r.width, r.height);
                if (!all.Contains(v)) all.Add(v);
            }
            if (NativeSize.x > 0 && !all.Contains(NativeSize)) all.Add(NativeSize);
            if (all.Count == 0) all.Add(new Vector2Int(Mathf.Max(1, Screen.currentResolution.width), Mathf.Max(1, Screen.currentResolution.height)));
            all.Sort((a, b) =>
            {
                int c = ((long)a.x * a.y).CompareTo((long)b.x * b.y);
                return c != 0 ? c : a.x.CompareTo(b.x);
            });
            return all;
        }

        // every distinct refresh rate the display offers at that size (Screen.resolutions), ascending. Never empty.
        public static List<RefreshRate> RatesFor(Vector2Int size)
        {
            var list = new List<RefreshRate>();
            foreach (var r in Screen.resolutions)
            {
                if (r.width != size.x || r.height != size.y) continue;
                var rr = r.refreshRateRatio;
                if (rr.denominator == 0) continue;
                if (!list.Exists(x => Math.Abs(x.value - rr.value) < 0.01)) list.Add(rr);
            }
            if (list.Count == 0) list.Add(Screen.currentResolution.refreshRateRatio);
            list.Sort((a, b) => a.value.CompareTo(b.value));
            return list;
        }

        public static int SelectedSizeIndex(List<Vector2Int> sizes)
        {
            var s = RecompSettings.Current;
            var want = s.width > 0 ? new Vector2Int(s.width, s.height) : NativeSize;
            int i = sizes.IndexOf(want);
            return i >= 0 ? i : sizes.Count - 1;
        }

        public static int SelectedRateIndex(List<RefreshRate> rates)
        {
            var s = RecompSettings.Current;
            if (s.refreshDenominator > 0)
            {
                double want = (double)s.refreshNumerator / s.refreshDenominator;
                int i = rates.FindIndex(x => Math.Abs(x.value - want) < 0.01);
                if (i >= 0) return i;
            }
            return rates.Count - 1;
        }

        public static string SizeLabel(Vector2Int v) => $"{v.x} x {v.y}";

        // display labels for a rate list: whole hertz ("144 Hz"); two decimals only where two rates would round alike
        // (59.94 / 60). The exact rational rate is what is stored and applied.
        public static string[] RateLabels(List<RefreshRate> rates)
        {
            var a = new string[rates.Count];
            for (int i = 0; i < a.Length; i++)
            {
                double v = rates[i].value;
                bool clash = false;
                for (int j = 0; j < rates.Count; j++)
                    if (j != i && Math.Abs(rates[j].value - v) >= 0.01 && Math.Round(rates[j].value) == Math.Round(v)) clash = true;
                a[i] = (clash ? v.ToString("0.##", CultureInfo.InvariantCulture) : Math.Round(v).ToString("0", CultureInfo.InvariantCulture)) + " Hz";
            }
            return a;
        }

        public static string RateLabel(RefreshRate r) => r.value.ToString("0.##", CultureInfo.InvariantCulture) + " Hz";

        // ------------------------------------------------------------------ XR mirror

        public static XRDisplaySubsystem ActiveDisplay()
        {
            displays.Clear();
            SubsystemManager.GetSubsystems(displays);
            foreach (var d in displays)
                if (d != null && d.running) return d;
            return null;
        }

        // an XR display exists: running, or made by the XR loader and about to start (the loader makes it before the
        // first scene, it runs a moment later). None in a desktop start: the loader found no runtime and made none
        public static bool XrDisplayExists()
        {
            displays.Clear();
            SubsystemManager.GetSubsystems(displays);
            foreach (var d in displays)
                if (d != null) return true;
            return false;
        }

        // the eye shown while no Mirror Eye is chosen (mirrorEye -1): Right (user, 2026-12-15), also before the provider is
        // measured; where the provider gives the same blit for LeftEye and RightEye (MirrorEyesHonored false) the build's
        // own mirror stays, so its measured eye (Left unless measured Right)
        public static int DefaultMirrorEye =>
            MirrorEyesHonored != false || MirrorDefaultEye == "Right" ? (int)RecompSettings.MirrorEye.Right : (int)RecompSettings.MirrorEye.Left;

        // the Mirror Eye row's value: the user's choice, else DefaultMirrorEye
        public static int DisplayedMirrorEye
        {
            get
            {
                int m = RecompSettings.Current.mirrorEye;
                return m >= 0 ? m : DefaultMirrorEye;
            }
        }

        // null: leave the display's mode alone
        public static int? DesiredMirrorMode()
        {
            var spectator = RecompSpectatorCamera.Instance;
            if (spectator != null && spectator.Camera != null && spectator.Active) return XRMirrorViewBlitMode.None;
            // Mirror View, Full or Cropped: the pipeline draws no mirror, RecompMirrorFull draws the eye's picture
            if (RecompMirrorFull.Active) return XRMirrorViewBlitMode.None;
            switch (RecompSettings.Current.mirrorEye)
            {
                case (int)RecompSettings.MirrorEye.Left: return XRMirrorViewBlitMode.LeftEye;
                case (int)RecompSettings.MirrorEye.Right: return XRMirrorViewBlitMode.RightEye;
            }
            // not chosen: the Right default where the provider honors the eyes (or is not measured yet); else the
            // build's own mode, put back if this class changed it
            if (MirrorEyesHonored != false) return XRMirrorViewBlitMode.RightEye;
            return BootMirrorMode != int.MinValue && LastMirrorModeSet != int.MinValue ? BootMirrorMode : (int?)null;
        }

        static void UpdateMirror()
        {
            var d = ActiveDisplay();
            if (d == null) { lastDisplay = null; return; }
            RecompMirrorFull.Hook();
            if (d != lastDisplay)
            {
                lastDisplay = d;
                if (BootMirrorMode == int.MinValue)
                {
                    BootMirrorMode = d.GetPreferredMirrorBlitMode();
                    Debug.Log($"[Recomp] mirror: XR display running, preferred mirror blit mode at start {ModeName(BootMirrorMode)}");
                }
                LastMirrorModeSet = int.MinValue;
                mirrorProbeFrame = Time.frameCount + 30;
            }
            var want = DesiredMirrorMode();
            if (want.HasValue && (d.GetPreferredMirrorBlitMode() != want.Value || LastMirrorModeSet != want.Value))
            {
                d.SetPreferredMirrorBlitMode(want.Value);
                if (LastMirrorModeSet != want.Value)
                    Debug.Log($"[Recomp] mirror: preferred mirror blit mode -> {ModeName(want.Value)} (now {ModeName(d.GetPreferredMirrorBlitMode())})");
                LastMirrorModeSet = want.Value;
            }
            if (!mirrorProbed && mirrorProbeFrame >= 0 && Time.frameCount >= mirrorProbeFrame) ProbeMirror(d);
        }

        public static string ModeName(int m)
        {
            switch (m)
            {
                case XRMirrorViewBlitMode.Default: return "Default";
                case XRMirrorViewBlitMode.LeftEye: return "LeftEye";
                case XRMirrorViewBlitMode.RightEye: return "RightEye";
                case XRMirrorViewBlitMode.SideBySide: return "SideBySide";
                case XRMirrorViewBlitMode.SideBySideOcclusionMesh: return "SideBySideOcclusionMesh";
                case XRMirrorViewBlitMode.Distort: return "Distort";
                case XRMirrorViewBlitMode.None: return "None";
            }
            return m.ToString(CultureInfo.InvariantCulture);
        }

        static string BlitSignature(XRDisplaySubsystem d, int mode)
        {
            try
            {
                if (!d.GetMirrorViewBlitDesc(null, out var desc, mode)) return "no blit";
                if (desc.nativeBlitAvailable) return "native blit (provider-internal)";
                if (desc.blitParamsCount <= 0) return "0 blit params";
                var sb = new StringBuilder();
                for (int i = 0; i < desc.blitParamsCount; i++)
                {
                    desc.GetBlitParameter(i, out var p);
                    sb.Append($"[tex {(p.srcTex != null ? p.srcTex.GetInstanceID() : 0)} slice {p.srcTexArraySlice} src {p.srcRect} dst {p.destRect}]");
                }
                return sb.ToString();
            }
            catch (Exception ex)
            {
                return "query failed: " + ex.Message;
            }
        }

        // which eye the build's own mirror shows, and whether LeftEye / RightEye are honored (logged once)
        static void ProbeMirror(XRDisplaySubsystem d)
        {
            mirrorProbed = true;
            int boot = BootMirrorMode == int.MinValue ? XRMirrorViewBlitMode.Default : BootMirrorMode;
            string def = BlitSignature(d, boot), left = BlitSignature(d, XRMirrorViewBlitMode.LeftEye), right = BlitSignature(d, XRMirrorViewBlitMode.RightEye);
            bool usable = left.StartsWith("[") && right.StartsWith("[");
            MirrorEyesHonored = usable && left != right;
            MirrorDefaultEye = !def.StartsWith("[") ? $"unknown ({def})" : def == left ? "Left" : def == right ? "Right" : "unknown (Default matches neither eye: " + def + ")";
            Debug.Log($"[Recomp] mirror: build's mirror ({ModeName(boot)}) shows eye {MirrorDefaultEye}; LeftEye/RightEye honored by the provider: {MirrorEyesHonored} | " +
                      $"{ModeName(boot)} {def} | LeftEye {left} | RightEye {right}");
        }

        // ------------------------------------------------------------------ VSync / spectator frame cap

        // VSYNC: with a running XR display the headset's runtime paces the frames and the engine does not synchronize
        // the window (a blocking present would hold headset frames back), so the build's value is left in place there
        // and VSync On instead limits the spectator picture to one render per monitor refresh (SpectatorCap). With no
        // XR display, VSync On = QualitySettings.vSyncCount 1 (the window is synchronized to the monitor), Off = 0.
        // AUTOMATED RUNS (-porttest-auto / a Unity screen argument): neither is applied, whatever the settings say - the
        // runs stay unsynchronized and uncapped (measurements, and the probes' pictures stay as they were) - unless a
        // probe sets TestFrameLimits.
        static int baseVSync = int.MinValue, lastVSync = int.MinValue;
        static string lastVSyncState;
        static bool frameLimitsOff;
        public static bool TestFrameLimits;
        public static bool FrameLimitsApplied => !frameLimitsOff || TestFrameLimits;

        public static double MonitorHz
        {
            get
            {
                double v = Screen.currentResolution.refreshRateRatio.value;
                return v > 1 && !double.IsNaN(v) ? v : 0;
            }
        }

        static void ApplyVSync(RecompSettings s)
        {
            if (baseVSync == int.MinValue) baseVSync = QualitySettings.vSyncCount;
            bool xr = ActiveDisplay() != null;
            // An XR display that exists but does not run yet counts as XR too. Before, VSync On set vSyncCount 1 at boot
            // and back to the build's value once the display ran: a change of vSyncCount re-creates the window's
            // swapchain, here in the XR session's first frames, where a player's game died in the graphics driver in a
            // swapchain call (issue 13, 2026-12-26). The value now stays the build's from boot on with a headset
            bool starting = !xr && XrDisplayExists();
            int want = xr || starting || !FrameLimitsApplied ? baseVSync : s.vsync ? 1 : 0;
            if (QualitySettings.vSyncCount != want) QualitySettings.vSyncCount = want;
            string state = xr ? "XR display running (the headset paces the frames)" : starting ? "XR display starting (left as built)" : "no XR display";
            if (want != lastVSync || state != lastVSyncState)
            {
                lastVSync = want;
                lastVSyncState = state;
                Debug.Log($"[Recomp] vsync: setting {(s.vsync ? "On" : "Off")}, {state}: vSyncCount {want} (build {baseVSync}), monitor {MonitorHz:0.##} Hz");
            }
        }

        // the most often the spectator picture is rendered, per second; 0 = no limit
        public static float SpectatorCap(RecompSettings s)
        {
            if (!FrameLimitsApplied) return 0f;
            float cap = s.spectatorFrameCap > 0 ? s.spectatorFrameCap : 0f;
            if (s.vsync && ActiveDisplay() != null)
            {
                float m = (float)MonitorHz;
                if (m > 0f) cap = cap > 0f ? Mathf.Min(cap, m) : m;
            }
            return cap;
        }

        // the rate frames arrive at: the headset's refresh rate, or the monitor's with the window synchronized; 0 = unknown / free
        public static float FrameSourceRate()
        {
            if (ActiveDisplay() != null) return XRDevice.refreshRate;
            return QualitySettings.vSyncCount > 0 ? (float)(MonitorHz / QualitySettings.vSyncCount) : 0f;
        }

        // ------------------------------------------------------------------ apply / save

        // applies Current: spectator camera on/off, mirror mode, window (rule permitting)
        public static void ApplyCurrent()
        {
            var s = RecompSettings.Current;
            RecompSpectatorCamera.SetEnabled(s.spectator);
            RecompGraphics.Apply(s);
            RecompFoveation.Apply(s.foveation, s.foveationEyeTracking, s.foveationFlipVertical);
            RecompFingers.Apply(s.fingerTracking);
            ApplyVSync(s);
            UpdateMirror();
            ApplyWindow(force: false);
        }

        public static void RequestSave(bool now)
        {
            if (now)
            {
                saveAt = -1f;
                RecompSettings.SaveNow();
            }
            else saveAt = Time.realtimeSinceStartup + 0.5f;
        }

        public static bool SavePending => saveAt >= 0f;

        public static void CancelPendingSave() => saveAt = -1f;

        void Update()
        {
            RecompXrLossGuard.Tick();
            RecompGpuMemory.Tick();
            RecompVisibilityMesh.Tick();
            if (bootWindowPending) TryBootWindow();
            RecompEyeGaze.Tick();
            RecompCursorHide.Tick();
            var s = RecompSettings.Current;
            RecompSpectatorCamera.SetEnabled(s.spectator);
            RecompGraphics.Apply(s);   // keeps an override in place if anything else writes the value
            ApplyVSync(s);
            UpdateMirror();
            // a window the user resized by hand (Windowed): remember its size
            if (WindowBlockedReason == null && s.windowMode == (int)RecompSettings.WindowMode.Windowed && Screen.fullScreenMode == FullScreenMode.Windowed
                && Time.frameCount - lastWindowFrame > 60 && (Screen.width != s.windowedWidth || Screen.height != s.windowedHeight) && Screen.width >= 320 && Screen.height >= 200)
            {
                s.windowedWidth = Screen.width;
                s.windowedHeight = Screen.height;
                lastWindowKey = WindowKey(s);
                RequestSave(false);
            }
            if (saveAt >= 0f && Time.realtimeSinceStartup >= saveAt) RequestSave(true);
        }

        void OnApplicationQuit()
        {
            if (saveAt >= 0f) RequestSave(true);
        }
    }
}
