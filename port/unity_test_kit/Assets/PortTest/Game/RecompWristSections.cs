using System;
using System.Collections.Generic;
using System.Globalization;
using Retubed;
using UnityEngine;

namespace PortTest
{
    // PORT - NOT recovered code: RETUBED's own sections on its wrist page, in this order: Graphics, Spectator, Spectator
    // Effects ("Camera Effects" when the longer title does not fit its entry, measured by the host), Desktop, and PSVR2
    // while the PSVR2 Toolkit driver is connected. Every row of RETUBED's four ConfiguR tabs (RecompPage) is here, and the
    // rows read and write the same RecompSettings values and raise the same change event (NotifyChanged), so the wrist and
    // the VendO can never show two values: RETUBED's ConfiguR tabs stay as they are, as a mirror.
    //
    // The design's decisions (the wrist design note, private):
    //   5  Spectator is split: Spectator (the camera, Smoothness, FOV, Eye, Lens, Barrel Strength, Frame Cap, Preview; only
    //      the camera row shows while the camera is off) and Spectator Effects (the other 7 rows, dimmed while the camera
    //      is off, with one line saying so);
    //   8  long labels become step rows or get short labels: Window Mode Full Screen, Borderless, Window; Anti-Aliasing by
    //      steps; Anisotropic Filtering Quest or Forced On; the Mirror Eye without "(default)". Resolution and Refresh Rate
    //      have lists that are built again (the sizes once a menu, the rates whenever the size changes);
    //   9  Reset to Quest Defaults goes last on its own screen;
    //  10  Spectator Preview: the panel is pinned where the menu was when it was turned on, and closed on leaving the page.
    // Rows of a choice of more than four values are step rows (the few-option field draws one mark a value).
    public static class RecompWristSections
    {
        public const string GraphicsKey = "retubed_graphics", SpectatorKey = "retubed_spectator", EffectsKey = "retubed_effects",
                            DesktopKey = "retubed_desktop", Psvr2Key = "retubed_psvr2";
        public const string GraphicsTitle = "Graphics", SpectatorTitle = "Spectator", EffectsTitle = "Spectator Effects",
                            EffectsShortTitle = "Camera Effects", DesktopTitle = "Desktop", Psvr2Title = "PSVR2";
        public const string CameraOffText = "Spectator Camera is off";
        // a newer RETUBED, as the launcher found it before this start (RETUBED_UPDATE_AVAILABLE, rl_play.py): one entry
        // last on the list, its page one line
        public const string UpdateKey = "retubed_update", UpdateEnv = "RETUBED_UPDATE_AVAILABLE";
        public const string UpdateTitle = "Update {0} available", UpdateText = "Open RETUBED to update";
        public static readonly string[] WindowModeLabels = { "Full Screen", "Borderless", "Window" };
        public static readonly string[] MirrorEyeLabels = { "Left Eye", "Right Eye" };
        public static readonly string[] MirrorViewLabels = { "Full", "Cropped" };
        public static readonly string[] AnisotropicLabels = { "Quest", "Forced On" };

        static readonly Dictionary<long, string[]> numbers = new Dictionary<long, string[]>();

        /// <summary>"min" to "max" as texts, one a step (cached)</summary>
        public static string[] Numbers(int min, int max)
        {
            long k = ((long)min << 32) | (uint)max;
            if (!numbers.TryGetValue(k, out var a))
            {
                a = new string[Math.Max(0, max - min + 1)];
                for (int i = 0; i < a.Length; i++) a[i] = (min + i).ToString(CultureInfo.InvariantCulture);
                numbers[k] = a;
            }
            return a;
        }

        static RecompSettings S => RecompSettings.Current;

        static void Save(bool now) => RecompSettings.NotifyChanged(saveNow: now);

