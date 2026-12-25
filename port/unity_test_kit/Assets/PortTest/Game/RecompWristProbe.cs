using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Footlong;
using Footlong.SharedUI;
using Footlong.VendOS.UI;
using Retubed;
using TMPro;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.Rendering;
using UnityEngine.UI;
using ConfiguRApp = Footlong.VendOS.ConfiguR.ConfiguR;
using Handler = Footlong.WristMenuStateHandler;
using VendOSApp = Footlong.VendOS.VendOS;

namespace PortTest
{
    // -porttest-wrist (desktop, Hub): RETUBED's page on the wrist menu (RecompWrist, RecompWristSections). The menu is held
    // open 0.45 m in front of the head camera (its manager switched off while held, so the game's own wrist logic does not
    // close it; switched back on at the end), and everything is pressed as the player does: ReactiveButton's own pointer
    // click, the fields through their own sliders. The user's recomp_settings.json is never written: while the probe runs,
    // the settings file is <-porttest-content dir>/porttest_wrist_settings.json, and the user's file is loaded again at the end.
    //   rule       which components count as the game's (RecompWrist.IsGameAssembly, by the assembly's name against the
    //              files of the game's Managed folder): Unity's and the game's do also when loaded from memory with an
    //              empty Location (as BepInEx's preloader loads a patched UnityEngine.CoreModule), RETUBED's own and a
    //              foreign name never, an assembly made in memory with a name of its own not; the Game tab and a Game page
    //              button pass as templates
    //   menu       the live wrist menu has the RETUBED tab, in a row of its own left of the game's tab row (never in it), and
    //              its list holds RETUBED's sections in order (PSVR2 only with the driver)
    //   configur   the VendO's ConfiguR opens and builds RETUBED's tabs (the mirror)
    //   spectator  with the camera off only the camera row shows (one screen, no paging); pressing it turns the camera on
    //              in RecompSettings and on the ConfiguR row; the other rows show then, laid out with no gap where a hidden
    //              row is (a hidden row takes no room); Lens Rectilinear hides Barrel Strength
    //   graphics   moving LOD Distance one step lands in RecompSettings and on the ConfiguR row; moving the ConfiguR row
    //              shows on the wrist (both menus follow the same change event); Reset to Quest Defaults is alone on the
    //              last screen
    //   sections   every section opens, every screen of it: each label, value, button, and title fits its control (drawn
    //              bounds within the rect, not cut), and the entries' titles fit the list
    //   paging     with three test pages added through the public hook the list has two screens (counter 1/2, Next, 2/2,
    //              Previous), and none once they are removed
    //   pictures   (with -porttest-wrist-pictures <dir>) the tab, the list, and every screen of each section, as PNGs
    // Logs "[PortTest] wrist: <check>: PASS|FAIL (...)" and "[PortTest] wrist: N passed, M failed".
    public sealed class RecompWristProbe : NewBuildProbe
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void InstallMe()
        {
            if (Install<RecompWristProbe>("-porttest-wrist") != null) RecompRuntime.BlockWindow("RecompWristProbe running (-porttest-wrist)");
        }

        protected override string Tag => "wrist";

        string pictures;
        ConfiguRApp conf;
        RecompPage.Page cPage, cGraphics;

        protected override void Cleanup()
        {
            base.Cleanup();
            RecompWristTest.Release();
            try
            {
                RecompPreview.Close("the probe ended");
                RecompRuntime.CancelPendingSave();
                RecompSettings.FilePathOverride = null;
                RecompSettings.ReplaceCurrent(RecompSettings.Load(RecompSettings.FilePath, out _));
                Log("INFO the user's settings are current again: " + RecompSettings.Current);
            }
            catch (Exception e) { Log("INFO cleanup of the settings threw " + Ex(e)); }
        }

        static string Arg(string name)
        {
            var a = Environment.GetCommandLineArgs();
            int i = Array.IndexOf(a, name);
            return i >= 0 && i + 1 < a.Length ? a[i + 1] : null;
        }

        protected override IEnumerator Run()
        {
            string content = Arg("-porttest-content");
            if (!Check("set-up: a folder for the probe's settings file (-porttest-content)", !string.IsNullOrEmpty(content), "the user's settings file is never written")) yield break;
            pictures = Arg("-porttest-wrist-pictures");
            yield return WaitForGame();
            RecompSettings.FilePathOverride = Path.Combine(content, "porttest_wrist_settings.json");
            RecompSettings.ReplaceCurrent(new RecompSettings());
            Log("INFO settings at defaults in " + RecompSettings.FilePathOverride);

            yield return Guarded("rule", Rule());
            yield return Guarded("menu", Menu());
            yield return Guarded("configur", OpenConfiguR());
            yield return Guarded("spectator", Spectator());
            yield return Guarded("graphics", Graphics());
            yield return Guarded("sections", Sections());
            yield return Guarded("paging", Paging());
            Log("INFO " + RecompWrist.Report().Replace("\n", " | "));
        }

        // ---------------------------------------------------------------- the game's components