        /// <summary>Anti-Aliasing on the wrist: the sample counts short ("Quest 2x", "Off", "4x", "8x")</summary>
        public static string[] MsaaShortLabels(List<int> opts)
        {
            var a = new string[opts.Count];
            string quest = RecompGraphics.Base.msaa <= 1 ? "Off" : RecompGraphics.Base.msaa + "x";
            for (int i = 0; i < a.Length; i++) a[i] = opts[i] == 0 ? "Quest " + quest : opts[i] <= 1 ? "Off" : opts[i] + "x";
            return a;
        }

        /// <summary>the VendO's "Quest (1.0x)" as "Quest 1.0x", so the values of one page read alike ("Quest 2x")</summary>
        public static string[] Plain(string[] labels)
        {
            var a = (string[])labels.Clone();
            for (int i = 0; i < a.Length; i++)
                if (a[i].StartsWith("Quest (", StringComparison.Ordinal) && a[i].EndsWith(")", StringComparison.Ordinal))
                    a[i] = "Quest " + a[i].Substring(7, a[i].Length - 8);
            return a;
        }

        sealed class DesktopLists
        {
            public List<Vector2Int> Sizes;
            public string[] SizeLabels;
            public Vector2Int RatesSize = new Vector2Int(-1, -1);
            public List<RefreshRate> Rates;
            public string[] RateLabels;

            public void Ensure()
            {
                if (Sizes == null)
                {
                    Sizes = RecompRuntime.FullScreenSizes();
                    SizeLabels = new string[Sizes.Count];
                    for (int i = 0; i < Sizes.Count; i++) SizeLabels[i] = RecompRuntime.SizeLabel(Sizes[i]);
                }
                var size = Sizes[RecompRuntime.SelectedSizeIndex(Sizes)];
                if (size != RatesSize)
                {
                    RatesSize = size;
                    Rates = RecompRuntime.RatesFor(size);
                    RateLabels = RecompRuntime.RateLabels(Rates);
                }
            }
        }

        /// <summary>RETUBED's sections on a menu the host just built (before the mods' pages)</summary>
        public static void Add(WristMenu.Menu m)
        {
            AddGraphics(m);
            AddSpectator(m);
            AddEffects(m);
            AddDesktop(m);
            AddPsvr2(m);
            AddUpdate(m);
        }

        /// <summary>the version of the newer RETUBED the launcher knows of, or null</summary>
        public static string UpdateVersion()
        {
            string v = Environment.GetEnvironmentVariable(UpdateEnv);
            v = v?.Trim();
            return string.IsNullOrEmpty(v) || v.Length > 32 ? null : v;
        }

        static void AddUpdate(WristMenu.Menu m)
        {
            string v = UpdateVersion();
            if (v == null) return;
            m.PortAddPage(UpdateKey, string.Format(UpdateTitle, v));
            m.PortAddLabel(UpdateKey, UpdateText);
        }