        IEnumerator Rule()
        {
            var managed = RecompWrist.ManagedNames();
            Check("rule: the Managed folder lists Unity's and the game's assemblies, not BepInEx's", managed.Contains("UnityEngine.CoreModule") && managed.Contains("Footlong")
                  && !managed.Contains("BepInEx") && !managed.Contains("0Harmony"), $"{managed.Count} names");
            // the rule takes no Location: a patched CoreModule loaded from memory (empty Location) is the game's by its name
            var cases = new (string name, bool game)[]
            {
                ("UnityEngine.CoreModule", true), ("UnityEngine.UI", true), ("Unity.TextMeshPro", true), ("Footlong", true),
                ("PortTest.Game", false), ("PortTest.Runtime", false), ("BepInEx", false), ("0Harmony", false), ("HarmonySharedState", false),
                ("TubeKit", false), ("MoonBoots", false), ("", false), (null, false),
            };
            var wrong = cases.Where(c => RecompWrist.IsGameAssembly(c.name, managed) != c.game).Select(c => (c.name ?? "null") + " should be " + (c.game ? "the game's" : "a mod's")).ToList();
            Check("rule: names decide (Unity's and the game's yes, RETUBED's own, BepInEx, Harmony, and mods no)", wrong.Count == 0, wrong.Count == 0 ? $"{cases.Length} cases" : string.Join(", ", wrong));
            System.Reflection.Assembly mem = null;
            try
            {
                var ab = System.Reflection.Emit.AssemblyBuilder.DefineDynamicAssembly(new System.Reflection.AssemblyName("RuleProbeInMemory"), System.Reflection.Emit.AssemblyBuilderAccess.Run);
                ab.DefineDynamicModule("m");
                mem = ab;
            }
            catch (Exception e) { Log("INFO making an assembly threw " + Ex(e)); }
            string loc = null;
            try { loc = mem?.Location; } catch (Exception) { loc = "(throws)"; }
            Check("rule: an assembly made in memory with a name of its own is a mod's", mem != null && !RecompWrist.IsGameAssembly(mem.GetName().Name, managed),
                  mem != null ? $"\"{mem.GetName().Name}\", Location \"{loc}\"" : "none made");
            var core = typeof(Transform).Assembly;
            string coreLoc;
            try { coreLoc = core.Location; } catch (Exception) { coreLoc = "(throws)"; }
            var h = RecompWrist.LiveHandler();
            var tab = h != null ? RecompWrist.TabTemplate(h) : null;
            var button = h != null ? RecompWrist.ButtonTemplate(RecompWrist.ScenePageOf(h)) : null;
            Check("rule: the game's Game tab and a Game page button pass as the templates", tab != null && button != null,
                  $"tab {(tab != null ? RecompWrist.PathOf(tab.transform) : "none")}, button {(button != null ? RecompWrist.PathOf(button.transform) : "none")}; CoreModule Location \"{coreLoc}\"");
            yield break;
        }

        // ---------------------------------------------------------------- menu

        IEnumerator Menu()
        {
            string why = null;
            yield return RecompWristTest.Open(30f, w => why = w);
            if (!Check("menu: the wrist menu is held open with the RETUBED tab", why == null, why ?? "held 0.45 m in front of the head camera")) yield break;
            var s = RecompWristTest.Live(out _);
            bool inGameRow = s.Tab.transform.parent == s.GameRow;
            Check("menu: the RETUBED tab is beside the game's tab row, to its left, never in it",
                  !inGameRow && RecompWrist.Side(s) == "left" && s.Tab.activeInHierarchy, $"side {RecompWrist.Side(s) ?? "none"}, in the game's row {inGameRow}, shown {s.Tab.activeInHierarchy}; {s.Measured}");
            var gameTabs = RecompWrist.TabsOf(s.Handler).Where(b => b.transform.parent == s.GameRow).Select(b => RecompWrist.TextOf(b)).ToList();
            Check("menu: the game's tab row holds only the game's tabs", gameTabs.Count >= 3 && RecompWrist.TabsOf(s.Handler).All(b => b.gameObject == s.Tab || RecompWrist.StateOf(b) < RecompWrist.GameStates),
                  string.Join(", ", gameTabs));
            var tabText = s.Tab.GetComponentInChildren<TMP_Text>(true);
            Check("menu: the tab's label fits on one line", RecompWristTest.Fits(tabText, tabText != null ? tabText.rectTransform : null, out string fit), fit);
            yield return RecompWristTest.Picture(pictures, "wrist_tab", this);
            string press = RecompWristTest.PressTab(RecompWrist.TabText);
            yield return RecompWristTest.Settle();
            Check("menu: a press of the tab shows the RETUBED page", press == null && (int)s.Handler.CurrentState == s.State && s.Page.gameObject.activeInHierarchy,
                  press ?? $"state {(int)s.Handler.CurrentState} of {s.State}");
            var want = new List<string> { RecompWristSections.GraphicsTitle, RecompWristSections.SpectatorTitle, EffectsTitle(s), RecompWristSections.DesktopTitle };
            if (RecompPsvr2.Available) want.Add(RecompWristSections.Psvr2Title);
            var shown = RecompWristTest.ListShown();
            Check("menu: the list holds RETUBED's sections in order", shown.Take(want.Count).SequenceEqual(want), string.Join(", ", shown));
            Check("menu: no paging with RETUBED's sections alone", !s.ListControls.gameObject.activeSelf || RecompWrist.Entries(s).Count > RecompWrist.PerScreen,
                  $"{RecompWrist.Entries(s).Count} entries, controls {(s.ListControls.gameObject.activeSelf ? "shown" : "hidden")}");
            foreach (var v in s.Views.Values)
            {
                if (v.Entry == null || !v.Entry.gameObject.activeInHierarchy) continue;
                var t = v.Entry.GetComponentInChildren<TMP_Text>(true);
                Check($"menu: the entry \"{v.Page.Title}\" fits its button", RecompWristTest.Fits(t, t != null ? t.rectTransform : null, out string f), f);
            }
            yield return RecompWristTest.Picture(pictures, "wrist_list", this);
        }