        static void AddGraphics(WristMenu.Menu m)
        {
            const string k = GraphicsKey;
            m.PortAddPage(k, GraphicsTitle);
            var lod = Plain(RecompGraphics.LodLabels());
            m.PortAddSteps(k, RecompPage.RowLodDistance, () => lod, RecompGraphics.LodIndex, i =>
            {
                if (i < 0 || i >= RecompGraphics.LodScales.Length || i == RecompGraphics.LodIndex()) return;
                S.lodBiasScale = RecompGraphics.LodScales[i];
                Save(true);
            });
            var scales = RecompGraphics.RenderScaleOptions();
            var scaleLabels = Plain(RecompGraphics.RenderScaleLabels(scales));
            m.PortAddSteps(k, RecompPage.RowRenderScale, () => scaleLabels, () => Math.Max(0, scales.IndexOf(S.renderScale)), i =>
            {
                if (i < 0 || i >= scales.Count || scales[i] == S.renderScale) return;
                S.renderScale = scales[i];
                Save(true);
            });
            var msaa = RecompGraphics.MsaaOptions();
            var msaaLabels = MsaaShortLabels(msaa);
            m.PortAddSteps(k, RecompPage.RowAntiAliasing, () => msaaLabels, () => Math.Max(0, msaa.IndexOf(S.msaa)), i =>
            {
                if (i < 0 || i >= msaa.Count || msaa[i] == S.msaa) return;
                S.msaa = msaa[i];
                Save(true);
            });
            m.PortAddChoice(k, RecompPage.RowAnisotropic, () => AnisotropicLabels, () => S.anisotropic, i =>
            {
                if (i == S.anisotropic) return;
                S.anisotropic = i;
                Save(true);
            });
            // as on the VendO: what applies (a -pcvr-texture-quality switch included), dimmed until the content is built for it
            m.PortAddChoice(k, RecompPage.RowTextureQuality, () => RecompGraphics.TextureQualityLabels,
                () => RecompGraphics.TextureSliderIndex(RecompGraphics.TexturesBuilt ? RecompGraphics.TextureQualityLevel(S) : 0), i =>
            {
                if (!RecompGraphics.TexturesBuilt || i < 0 || i >= RecompGraphics.TextureQualityLabels.Length) return;
                int level = RecompGraphics.TextureLevelAt(i);
                if (level == RecompGraphics.TextureQualityLevel(S)) return;
                RecompGraphics.ReleaseTextureSwitch();
                S.textureQuality = level;
                Save(true);
            }).EnabledWhen(() => RecompGraphics.TexturesBuilt);
            m.PortAddChoice(k, RecompPage.RowFoveation, () => RecompFoveation.Labels, () => S.foveation, i =>
            {
                if (i < 0 || i >= RecompFoveation.Labels.Length || i == S.foveation) return;
                S.foveation = i;
                Save(true);
            });
            m.PortAddToggle(k, RecompPage.RowFoveationEyes, () => S.foveationEyeTracking, v => { if (v == S.foveationEyeTracking) return; S.foveationEyeTracking = v; Save(true); });
            m.PortAddAction(k, RecompPage.RowReset, () =>
            {
                S.ResetGraphics();
                RecompGraphics.ReleaseTextureSwitch();
                Save(true);
            }).OnItsOwnScreen();
        }

        static void AddSpectator(WristMenu.Menu m)
        {
            const string k = SpectatorKey;
            m.PortAddPage(k, SpectatorTitle);
            Func<bool> on = () => S.spectator;
            m.PortAddToggle(k, RecompPage.RowSpectator, on, v => { if (v == S.spectator) return; S.spectator = v; Save(true); });
            var smooth = Numbers((int)RecompSettings.SmoothnessMin, (int)RecompSettings.SmoothnessMax);
            m.PortAddSteps(k, RecompPage.RowSmoothness, () => smooth, () => (int)S.smoothness - (int)RecompSettings.SmoothnessMin,
                i => { float v = RecompSettings.SmoothnessMin + i; if (Mathf.Approximately(v, S.smoothness)) return; S.smoothness = v; Save(false); }).ShownWhen(on);
            var fov = Numbers((int)RecompSettings.FovMin, (int)RecompSettings.FovMax);
            m.PortAddSteps(k, RecompPage.RowFov, () => fov, () => (int)S.fov - (int)RecompSettings.FovMin,
                i => { float v = RecompSettings.FovMin + i; if (Mathf.Approximately(v, S.fov)) return; S.fov = v; Save(false); }).ShownWhen(on);
            m.PortAddChoice(k, RecompPage.RowEye, () => RecompPage.EyeLabels, () => S.eye, i => { if (i == S.eye) return; S.eye = i; Save(true); }).ShownWhen(on);
            m.PortAddChoice(k, RecompPage.RowLens, () => RecompPage.LensLabels, () => S.lens, i => { if (i == S.lens) return; S.lens = i; Save(true); }).ShownWhen(on);
            var hundred = Numbers(0, 100);
            m.PortAddSteps(k, RecompPage.RowBarrelStrength, () => hundred, () => (int)S.barrelStrength,
                i => { if (Mathf.Approximately(i, S.barrelStrength)) return; S.barrelStrength = i; Save(false); })
                .ShownWhen(() => S.spectator && S.lens == (int)RecompSettings.Lens.Barrel);
            var caps = Array.ConvertAll(RecompSettings.FrameCapOptions, v => v > 0 ? v + " FPS" : "Unlimited");
            m.PortAddSteps(k, RecompPage.RowFrameCap, () => caps, () => Math.Max(0, Array.IndexOf(RecompSettings.FrameCapOptions, S.spectatorFrameCap)), i =>
            {
                if (i < 0 || i >= RecompSettings.FrameCapOptions.Length || RecompSettings.FrameCapOptions[i] == S.spectatorFrameCap) return;
                S.spectatorFrameCap = RecompSettings.FrameCapOptions[i];
                Save(true);
            }).ShownWhen(on);
            // not a setting (Off at boot, not saved): this menu's own panel
            m.PortAddToggle(k, RecompPage.RowPreview, () => RecompPreview.On && RecompPreview.Instance != null && RecompPreview.Instance.WristOwner == (object)m,
                v => SetPreview(m, v)).ShownWhen(on);
        }