        static string EffectsTitle(RecompWrist.Screen s)
        {
            var p = s.Menu.PortPage(RecompWristSections.EffectsKey);
            return p != null ? p.Title : RecompWristSections.EffectsTitle;
        }

        // ---------------------------------------------------------------- ConfiguR

        IEnumerator OpenConfiguR()
        {
            VendOSApp vendOS = null;
            float t0 = Time.realtimeSinceStartup;
            while (vendOS == null && Time.realtimeSinceStartup - t0 < 30f)
            {
                foreach (var v in FindObjectsByType<VendOSApp>(FindObjectsInactive.Include, FindObjectsSortMode.None))
                    if (v != null && v.gameObject.scene.IsValid() && (vendOS == null || (v.gameObject.activeInHierarchy && !vendOS.gameObject.activeInHierarchy))) vendOS = v;
                if (vendOS == null) yield return null;
            }
            if (!Check("configur: the scene has a VendO", vendOS != null, "none in 30 s")) yield break;
            if (!vendOS.gameObject.activeInHierarchy)
                for (var t = vendOS.transform; t != null; t = t.parent)
                    if (!t.gameObject.activeSelf) { Log("INFO activating " + RecompWrist.PathOf(t)); t.gameObject.SetActive(true); }
            t0 = Time.realtimeSinceStartup;
            while ((vendOS.AllApps.Count == 0 || vendOS.CurrentApp == null) && Time.realtimeSinceStartup - t0 < 10f) yield return null;
            foreach (var a in vendOS.AllApps) if (a is ConfiguRApp c) conf = c;
            if (!Check("configur: the VendO has ConfiguR", conf != null, $"{vendOS.AllApps.Count} apps")) yield break;
            vendOS.NavigateAppState(conf, null);
            t0 = Time.realtimeSinceStartup;
            while (!conf.PortInitialized && Time.realtimeSinceStartup - t0 < 30f) yield return null;
            yield return Frames(2);
            cPage = RecompPage.For(conf);
            cGraphics = RecompPage.GraphicsFor(conf);
            Check("configur: RETUBED's ConfiguR tabs are built (the mirror)", cPage != null && cGraphics != null, $"initialized {conf.PortInitialized}");
        }

        static IEnumerator Frames(int n) { for (int i = 0; i < n; i++) yield return null; }

        static float SliderValue(Component row)
        {
            var s = row != null ? row.GetComponentInChildren<Slider>(true) : null;
            return s != null ? s.value : float.NaN;
        }

        // ---------------------------------------------------------------- spectator

        IEnumerator Spectator()
        {
            string why = null;
            yield return RecompWristTest.OpenPage(RecompWristSections.SpectatorKey, w => why = w);
            if (!Check("spectator: the Spectator page opens", why == null, why ?? "")) yield break;
            var s = RecompWristTest.Live(out _);
            var v = s.Current;
            var active = v.Rows.Where(r => r != null && r.gameObject.activeSelf).ToList();
            Check("spectator: with the camera off only the camera row shows, on one screen", !RecompSettings.Current.spectator && active.Count == 1 && active[0].Row.Label == RecompPage.RowSpectator
                  && v.ScreenCount == 1 && !v.NextButton.gameObject.activeSelf, $"{active.Count} row(s): {string.Join(", ", active.Select(r => r.Row.Label))}, {v.ScreenCount} screen(s)");
            yield return RecompWristTest.Picture(pictures, "wrist_spectator_off", this);
            string press = RecompWristTest.PressRow(RecompPage.RowSpectator);
            yield return RecompWristTest.Settle();
            Check("spectator: pressing the camera row turns it on in RecompSettings", press == null && RecompSettings.Current.spectator, press ?? "on");
            Check("spectator: the ConfiguR row shows it (the mirror)", cPage != null && cPage.Spectator.IsOn, cPage != null ? "ConfiguR row " + (cPage.Spectator.IsOn ? "On" : "Off") : "no ConfiguR");
            active = v.Rows.Where(r => r != null && r.gameObject.activeSelf).ToList();
            int shownRows = v.Rows.Count(r => r != null && r.ShownNow);
            Check("spectator: the camera's rows show now", shownRows == 8 && active.Count >= 2, $"{shownRows} shown, {active.Count} on this screen, {v.ScreenCount} screen(s)");
            Check("spectator: the rows on the screen have no gap between them", RecompWristTest.NoGaps(v, out string gaps), gaps);
            // Lens Rectilinear: Barrel Strength hides and takes no room
            RecompWristRow lens = null;
            yield return RecompWristTest.ToRow(RecompPage.RowLens, (r, w) => { lens = r; why = w; });
            string set = lens != null ? RecompWristTest.SetRow(lens, 0) : why;
            yield return RecompWristTest.Settle();
            var barrel = v.Rows.First(r => r != null && r.Row.Label == RecompPage.RowBarrelStrength);
            Check("spectator: Lens Rectilinear hides Barrel Strength", set == null && RecompSettings.Current.lens == 0 && !barrel.ShownNow && !barrel.gameObject.activeSelf,
                  set ?? $"lens {RecompSettings.Current.lens}, barrel shown {barrel.ShownNow}");
            v.Screen = 0;
            RecompWrist.ShowRows(s, v);
            yield return RecompWristTest.Settle();
            Check("spectator: no gap where the hidden row is", RecompWristTest.NoGaps(v, out gaps), gaps);
            yield return RecompWristTest.ToRow(RecompPage.RowLens, (r, w) => { lens = r; why = w; });
            set = lens != null ? RecompWristTest.SetRow(lens, 1) : why;
            yield return RecompWristTest.Settle();
            Check("spectator: Lens Barrel shows Barrel Strength again", set == null && RecompSettings.Current.lens == 1 && barrel.ShownNow, set ?? $"lens {RecompSettings.Current.lens}");
            yield return RecompWristTest.PressControl(RecompWrist.Back);
        }

        // ---------------------------------------------------------------- graphics

        IEnumerator Graphics()
        {
            string why = null;
            yield return RecompWristTest.OpenPage(RecompWristSections.GraphicsKey, w => why = w);
            if (!Check("graphics: the Graphics page opens", why == null, why ?? "")) yield break;
            var s = RecompWristTest.Live(out _);
            var v = s.Current;
            RecompWristRow lod = null;
            yield return RecompWristTest.ToRow(RecompPage.RowLodDistance, (r, w) => { lod = r; why = w; });
            if (!Check("graphics: LOD Distance is a step row on the first screen", lod != null && lod.Steps, why ?? "")) yield break;
            string set = RecompWristTest.SetRow(lod, 2);
            yield return RecompWristTest.Settle();
            Check("graphics: one step of LOD Distance lands in RecompSettings", set == null && Mathf.Approximately(RecompSettings.Current.lodBiasScale, RecompGraphics.LodScales[2]),
                  set ?? $"lod x{RecompSettings.Current.lodBiasScale}, want x{RecompGraphics.LodScales[2]}");
            Check("graphics: the ConfiguR row shows it (the mirror)", cGraphics != null && Mathf.Approximately(SliderValue(cGraphics.LodDistance), 2f),
                  cGraphics != null ? "ConfiguR slider " + SliderValue(cGraphics.LodDistance) : "no ConfiguR");
            string labels2 = RecompWristSections.Plain(RecompGraphics.LodLabels())[2];
            Check("graphics: the wrist row reads the step's text", lod.Shown() == labels2, $"\"{lod.Shown()}\", want \"{labels2}\"");
            if (cGraphics != null)
            {
                var slider = cGraphics.LodDistance.GetComponentInChildren<Slider>(true);
                slider.value = 1f;   // the ConfiguR slider's own event path, as a drag
                yield return RecompWristTest.Settle();
                string want = RecompWristSections.Plain(RecompGraphics.LodLabels())[1];
                Check("graphics: a change on ConfiguR shows on the wrist (the same change event)", lod.FieldIndex() == 1 && lod.Shown() == want,
                      $"wrist index {lod.FieldIndex()}, \"{lod.Shown()}\", want \"{want}\"");
            }
            // Reset to Quest Defaults alone on the last screen
            for (int guard = 0; guard < 10 && v.Screen < v.ScreenCount - 1; guard++) yield return RecompWristTest.PressControl(RecompWrist.Next);
            var last = v.Rows.Where(r => r != null && r.gameObject.activeSelf).ToList();
            Check("graphics: Reset to Quest Defaults is alone on the last screen", last.Count == 1 && last[0].Row.Label == RecompPage.RowReset,
                  string.Join(", ", last.Select(r => r.Row.Label)) + $" on screen {v.Screen + 1} of {v.ScreenCount}");
            string press = RecompWristTest.PressRow(RecompPage.RowReset);
            yield return RecompWristTest.Settle();
            Check("graphics: Reset to Quest Defaults puts the Quest values back", press == null && RecompSettings.Current.GraphicsAreDefault, press ?? RecompSettings.Current.ToString());
            yield return RecompWristTest.PressControl(RecompWrist.Back);
        }