        static void AddEffects(WristMenu.Menu m)
        {
            const string k = EffectsKey;
            var page = m.PortAddPage(k, EffectsTitle);
            page.ShortTitle = EffectsShortTitle;
            Func<bool> on = () => S.spectator;
            m.PortAddLabel(k, CameraOffText).ShownWhen(() => !S.spectator);
            m.PortAddChoice(k, RecompPage.RowMotionBlur, () => RecompPage.MotionBlurLabels, () => S.MotionBlurLevel,
                i => { if (i == S.MotionBlurLevel) return; S.MotionBlurLevel = i; Save(true); }).EnabledWhen(on);
            m.PortAddToggle(k, RecompPage.RowBloom, () => S.bloom, v => { if (v == S.bloom) return; S.bloom = v; Save(true); }).EnabledWhen(on);
            m.PortAddToggle(k, RecompPage.RowChromatic, () => S.chromaticAberration, v => { if (v == S.chromaticAberration) return; S.chromaticAberration = v; Save(true); }).EnabledWhen(on);
            m.PortAddToggle(k, RecompPage.RowFilmGrain, () => S.filmGrain, v => { if (v == S.filmGrain) return; S.filmGrain = v; Save(true); }).EnabledWhen(on);
            m.PortAddToggle(k, RecompPage.RowDepthOfField, () => S.depthOfField, v => { if (v == S.depthOfField) return; S.depthOfField = v; Save(true); }).EnabledWhen(on);
            m.PortAddChoice(k, RecompPage.RowShake, () => RecompPage.ShakeLabels, () => S.CameraShakeLevel,
                i => { if (i == S.CameraShakeLevel) return; S.CameraShakeLevel = i; Save(true); }).EnabledWhen(on);
            m.PortAddToggle(k, RecompPage.RowScreenEffects, () => S.screenEffects, v => { if (v == S.screenEffects) return; S.screenEffects = v; Save(true); }).EnabledWhen(on);
        }