        // ---------------------------------------------------------------- every section: fit and pictures

        IEnumerator Sections()
        {
            var s = RecompWristTest.Live(out string why);
            if (!Check("sections: the RETUBED page is there", s != null, why ?? "")) yield break;
            var keys = new List<string> { RecompWristSections.GraphicsKey, RecompWristSections.SpectatorKey, RecompWristSections.EffectsKey, RecompWristSections.DesktopKey };
            if (RecompPsvr2.Available) keys.Add(RecompWristSections.Psvr2Key);
            foreach (var key in keys)
            {
                yield return RecompWristTest.OpenPage(key, w => why = w);
                if (!Check($"sections: {key} opens", why == null, why ?? "")) continue;
                var v = s.Current;
                Check($"sections: {v.Page.Title}: its title fits", RecompWristTest.Fits(v.Title, v.Title != null ? v.Title.rectTransform : null, out string tf), tf);
                for (int screen = 0; screen < v.ScreenCount; screen++)
                {
                    var bad = new List<string>();
                    int rows = 0;
                    foreach (var r in v.Rows.Where(x => x != null && x.gameObject.activeSelf))
                    {
                        rows++;
                        foreach (var (what, t, area) in RecompWristTest.Texts(r))
                            if (!RecompWristTest.Fits(t, area, out string f)) bad.Add($"{r.Row.Label} {what}: {f}");
                    }
                    Check($"sections: {v.Page.Title} screen {screen + 1}: every label fits its control", bad.Count == 0 && rows > 0, bad.Count == 0 ? $"{rows} row(s)" : string.Join(" | ", bad));
                    yield return RecompWristTest.Picture(pictures, $"wrist_{key.Replace("retubed_", "")}_{screen + 1}", this);
                    if (screen < v.ScreenCount - 1) yield return RecompWristTest.PressControl(RecompWrist.Next);
                }
                yield return RecompWristTest.PressControl(RecompWrist.Back);
            }
        }

        // ---------------------------------------------------------------- paging (three test pages through the public hook)