        static void AddDesktop(WristMenu.Menu m)
        {
            const string k = DesktopKey;
            m.PortAddPage(k, DesktopTitle);
            Func<bool> fullScreen = () => S.windowMode == (int)RecompSettings.WindowMode.FullScreen;
            // the default eye (RecompRuntime.DefaultMirrorEye) shows until the player moves the row, as on the VendO
            m.PortAddChoice(k, RecompPage.RowMirrorEye, () => MirrorEyeLabels, () => RecompRuntime.DisplayedMirrorEye, i =>
            {
                if (i == RecompRuntime.DisplayedMirrorEye) return;
                S.mirrorEye = i;
                Save(true);
            }).EnabledWhen(() => !S.spectator);
            // Full: all of the eye's picture top to bottom, with black bars. Cropped: the window filled with all of its width
            m.PortAddChoice(k, RecompPage.RowMirrorView, () => MirrorViewLabels, () => S.mirrorView, i =>
            {
                if (i == S.mirrorView) return;
                S.mirrorView = i;
                Save(true);
            }).EnabledWhen(() => !S.spectator);
            m.PortAddChoice(k, RecompPage.RowWindowMode, () => WindowModeLabels, () => S.windowMode, i => { if (i == S.windowMode) return; S.windowMode = i; Save(true); });
            var lists = new DesktopLists();
            m.PortAddSteps(k, RecompPage.RowResolution, () => { lists.Ensure(); return lists.SizeLabels; }, () => { lists.Ensure(); return RecompRuntime.SelectedSizeIndex(lists.Sizes); }, i =>
            {
                lists.Ensure();
                if (i < 0 || i >= lists.Sizes.Count || i == RecompRuntime.SelectedSizeIndex(lists.Sizes)) return;
                S.width = lists.Sizes[i].x;
                S.height = lists.Sizes[i].y;
                Save(true);
            }).EnabledWhen(fullScreen);
            m.PortAddSteps(k, RecompPage.RowRefresh, () => { lists.Ensure(); return lists.RateLabels; }, () => { lists.Ensure(); return RecompRuntime.SelectedRateIndex(lists.Rates); }, i =>
            {
                lists.Ensure();
                if (i < 0 || i >= lists.Rates.Count || i == RecompRuntime.SelectedRateIndex(lists.Rates)) return;
                S.refreshNumerator = (int)lists.Rates[i].numerator;
                S.refreshDenominator = (int)lists.Rates[i].denominator;
                Save(true);
            }).EnabledWhen(fullScreen);
            m.PortAddToggle(k, RecompPage.RowVSync, () => S.vsync, v => { if (v == S.vsync) return; S.vsync = v; Save(true); });
        }

        static void AddPsvr2(WristMenu.Menu m)
        {
            const string k = Psvr2Key;
            m.PortAddPage(k, Psvr2Title).ShownWhen(() => RecompPsvr2.Available);
            var strength = Numbers(10, 100);
            m.PortAddToggle(k, RecompPage.RowPsvr2Triggers, () => S.psvr2Triggers, v => { if (v == S.psvr2Triggers) return; S.psvr2Triggers = v; Save(true); });
            m.PortAddSteps(k, RecompPage.RowPsvr2TriggerStrength, () => strength, () => (int)S.psvr2TriggerStrength - 10,
                i => { float v = 10 + i; if (Mathf.Approximately(v, S.psvr2TriggerStrength)) return; S.psvr2TriggerStrength = v; Save(false); })
                .ShownWhen(() => S.psvr2Triggers);
            m.PortAddToggle(k, RecompPage.RowPsvr2Rumble, () => S.psvr2Rumble, v => { if (v == S.psvr2Rumble) return; S.psvr2Rumble = v; Save(true); });
            m.PortAddSteps(k, RecompPage.RowPsvr2RumbleStrength, () => strength, () => (int)S.psvr2RumbleStrength - 10,
                i => { float v = 10 + i; if (Mathf.Approximately(v, S.psvr2RumbleStrength)) return; S.psvr2RumbleStrength = v; Save(false); })
                .ShownWhen(() => S.psvr2Rumble);
        }

        // ------------------------------------------------------------------------------------------ the preview

        static void SetPreview(WristMenu.Menu m, bool on)
        {
            var s = RecompWrist.ScreenOf(m);
            if (s == null || s.Page == null) return;
            RecompPreview.SetOnPinned(on, m, (RectTransform)s.Page.transform);
        }

        /// <summary>a page of a menu was left (Back, another tab, the menu closed): the Spectator page's preview closes</summary>
        public static void PageLeft(RecompWrist.Screen s, RecompWrist.View v)
        {
            if (v.Page.Key == SpectatorKey) ClosePreview(s, "the wrist menu's Spectator page was left");
        }

        public static void ClosePreview(RecompWrist.Screen s, string why)
        {
            if (s != null && RecompPreview.Instance != null && RecompPreview.Instance.WristOwner == (object)s.Menu) RecompPreview.Close(why);
        }
    }
}