        IEnumerator Paging()
        {
            var s = RecompWristTest.Live(out string why);
            if (!Check("paging: the RETUBED page is there", s != null, why ?? "")) yield break;
            var added = new List<WristMenu.Page>();
            for (int i = 1; i <= 3; i++)
            {
                var p = s.Menu.PortAddPage("porttest_paging_" + i, "Probe Page " + i);
                s.Menu.PortAddLabel(p.Key, "Paging test " + i);
                added.Add(p);
            }
            yield return RecompWristTest.Settle();
            int n = RecompWrist.Entries(s).Count;
            Check("paging: the list has two screens with the counter 1/2", n > RecompWrist.PerScreen && s.ListControls.gameObject.activeInHierarchy && s.ListCounter.text == "1/2",
                  $"{n} entries, counter \"{s.ListCounter.text}\", controls {(s.ListControls.gameObject.activeInHierarchy ? "shown" : "hidden")}");
            yield return RecompWristTest.PressControl(RecompWrist.Next);
            var second = RecompWristTest.ListShown();
            Check("paging: Next shows the second screen, 2/2, with the test pages", s.ListCounter.text == "2/2" && second.Contains("Probe Page 3"), $"\"{s.ListCounter.text}\": {string.Join(", ", second)}");
            yield return RecompWristTest.PressControl(RecompWrist.Previous);
            Check("paging: Previous shows the first screen again", s.ListCounter.text == "1/2" && RecompWristTest.ListShown().First() == RecompWristSections.GraphicsTitle,
                  $"\"{s.ListCounter.text}\": {string.Join(", ", RecompWristTest.ListShown())}");
            foreach (var p in added) p.PortRemove();
            yield return RecompWristTest.Settle();
            Check("paging: the test pages removed, one screen and no controls", !s.ListControls.gameObject.activeSelf && !RecompWristTest.ListShown().Any(x => x.StartsWith("Probe Page")),
                  string.Join(", ", RecompWristTest.ListShown()));
        }
    }

    /// <summary>the wrist probes' shared steps: the hold, presses as the player's, the fit of a text, pictures</summary>
    public static class RecompWristTest
    {
        const float Distance = 0.45f;
        static WristMenuManager held;
        static GameObject heldOpen, heldClosed;
        static bool managerWasEnabled;
        static Vector3 eye, eyeForward, eyeUp;

        public static RecompWrist.Screen Live(out string why)
        {
            why = null;
            var h = RecompWrist.LiveHandler();
            if (h == null) { why = "this scene has no wrist menu"; return null; }
            var s = RecompWrist.ScreenOf(h);
            if (s == null) why = "the live wrist menu has no RETUBED tab" + (RecompWrist.YieldReason != null ? " (" + RecompWrist.YieldReason + ")" : RecompWrist.Missing != null ? " (" + RecompWrist.Missing + ")" : "");
            return s;
        }

        /// <summary>the live menu's open menu at full scale, its canvas facing the head camera, 0.45 m in front of it; its manager off while held</summary>
        public static string Hold()
        {
            var h = RecompWrist.LiveHandler();
            if (h == null) return "this scene has no wrist menu";
            var m = RecompWrist.ManagerOf(h);
            if (m == null) return "the wrist menu has no manager";
            var cam = Camera.main;
            if (cam == null) return "there is no head camera";
            heldOpen = RecompWrist.ManagerOpen.GetValue(m) as GameObject;
            heldClosed = RecompWrist.ManagerClosed?.GetValue(m) as GameObject;
            if (heldOpen == null) return "the wrist menu has no open menu";
            if (held != m) { managerWasEnabled = m.enabled; m.enabled = false; }
            held = m;
            eye = cam.transform.position;
            eyeForward = cam.transform.forward;
            eyeUp = cam.transform.up;
            Pose();
            return null;
        }

        public static void Pose()
        {
            if (heldOpen == null) return;
            if (!heldOpen.activeSelf) heldOpen.SetActive(true);
            if (heldClosed != null && heldClosed.activeSelf) heldClosed.SetActive(false);
            var t = heldOpen.transform;
            t.localScale = Vector3.one;
            var canvas = heldOpen.GetComponentInChildren<Canvas>(true);
            Quaternion want = Quaternion.LookRotation(eyeForward, eyeUp);
            if (canvas != null) t.rotation = want * Quaternion.Inverse(Quaternion.Inverse(t.rotation) * canvas.transform.rotation);
            else t.rotation = want;
            var h = heldOpen.GetComponentInChildren<Handler>(true);
            var center = h != null ? Center(h.transform) : t.position;
            t.position += eye + eyeForward * Distance - center;
        }

        static Vector3 Center(Transform t) => t is RectTransform rt ? rt.TransformPoint(rt.rect.center) : t.position;

        public static void Release()
        {
            if (held != null) held.enabled = managerWasEnabled;
            held = null;
            heldOpen = heldClosed = null;
        }

        /// <summary>frames for a press to take: the page's slide, the layout</summary>
        public static IEnumerator Settle()
        {
            float end = Time.realtimeSinceStartup + 0.4f;
            while (Time.realtimeSinceStartup < end) { Pose(); yield return null; }
            Canvas.ForceUpdateCanvases();
        }

        /// <summary>holds the menu open and waits until RETUBED's page is built on it. done gets null, else why not</summary>
        public static IEnumerator Open(float seconds, Action<string> done)
        {
            float end = Time.realtimeSinceStartup + seconds;
            string why;
            while (true)
            {
                why = Hold();
                if (why == null && Live(out why) != null) break;
                if (Time.realtimeSinceStartup > end) { done(why); yield break; }
                RecompWrist.Scan();
                yield return null;
            }
            yield return Settle();
            done(null);
        }

        static void Click(ReactiveButton b) => b.OnPointerClick(new PointerEventData(EventSystem.current));

        public static string PressTab(string name)
        {
            var h = RecompWrist.LiveHandler();
            if (h == null) return "this scene has no wrist menu";
            var names = new List<string>();
            foreach (var b in RecompWrist.TabsOf(h))
            {
                string text = RecompWrist.TextOf(b);
                names.Add(text + (b.gameObject.activeInHierarchy ? "" : " (not shown)"));
                if (!string.Equals(text, name, StringComparison.OrdinalIgnoreCase) || !b.gameObject.activeInHierarchy) continue;
                var rb = b.GetComponent<ReactiveButton>();
                if (rb == null) return $"the tab {name} has no button";
                Click(rb);
                return null;
            }
            return $"the wrist menu shows no tab {name} (its tabs: {string.Join(", ", names)})";
        }

        /// <summary>presses a control of the RETUBED page that shows this text: an entry, Back, Previous, Next. Null when pressed</summary>
        public static string Press(string text)
        {
            var s = Live(out var why);
            if (s == null) return why;
            if (!s.Page.gameObject.activeInHierarchy) return "the RETUBED page is not shown";
            foreach (var b in s.Page.GetComponentsInChildren<ReactiveButton>(false))
            {
                if (b.GetComponent<RecompWristRow>() != null || !string.Equals(RecompWrist.TextOf(b), text, StringComparison.OrdinalIgnoreCase)) continue;
                if (RecompWrist.LooksDimmed(b)) return $"the control {text} is dimmed";
                Click(b);
                return null;
            }
            return $"the RETUBED page shows no control {text}";
        }

        public static IEnumerator PressControl(string text)
        {
            string why = Press(text);
            if (why != null) Debug.Log("[PortTest] wrist: INFO pressing " + text + ": " + why);
            yield return Settle();
        }

        public static List<string> ListShown()
        {
            var list = new List<string>();
            var s = Live(out _);
            if (s == null || !s.List.activeInHierarchy) return list;
            foreach (Transform t in s.List.transform)
                if (t.gameObject.activeSelf && t.name.StartsWith(RecompWrist.EntryPrefix, StringComparison.Ordinal)) list.Add(RecompWrist.TextOf(t));
            return list;
        }

        /// <summary>opens a page as the player does: the tab, Back to the list, paging to its entry, the entry</summary>
        public static IEnumerator OpenPage(string key, Action<string> done)
        {
            string why = null;
            yield return Open(30f, w => why = w);
            if (why != null) { done(why); yield break; }
            var s = Live(out why);
            if ((int)s.Handler.CurrentState != s.State)
            {
                why = PressTab(RecompWrist.TabText);
                if (why != null) { done(why); yield break; }
                yield return Settle();
            }
            if (s.Current != null) yield return PressControl(RecompWrist.Back);
            var page = s.Menu.PortPage(key);
            if (page == null) { done($"the menu has no page {key}"); yield break; }
            for (int guard = 0; guard < 20; guard++)
            {
                int i = s.Shown.IndexOf(page);
                if (i < 0) { done($"the list does not show the page {page.Title}"); yield break; }
                int want = RecompWrist.ScreenOfEntry(i);
                if (want == s.ListScreen) break;
                yield return PressControl(want > s.ListScreen ? RecompWrist.Next : RecompWrist.Previous);
            }
            why = Press(page.Title);
            if (why != null) { done(why); yield break; }
            yield return Settle();
            done(s.Current != null && s.Current.Page == page ? null : $"the RETUBED page shows {(s.Current != null ? s.Current.Page.Title : "its list")}, not {page.Title}");
        }

        /// <summary>the row with this label on the open page, paging to it. Null with why when it is not there</summary>
        public static RecompWristRow RowOf(string label, out string why)
        {
            why = null;
            var s = Live(out why);
            if (s == null) return null;
            var v = s.Current;
            if (v == null) { why = "no page is open"; return null; }
            var w = v.Rows.FirstOrDefault(x => x != null && x.Row.Label == label);
            if (w == null) { why = $"the page {v.Page.Title} has no row {label}"; return null; }
            if (!w.ShownNow) { why = $"the row {label} is hidden now"; return null; }
            for (int guard = 0; guard < 20 && !w.gameObject.activeSelf; guard++)
            {
                int i = v.Rows.IndexOf(w), firstOn = v.Rows.FindIndex(x => x != null && x.gameObject.activeSelf);
                if (i > firstOn) v.Screen++; else v.Screen--;
                RecompWrist.ShowRows(s, v);
            }
            if (!w.gameObject.activeSelf) why = $"the row {label} is not on any screen";
            return w.gameObject.activeSelf ? w : null;
        }

        /// <summary>
        /// the row with this label on the open page, paged to with Next and Previous as the player does, then a settle: a
        /// field just shown must run its own first frame before it is moved (the game's slider reads its position then)
        /// </summary>
        public static IEnumerator ToRow(string label, Action<RecompWristRow, string> done)
        {
            var s = Live(out string why);
            var v = s != null ? s.Current : null;
            var w = v != null ? v.Rows.FirstOrDefault(x => x != null && x.Row.Label == label) : null;
            if (w == null || !w.ShownNow) { done(null, why ?? (v == null ? "no page is open" : $"the row {label} is not on the page or hidden")); yield break; }
            for (int guard = 0; guard < 10 && !w.gameObject.activeSelf; guard++)
            {
                int i = v.Rows.IndexOf(w), firstOn = v.Rows.FindIndex(x => x != null && x.gameObject.activeSelf);
                yield return PressControl(i > firstOn ? RecompWrist.Next : RecompWrist.Previous);
            }
            yield return Settle();
            done(w.gameObject.activeSelf ? w : null, w.gameObject.activeSelf ? null : $"the row {label} is not on any screen");
        }

        /// <summary>presses a row as the player does: a button's click, a toggle's other side. Null when pressed</summary>
        public static string PressRow(string label)
        {
            var w = RowOf(label, out string why);
            if (w == null) return why;
            if (RecompWrist.LooksDimmed(w)) return $"the row {label} is dimmed";
            if (w.Row.Kind == WristRowKind.Button) return w.SetIndex(0);
            if (w.Row.Kind == WristRowKind.Toggle) return w.SetIndex(w.FieldIndex() == 1 ? 0 : 1);
            return $"the row {label} takes no press";
        }

        public static string SetRow(RecompWristRow w, int index)
        {
            if (w == null) return "no row";
            if (RecompWrist.LooksDimmed(w)) return $"the row {w.Row.Label} is dimmed";
            return w.SetIndex(index);
        }

        /// <summary>the rows on the screen follow each other with only the spacing between them: nothing hidden takes room</summary>
        public static bool NoGaps(RecompWrist.View v, out string why)
        {
            var root = (RectTransform)v.Root.transform;
            LayoutRebuilder.ForceRebuildLayoutImmediate(root);
            var shown = new List<RectTransform>();
            foreach (Transform t in root) if (t.gameObject.activeSelf) shown.Add((RectTransform)t);
            var parts = new List<string>();
            bool ok = shown.Count >= 2;
            for (int i = 1; i < shown.Count; i++)
            {
                float prevBottom = shown[i - 1].localPosition.y - shown[i - 1].rect.height * shown[i - 1].pivot.y;
                float top = shown[i].localPosition.y + shown[i].rect.height * (1f - shown[i].pivot.y);
                float gap = prevBottom - top;
                parts.Add($"{shown[i].name.Replace(RecompWrist.RowPrefix, "")} {gap:F1}");
                if (Mathf.Abs(gap - RecompWrist.Spacing) > 0.6f) ok = false;
            }
            why = $"{shown.Count} children, gaps (want {RecompWrist.Spacing:F0}): " + string.Join(", ", parts);
            return ok;
        }

        /// <summary>the texts of a row and the rect each must fit in</summary>
        public static IEnumerable<(string what, TMP_Text text, RectTransform area)> Texts(RecompWristRow r)
        {
            if (r.LabelText != null) yield return ("label", r.LabelText, r.LabelText.rectTransform);
            if (r.ValueText != null) yield return ("value", r.ValueText, r.ValueText.rectTransform);
            if (r.Row.Kind == WristRowKind.Button && r.Text != null) yield return ("text", r.Text, r.Text.rectTransform);
            if (r.Row.Kind == WristRowKind.Label && r.Text != null) yield return ("text", r.Text, (RectTransform)r.transform);
        }

        /// <summary>the text as drawn (TMP's text bounds, in world units) no taller and no wider than the area, on its lines, and not cut</summary>
        public static bool Fits(TMP_Text t, RectTransform area, out string why)
        {
            why = null;
            if (t == null || area == null) { why = "no text or no area"; return false; }
            t.ForceMeshUpdate();
            var c = new Vector3[4];
            area.GetWorldCorners(c);
            float areaH = Vector3.Distance(c[0], c[1]), areaW = Vector3.Distance(c[1], c[2]);
            var b = t.textBounds;
            var sc = t.transform.lossyScale;
            float textH = b.size.y * Mathf.Abs(sc.y), textW = b.size.x * Mathf.Abs(sc.x);
            int lines = t.textInfo != null ? t.textInfo.lineCount : -1;
            why = $"\"{t.text.Replace("\n", " / ")}\" {lines} line(s), text {textW * 1000f:F1} x {textH * 1000f:F1} mm, area {areaW * 1000f:F1} x {areaH * 1000f:F1} mm, size {t.fontSize:F1}{(t.isTextOverflowing ? ", cut" : "")}";
            return lines >= 1 && textH <= areaH + 1e-5f && textW <= areaW + 1e-5f && !t.isTextOverflowing;
        }

        /// <summary>a picture of the held menu from the head camera toward the menu's center, as a PNG in dir (nothing without a dir)</summary>
        public static IEnumerator Picture(string dir, string name, NewBuildProbe probe)
        {
            if (string.IsNullOrEmpty(dir) || heldOpen == null) yield break;
            Pose();
            yield return null;
            var main = Camera.main;
            var h = heldOpen.GetComponentInChildren<Handler>(true);
            if (main == null || h == null) { Debug.Log($"[PortTest] wrist: INFO picture {name}: no camera or menu"); yield break; }
            var go = new GameObject("PortTest.WristPicture");
            try
            {
                var cam = go.AddComponent<Camera>();
                cam.CopyFrom(main);
                cam.enabled = false;
                cam.stereoTargetEye = StereoTargetEyeMask.None;
                cam.fieldOfView = 50f;
                var center = Center(h.transform);
                cam.transform.SetPositionAndRotation(eye, Quaternion.LookRotation(center - eye, eyeUp));
                var rt = new RenderTexture(1600, 1000, 24, RenderTextureFormat.ARGB32);
                cam.targetTexture = rt;
                var req = new RenderPipeline.StandardRequest();
                if (RenderPipeline.SupportsRenderRequest(cam, req)) { req.destination = rt; RenderPipeline.SubmitRenderRequest(cam, req); }
                else cam.Render();
                var prev = RenderTexture.active;
                RenderTexture.active = rt;
                var tex = new Texture2D(rt.width, rt.height, TextureFormat.RGBA32, false);
                tex.ReadPixels(new Rect(0, 0, rt.width, rt.height), 0, 0);
                tex.Apply();
                RenderTexture.active = prev;
                Directory.CreateDirectory(dir);
                File.WriteAllBytes(Path.Combine(dir, name + ".png"), tex.EncodeToPNG());
                UnityEngine.Object.Destroy(tex);
                cam.targetTexture = null;
                rt.Release();
                UnityEngine.Object.Destroy(rt);
                Debug.Log($"[PortTest] wrist: INFO picture {name}.png in {dir}");
            }
            finally { UnityEngine.Object.Destroy(go); }
        }
    }
}
