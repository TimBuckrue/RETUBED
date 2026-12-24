using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using Footlong;
using Footlong.Content;
using Footlong.PCG;
using Footlong.VendOS.RecyclR;
using UnityEngine;
using UnityEngine.UI;
using VOS = Footlong.VendOS.VendOS;

namespace PortTest
{
    // -porttest-withdraw (desktop, no headset; with -porttest-facility so a Facility level with its Vendo exists):
    // the Facility Vendo's resource withdraw ("extract") screen and the bag stacking path of boot_play_1208_174959.log.
    // The game pauses (timeScale 0) when its window loses focus; the probe blocks that for its run
    // (Pause.BlockPauseUnpause) unless -porttest-withdraw-allowpause. The game clears the block itself at the end of
    // every scene load (FLSceneManager's load state machine sets BlockPauseUnpause = false), so the probe sets it again
    // once the Facility level is up. A paused game stops the pooper between cubes (WaitForSecondsAsync of
    // _timePerPoop runs on scaled time) and keeps IsPooping true, which disables every withdraw button: a step that
    // starts with the pooper still busy fails as such ("the pooper is idle before the step"), with the pause state.
    //
    // Since build v200596 the screen has one button per resource (meat / mustard / metal), an amount slider and Extract
    // Everything (v200584 had a one-cube and an all button per resource). Addresses are the v200596 Quest build's.
    //  A  Amount slider. Its position is set as a drag sets it (Slider.value -> onValueChanged -> the listener that
    //     ResourceExtractionSection.Initialize adds: UpdateExtractionAmount 0x4F425DC). Oracle (its table at 0x1A0F4E0):
    //     _currentExtractionValue = 200 / 500 / 1000 / 200 for positions 0 / 1 / 2 / 3. Position 3 is "all": its 200 is
    //     only the minimum the buttons ask for; PoopMeat / PoopMustard / PoopMetal read the slider and withdraw the whole
    //     amount there.
    //  R  Button rule. The run's resources are set through the game's own API (VendOS.InternalCurrency, the static the
    //     Facility Vendo keeps per level), the slider is put at a position, then ResourceExtractionSection.Update runs
    //     (the game's per-frame code, called once more by the probe so the state is fresh). Oracle (Update 0x4F42644):
    //     `ldr w8,[x19,#0x64]; cmp w8,wN; cset w1,le` -> each resource button is enabled iff ITS OWN 32-bit amount >=
    //     the slider's amount and the pooper is not busy (meat <- Meat, mustard <- Mustard, metal <- Metal); Extract
    //     Everything iff any amount > 199 (`cmp wN,#0xc7`), whatever the slider and the pooper. Cases: the user's (Meat
    //     150 / Mustard 201 / Metal 0), the #490 cases (Meat below the amount with some Metal: the decompile packs
    //     Meat|Metal<<32 into one long), the edges 199 / 200 / 201, 499 / 500 / 501, 999 / 1000 / 1001.
    //     Colors are reported (INFO): the Selectable tint (normalColor when enabled, disabledColor when not).
    //  W  Withdraw with the mustard button: its onClick (its persistent listener, as a VR click runs it; PoopMustard
    //     when it has none), or PoopMustard itself when the button is gray (what a click would run if it got through).
    //     Oracle: PoopMustard (0x4F42C28) asks for the slider's amount, or the whole Mustard at "all";
    //     ResourcePooper.PoopResourceType (0x4E1340C) takes min(asked, Mustard), nothing when that is < 200, and splits it
    //     with BuildMinimalModulePlan (0x4E11D38, see Plan); each cube's value is subtracted before its spawn and refunded
    //     only when the table has no room (DoPoopModule 0x4E12350; TryAdvanceCursorForItem, #491). Cases: 199 / 201 / 200
    //     at 200, 700 at 500, 1000 at 1000, 700 and 450 at "all". PASS if Mustard drops by the plan's sum, exactly the
    //     plan's cubes (1000 / 500 / 200 unit items of the pooper's mustard config) appear, the "could not export" text
    //     stays hidden, and no exception is logged.
    //  S  Bag stacking (GridStorage.AddToStack). Two loose Throwables with one MultiGrabProfile are stored into a bag's
    //     grid (GridStorage.Store, ignoreTransform, isPlayerInput false): the second goes through FindFirstSpotInGrid's
    //     stack target -> AddToStack. Oracle: no exception, one grid entry holding a multi-grab of 2.
    //     A third item stored with isPlayerInput true: the Quest build invokes onPlayerStoreOrRemove without a null
    //     check (0x4CB7AC4 `ldr x8,[x19,#0x110]; cbz x8 -> NullReferenceException`) and only InVentO subscribes it,
    //     so a bag throws the same NRE on Quest (game's own, the user's log): PASS if the only exception is that NRE in
    //     AddToStack and the stack still grew (StackStorables and GridStored.Store run before it).
    // Logs "[PortTest] withdraw: PASS|FAIL|INFO <check> | <detail>" and "[PortTest] withdraw: N passed, M failed".
    public sealed class WithdrawProbe : MonoBehaviour
    {
        const BindingFlags Any = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static;

        static bool Has(string name) => Array.IndexOf(Environment.GetCommandLineArgs(), name) >= 0;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (!Has("-porttest-withdraw")) return;
            var go = new GameObject("PortTest.WithdrawProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<WithdrawProbe>();
        }

        int passed, failed;
        static void Log(string s) => Debug.Log("[PortTest] withdraw: " + s);
        void Info(string what, string detail = "") => Log("INFO " + what + (detail.Length > 0 ? " | " + detail : ""));
        void Check(string what, bool ok, string detail = "")
        {
            if (ok) passed++; else failed++;
            Log((ok ? "PASS " : "FAIL ") + what + (detail.Length > 0 ? " | " + detail : ""));
        }

        // ---- log capture ----------------------------------------------------------------------------------------
        struct Logged { public string message, stack; public LogType type; }
        readonly List<Logged> logged = new List<Logged>();
        void OnEnable() { Application.logMessageReceived += OnLog; }
        void OnDisable() { Application.logMessageReceived -= OnLog; }
        void OnLog(string message, string stack, LogType type)
        {
            if (message.StartsWith("[PortTest]")) return;
            if (type == LogType.Exception && logged.Count < 500) logged.Add(new Logged { message = message, stack = stack ?? "", type = type });
        }
        static string FirstGameFrame(string stack)
        {
            foreach (var line in stack.Split('\n'))
                if (line.Contains("Footlong.")) return line.Trim();
            return "";
        }
        static string Short(Logged l) => l.message + (FirstGameFrame(l.stack).Length > 0 ? " at " + FirstGameFrame(l.stack) : "");
        static string Describe(Exception e)
        {
            while (e is TargetInvocationException && e.InnerException != null) e = e.InnerException;
            return e.GetType().Name + ": " + e.Message;
        }
        static object Get(object o, string field) => o.GetType().GetField(field, Any).GetValue(o);

        // ---- the Facility Vendo -----------------------------------------------------------------------------------
        VOS vendOS;
        ResourceExtractionSection section;
        ResourcePooper pooper;
        Button meatBtn, mustardBtn, metalBtn, everything;
        Slider slider;
        Component couldNot;   // TMP_Text (PortTest.Game has no TMPro reference)

        static string PathOf(Transform t)
        {
            var parts = new List<string>();
            for (; t != null; t = t.parent) parts.Insert(0, t.name + (t.gameObject.activeSelf ? "" : "(off)"));
            return string.Join("/", parts);
        }

        // exception type, message and the top game/kit frames (Describe() alone hid where the setup NRE came from)
        static string Full(Exception e)
        {
            while (e is TargetInvocationException && e.InnerException != null) e = e.InnerException;
            var frames = (e.StackTrace ?? "").Split('\n').Select(l => l.Trim()).Where(l => l.Length > 0).Take(4);
            return e.GetType().Name + ": " + e.Message + " @ " + string.Join(" <- ", frames);
        }

        // the level's own Facility generation must be done (as CombatProbe waits) before any Vendo is chosen: the Hub's
        // VendoMK1 VendOS is inactive and has not run Start (InHubMode still false) while the Hub scene unloads
        static bool LevelReady()
        {
            if (Facility.Run == null || Singleton<Facility>.I == null) return false;
            var gen = FindFirstObjectByType<GridLevelGenerator>();
            return gen != null && gen.DoneGenerating;
        }

        // candidates: every VendOS (inactive too) in a loaded scene other than the Hub's, whose Vendo has a pooper and
        // which holds a ResourceExtractionSection (inactive too). Logged, so a missing one says why.
        List<VOS> Candidates(bool log)
        {
            var list = new List<VOS>();
            foreach (var v in FindObjectsByType<VOS>(FindObjectsInactive.Include, FindObjectsSortMode.None))
            {
                if (v == null || !v.gameObject.scene.IsValid()) continue;
                var sec = v.GetComponentsInChildren<ResourceExtractionSection>(true).FirstOrDefault();
                Vendo vendo = null; ResourcePooper p = null;
                try { vendo = v.Vendo; p = vendo != null ? vendo.Pooper : null; } catch (Exception) { }
                bool facilityScene = Singleton<Facility>.I != null && v.gameObject.scene == Singleton<Facility>.I.gameObject.scene;
                if (log) Info("VendOS candidate", $"{PathOf(v.transform)} (scene '{v.gameObject.scene.name}', facility scene {facilityScene}): vendo {(vendo != null ? vendo.name : "null")}, pooper {(p != null)}, section {(sec != null ? PathOf(sec.transform) : "none")}, apps {v.AllApps.Count}, InHubMode {v.InHubMode}");
                if (sec != null) list.Add(v);
            }
            // the Facility scene's own first
            return list.OrderByDescending(v => Singleton<Facility>.I != null && v.gameObject.scene == Singleton<Facility>.I.gameObject.scene).ToList();
        }

        // bring a VendOS up the game's way (as RecompProbe / StringsProbe): switch on inactive ancestors, let Start run
        // (ScrapeApps, InitUnlockedApps, the mode flags), then open the RecyclR app, whose Initialize calls
        // ResourceExtractionSection.Initialize(vendOS)
        IEnumerator BringUp(VOS v)
        {
            var switched = new List<string>();
            for (Transform t = v.transform; t != null; t = t.parent)
                if (!t.gameObject.activeSelf) { switched.Add(t.name); t.gameObject.SetActive(true); }
            if (!v.enabled) { switched.Add("VendOS component"); v.enabled = true; }
            if (switched.Count > 0) Info("switched on", string.Join(", ", switched));
            for (int i = 0; i < 10 && v.AllApps.Count == 0; i++) yield return null;
            if (v.AllApps.Count == 0)
            {
                Info("VendOS.Start has not run (no apps): running it");
                try { typeof(VOS).GetMethod("Start", Any)?.Invoke(v, null); } catch (Exception e) { Info("VendOS.Start threw", Full(e)); }
                yield return null;
            }
            var app = v.AllApps.FirstOrDefault(a => a is RecyclR);
            if (app == null) { Info("no RecyclR app in this VendOS", string.Join(", ", v.AllApps.Select(a => a.GetType().Name))); yield break; }
            try { v.NavigateAppState(app, null); Info("RecyclR opened (VendOS.NavigateAppState)"); }
            catch (Exception e) { Info("NavigateAppState(RecyclR) threw", Full(e)); }
            for (int i = 0; i < 5; i++) yield return null;
        }

        IEnumerator FindVendo()
        {
            float t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < 480f && !LevelReady()) yield return new WaitForSecondsRealtime(1f);
            if (!LevelReady()) { Check("Facility level generated within 480 s", false, $"run {Facility.Run != null}, Facility {Singleton<Facility>.I != null}"); yield break; }
            Info("level generated", $"Facility scene '{Singleton<Facility>.I.gameObject.scene.name}'");
            List<VOS> cands = null;
            for (float w = Time.realtimeSinceStartup + 60f; Time.realtimeSinceStartup < w;)
            {
                cands = Candidates(false);
                if (cands.Count > 0) break;
                yield return new WaitForSecondsRealtime(1f);
            }
            cands = Candidates(true);
            foreach (var v in cands)
            {
                yield return BringUp(v);
                if (v == null) continue;
                ResourcePooper p = null;
                try { p = v.Vendo != null ? v.Vendo.Pooper : null; } catch (Exception) { }
                Info("after bring-up", $"{PathOf(v.transform)}: InHubMode {v.InHubMode}, UseResources {v.UseResources}, pooper {(p != null)}, current app {(v.CurrentApp != null ? v.CurrentApp.GetType().Name : "none")}");
                if (v.InHubMode || p == null) continue;
                vendOS = v; pooper = p; section = v.GetComponentsInChildren<ResourceExtractionSection>(true).First();
                yield break;
            }
        }

        string Setup()
        {
            string step = "section._vendOS";
            try
            {
                if (Get(section, "_vendOS") == null) { section.Initialize(vendOS); Info("section had no VendOS after RecyclR opened: ResourceExtractionSection.Initialize(vendOS) called (as RecyclR.Initialize does)"); }
                var missing = new List<string>();
                // private serialized fields (ResourceExtractionSection.cs:15-30): reflection by name
                Button B(string f) { var b = (Button)Get(section, f); if (b == null) missing.Add(f); return b; }
                step = "buttons";
                meatBtn = B("_meatButton"); mustardBtn = B("_mustardButton"); metalBtn = B("_metalButton");
                everything = B("_extractEverythingButton");
                step = "slider";
                slider = (Slider)Get(section, "_amountSlider");
                if (slider == null) missing.Add("_amountSlider");
                couldNot = (Component)Get(section, "_couldNotExportEverythingText");
                if (missing.Count > 0) return "null serialized button(s) / slider on " + PathOf(section.transform) + ": " + string.Join(", ", missing);
                step = "GetCurrency";
                string res = Str(Cur());
                Info("Facility Vendo", $"'{PathOf(vendOS.transform)}', UseResources {vendOS.UseResources} (false in a sandbox-vendo run: the UI is hidden but the code is the same), section {PathOf(section.transform)} active {section.isActiveAndEnabled}, pooper busy {pooper.IsPooping}, could-not-export text {(couldNot != null)}, resources {res}");
                Info("amount slider", $"{PathOf(slider.transform)}: min {slider.minValue}, max {slider.maxValue}, whole numbers {slider.wholeNumbers}, value {slider.value}, extraction amount {ExtractionValue()}, persistent listeners {slider.onValueChanged.GetPersistentEventCount()}");
                step = "mustard config";
                var cfg = MustardConfig();
                Info("mustard units (ResourcePooper._mustardConfig)", $"1000 {Name(cfg.ThousandUnitResolvedDef)}, 500 {Name(cfg.FiveHundredUnitResolvedDef)}, 200 {Name(cfg.TwoHundredUnitResolvedDef)}");
                step = "listeners";
                for (int i = 0; i < mustardBtn.onClick.GetPersistentEventCount(); i++)
                    Info("mustard button listener", $"{mustardBtn.onClick.GetPersistentTarget(i)?.GetType().Name}.{mustardBtn.onClick.GetPersistentMethodName(i)}");
                return null;
            }
            catch (Exception e) { return $"step '{step}': {Full(e)}"; }
        }

        Currencies Cur() => vendOS.GetCurrency();
        void SetCur(int meat, int metal, int mustard) => vendOS.InternalCurrency = new Currencies { Meat = meat, Metal = metal, Mustard = mustard, Money = 0 };
        static string Str(Currencies c) => $"Meat {c.Meat}, Metal {c.Metal}, Mustard {c.Mustard}";

        void RunUpdate() => typeof(ResourceExtractionSection).GetMethod("Update", Any).Invoke(section, null);

        // ---- the amount slider and the withdraw plan (v200596) ----------------------------------------------------
        // UpdateExtractionAmount (0x4F425DC, ResourceExtractionSection.cs:64): (int)slider value 0..3 indexes the table
        // {200, 500, 1000, 200} (0x1A0F4E0) into _currentExtractionValue; any other value puts the slider back to 0 and
        // uses 200. Position 3 is "all": PoopMeat (0x4F42824) / PoopMustard (0x4F42C28) / PoopMetal (0x4F42AE8) ask for the
        // whole amount when `(int)_amountSlider.value == 3`, else for _currentExtractionValue.
        static readonly int[] SliderAmount = { 200, 500, 1000, 200 };
        const int All = 3;
        static string PosName(int pos) => pos == All ? "all" : SliderAmount[pos].ToString();
        int ExtractionValue() => (int)Get(section, "_currentExtractionValue");   // private int (ResourceExtractionSection.cs:40)
        void SetSlider(int pos) { slider.value = pos; }   // Slider.value -> Set(value, sendCallback: true) -> onValueChanged

        // ResourcePooper.BuildMinimalModulePlan (0x4E11D38, ResourcePooper.cs:1618), the units of one withdrawal, largest
        // first as PoopResourceType (0x4E1340C) spawns them (1000s, then the 500, then the 200s): nothing below 200; else
        // q = amount / 200, r = amount % 200; one 500 when amount >= 400 and r >= 100 (it stands for two 200s and the 100);
        // the other q (- 2) 200-steps are (q / 5) x 1000 + (q % 5) x 200. The rest (< 200, or 100..199 below 400) stays.
        static List<int> Plan(int amount)
        {
            var plan = new List<int>();
            if (amount <= 199) return plan;
            int q = amount / 200, r = amount - q * 200;
            bool five = amount > 399 && r > 99;
            int k = five ? q - 2 : q;
            for (int i = 0; i < k / 5; i++) plan.Add(1000);
            if (five) plan.Add(500);
            for (int i = 0; i < k % 5; i++) plan.Add(200);
            return plan;
        }
        static string Units(List<int> l) => l.Count == 0 ? "none" : string.Join(", ", l);
        static string Name(UnityEngine.Object o) => o != null ? "'" + o.name + "'" : "null";

        // the pooper's mustard config (private struct field, ResourcePooper.cs:1277; its unit defs are public fields of
        // ResourceTypeConfig, resolved by ResourcePooper.Start -> InitializeConfig)
        ResourceTypeConfig MustardConfig() => (ResourceTypeConfig)Get(pooper, "_mustardConfig");
        static int UnitValue(ResourceTypeConfig c, ItemDef d) =>
            d == null ? 0 : d == c.ThousandUnitResolvedDef ? 1000 : d == c.FiveHundredUnitResolvedDef ? 500 : d == c.TwoHundredUnitResolvedDef ? 200 : 0;
        static ItemDef DefOf(Footlong.Serialization.SerializableObjectRoot r) => r.ItemDef.TryGetAsset(out ItemDef d) ? d : null;
        static HashSet<int> RootIds() => new HashSet<int>(FindObjectsByType<Footlong.Serialization.SerializableObjectRoot>(FindObjectsSortMode.None).Select(r => r.gameObject.GetInstanceID()));
        // the unit values of the config's items that appeared since `before`, largest first
        static List<int> NewUnits(HashSet<int> before, ResourceTypeConfig c) =>
            FindObjectsByType<Footlong.Serialization.SerializableObjectRoot>(FindObjectsSortMode.None)
                .Where(r => r != null && !before.Contains(r.gameObject.GetInstanceID()))
                .Select(r => UnitValue(c, DefOf(r))).Where(v => v > 0).OrderByDescending(v => v).ToList();

        static string Tint(Button b)
        {
            var cb = b.colors;
            string now = b.targetGraphic != null && b.isActiveAndEnabled ? " now " + (Color)b.targetGraphic.canvasRenderer.GetColor() : "";
            return $"{b.name}: interactable {b.interactable}, transition {b.transition}, normal {cb.normalColor}, disabled {cb.disabledColor}{now}";
        }

        IEnumerator Start()
        {
            bool holdPause = !Has("-porttest-withdraw-allowpause");
            bool blockBefore = Pause.BlockPauseUnpause;
            if (holdPause) { Pause.BlockPauseUnpause = true; Info("pausing on focus loss blocked for the run (Pause.BlockPauseUnpause)"); }

            yield return FindVendo();
            // the level load cleared the block (FLSceneManager sets BlockPauseUnpause = false when a scene has loaded)
            if (holdPause)
            {
                if (Pause.IsPaused) Info($"the game was paused when the level came up; unpausing for the run");
                if (Pause.IsPaused) Pause.ForceUnpauseGame();
                Pause.BlockPauseUnpause = true;
                Info("pausing on focus loss blocked again after the level load");
            }
            if (section == null) { Check("a Facility (non-Hub) Vendo with a pooper and a ResourceExtractionSection", false, "see the 'VendOS candidate' / 'after bring-up' lines (run with -porttest-facility)"); }
            else
            {
                for (float w = Time.realtimeSinceStartup + 3f; Time.realtimeSinceStartup < w;) yield return null;
                string err = Setup();
                if (err != null) Check("setup", false, err);
                else
                {
                    yield return SliderStep();
                    yield return RuleStep(150, 0, 201, 0, "the user's case");
                    yield return RuleStep(150, 50, 201, 0, "Meat < 200 with some Metal (#490)");
                    yield return RuleStep(150, 50, 0, 0, "Meat < 200 with some Metal, no Mustard (#490, Extract Everything)");
                    yield return RuleStep(199, 199, 199, 0, "199 everywhere");
                    yield return RuleStep(200, 200, 200, 0, "200 everywhere");
                    yield return RuleStep(201, 201, 201, 0, "201 everywhere");
                    yield return RuleStep(499, 500, 501, 1, "the 500 edge");
                    yield return RuleStep(150, 600, 0, 1, "Meat < 500 with Metal >= 500 (#490)");
                    yield return RuleStep(999, 1000, 1001, 2, "the 1000 edge");
                    yield return RuleStep(999, 0, 0, 2, "Meat between 200 and 1000: Extract Everything stays enabled");
                    yield return RuleStep(199, 200, 5000, All, "all: the 200 edge");
                    yield return WithdrawStep(199, 0);
                    yield return WithdrawStep(201, 0);
                    yield return WithdrawStep(200, 0);
                    yield return WithdrawStep(700, 1);
                    yield return WithdrawStep(1000, 2);
                    yield return WithdrawStep(700, All);
                    yield return WithdrawStep(450, All);
                    try { SetSlider(0); } catch (Exception) { }
                }
            }
            yield return StackStep();

            if (holdPause) { try { Pause.BlockPauseUnpause = blockBefore; } catch (Exception) { } }
            Log($"{passed} passed, {failed} failed");
        }

        // ---- A ----------------------------------------------------------------------------------------------------
        IEnumerator SliderStep()
        {
            for (float w = Time.realtimeSinceStartup + 15f; pooper.IsPooping && Time.realtimeSinceStartup < w;) yield return null;
            foreach (int pos in new[] { 1, 2, All, 0 })
            {
                string tag = $"A (slider position {pos})";
                try
                {
                    SetSlider(pos);
                    int v = ExtractionValue();
                    Check(tag + $": the extraction amount is {SliderAmount[pos]}{(pos == All ? " ('all': the buttons' minimum; the Poop methods take the whole amount)" : "")} (UpdateExtractionAmount 0x4F425DC)",
                          v == SliderAmount[pos] && Mathf.RoundToInt(slider.value) == pos,
                          $"slider value {slider.value} (min {slider.minValue}, max {slider.maxValue}), _currentExtractionValue {v}");
                }
                catch (Exception e) { Check(tag, false, Full(e)); }
                yield return null;
            }
        }

        // ---- R ----------------------------------------------------------------------------------------------------
        IEnumerator RuleStep(int meat, int metal, int mustard, int pos, string what)
        {
            string tag = $"R ({what}: slider {PosName(pos)}, Meat {meat}, Metal {metal}, Mustard {mustard})";
            for (float w = Time.realtimeSinceStartup + 15f; pooper.IsPooping && Time.realtimeSinceStartup < w;) yield return null;
            try
            {
                SetCur(meat, metal, mustard);
                SetSlider(pos);
                RunUpdate();
                bool idle = !pooper.IsPooping;
                int need = SliderAmount[pos];
                bool wMeat = idle && meat >= need, wMustard = idle && mustard >= need, wMetal = idle && metal >= need;
                bool wAll = meat > 199 || metal > 199 || mustard > 199;
                string got = $"meat {meatBtn.interactable}, mustard {mustardBtn.interactable}, metal {metalBtn.interactable}, everything {everything.interactable}";
                string want = $"meat {wMeat}, mustard {wMustard}, metal {wMetal}, everything {wAll}";
                Check(tag + $": each button enabled iff its own amount >= {need}, Extract Everything iff any amount >= 200 (Update 0x4F42644)", got == want,
                      $"want {want}; got {got}; extraction amount {ExtractionValue()}");
            }
            catch (Exception e) { Check(tag, false, Full(e)); yield break; }
            yield return new WaitForSecondsRealtime(0.3f);   // the tint fade (Selectable.colors.fadeDuration)
            try { Info(tag + ": colors", string.Join(" || ", new[] { meatBtn, mustardBtn, metalBtn, everything }.Select(Tint))); }
            catch (Exception e) { Info(tag + ": colors", Full(e)); }
        }

        // ---- W ----------------------------------------------------------------------------------------------------
        IEnumerator WithdrawStep(int mustard, int pos)
        {
            string tag = $"W (Mustard {mustard}, slider {PosName(pos)}, mustard button)";
            for (float w = Time.realtimeSinceStartup + 15f; pooper.IsPooping && Time.realtimeSinceStartup < w;) yield return null;
            Check(tag + ": the pooper is idle before the step (a busy pooper disables every withdraw button)", !pooper.IsPooping,
                  $"IsPooping {pooper.IsPooping} after 15 s; game paused {Pause.IsPaused}, timeScale {Time.timeScale}, pause blocked {Pause.BlockPauseUnpause}");
            var before = RootIds();
            logged.Clear();
            bool cannot = false;
            Action onCannot = () => cannot = true;
            pooper.OnCannotPoop = (Action)Delegate.Combine(pooper.OnCannotPoop, onCannot);
            // PoopMustard asks for the slider's amount, or the whole Mustard at "all"; PoopResourceType withdraws
            // min(asked, Mustard) as the plan (nothing when that is below 200)
            int asked = pos == All ? mustard : SliderAmount[pos];
            var plan = Plan(System.Math.Min(asked, mustard));
            ResourceTypeConfig cfg = default;
            try
            {
                cfg = MustardConfig();
                SetCur(0, 0, mustard);
                SetSlider(pos);
                RunUpdate();
                if (mustard >= SliderAmount[pos])
                {
                    Check(tag + ": button enabled before the press", mustardBtn.interactable, Tint(mustardBtn));
                    if (mustardBtn.onClick.GetPersistentEventCount() > 0) mustardBtn.onClick.Invoke();
                    else { Info(tag + ": the button has no persistent listener; calling PoopMustard"); section.PoopMustard(); }
                }
                else
                {
                    Check(tag + ": button disabled (gray)", !mustardBtn.interactable, Tint(mustardBtn));
                    section.PoopMustard();   // what a click would run if it got through
                }
            }
            catch (Exception e) { Check(tag + ": press", false, Full(e)); }
            yield return null;
            for (float w = Time.realtimeSinceStartup + 30f; pooper.IsPooping && Time.realtimeSinceStartup < w;) yield return null;
            yield return new WaitForSecondsRealtime(0.5f);
            pooper.OnCannotPoop = (Action)Delegate.Remove(pooper.OnCannotPoop, onCannot);
            int left = Cur().Mustard;
            List<int> units = new List<int>(); string err = "";
            try { units = NewUnits(before, cfg); } catch (Exception e) { err = "; " + Full(e); }
            bool textShown = couldNot != null && couldNot.gameObject.activeSelf;
            var ex = logged.ToList();
            if (plan.Count > 0)
            {
                Check(tag + $": the plan is withdrawn: Mustard drops by {plan.Sum()} (BuildMinimalModulePlan 0x4E11D38)", left == mustard - plan.Sum(),
                      $"Mustard {mustard} -> {left} (want {mustard - plan.Sum()}); plan [{Units(plan)}]");
                Check(tag + ": exactly the plan's cubes appear (1000 / 500 / 200 unit items of the mustard config)", units.SequenceEqual(plan),
                      $"want [{Units(plan)}], got [{Units(units)}]{err}");
                Check(tag + ": the pooper found room (no OnCannotPoop, 'could not export' hidden; #491)", !cannot && !textShown, $"OnCannotPoop {cannot}, text shown {textShown}");
            }
            else
            {
                Check(tag + ": nothing withdrawn below 200", left == mustard && units.Count == 0, $"Mustard {mustard} -> {left}, new cubes [{Units(units)}]{err}");
            }
            Check(tag + ": no exception", ex.Count == 0, string.Join(" || ", ex.Select(Short)));
            if (plan.Count > 0)
            {
                // let the shelf retract (Vendo.shouldSpawnShelfExtend is a BoolTimer): ResourcePooper.Update then marks
                // the grid for reset, so the next withdraw starts on an empty grid
                bool reset = false;
                for (float w = Time.realtimeSinceStartup + 5f; Time.realtimeSinceStartup < w && !(reset = (bool)Get(pooper, "_gridNeedsReset"));) yield return null;
                if (!reset) Info(tag + ": the shelf did not retract within 5 s (grid not marked for reset)");
            }
        }

        // ---- S ----------------------------------------------------------------------------------------------------
        static int StackSize(GridStorage grid, Storable member, out int entries)
        {
            var list = (System.Collections.IList)typeof(GridStorage).GetField("allStored", Any).GetValue(grid);
            entries = list.Count;
            foreach (object gs in list)
            {
                var st = (IStorage.ObjectStorage)gs.GetType().GetField("storage", Any).GetValue(gs);
                if (st.isMultiGrab && st.multiGrab != null && st.multiGrab.children.Any(c => c != null && c.Storable == member)) return st.multiGrab.children.Count;
                if (st.storable == member) return 1;
            }
            return 0;
        }

        IEnumerator StackStep()
        {
            const string tag = "S (bag stacking)";
            List<Throwable> items = null;
            GridStorage grid = null;
            try
            {
                items = FindObjectsByType<Throwable>(FindObjectsSortMode.None)
                    .Where(t => t != null && t.multiGrabProfile != null && !t.IsMultiGrab && !t.IsMultiGrabChild && t.Storable != null
                                && !t.Storable.IsInStorage && t.interactable != null && !t.interactable.IsBeingHeld)
                    .GroupBy(t => t.multiGrabProfile).Where(g => g.Count() >= 2 && g.Key.maxItemCount >= 2)
                    .OrderByDescending(g => System.Math.Min(g.Count(), g.Key.maxItemCount)).Select(g => g.Take(3).ToList()).FirstOrDefault();
                grid = FindObjectsByType<Bag>(FindObjectsSortMode.None)
                    .Where(b => b != null && b.storageGrids != null).SelectMany(b => b.storageGrids)
                    .Select(g => g?.grid).FirstOrDefault(g => g != null && g.isActiveAndEnabled);
            }
            catch (Exception e) { Info(tag + ": search", Full(e)); }
            if (items == null || grid == null) { Info(tag + ": not driven", $"stackable pair {(items != null)}, bag grid {(grid != null)}"); yield break; }
            Storable a = items[0].Storable, b = items[1].Storable;
            Info(tag + ": items", $"'{a.name}' + '{b.name}' ({items[0].multiGrabProfile.name}, max {items[0].multiGrabProfile.maxItemCount}) into '{grid.name}' of '{grid.transform.root.name}'");
            logged.Clear();
            try { grid.Store(a, false, true, false); } catch (Exception e) { Check(tag + ": first Store", false, Full(e)); yield break; }
            yield return null;
            try { grid.Store(b, false, true, false); } catch (Exception e) { Check(tag + ": second Store (AddToStack) threw", false, Full(e)); }
            yield return null;
            int n = StackSize(grid, a, out int entries);
            var ex = logged.ToList();
            Check(tag + ": second item stacks onto the first through AddToStack: no exception, stack of 2",
                  ex.Count == 0 && n == 2, $"stack {n}, grid entries {entries}; " + string.Join(" || ", ex.Select(Short)));

            if (items.Count < 3 || items[0].multiGrabProfile.maxItemCount < 3) { Info(tag + ": player-input variant not driven (no third item / max < 3)"); yield break; }
            Storable c = items[2].Storable;
            logged.Clear();
            var thrown = new List<Logged>();
            try { grid.Store(c, false, true, true); }
            catch (Exception e) { thrown.Add(new Logged { message = e.GetType().Name + ": " + e.Message, stack = e.StackTrace ?? "", type = LogType.Exception }); }
            yield return null;
            n = StackSize(grid, a, out entries);
            ex = logged.Concat(thrown).ToList();
            Info(tag + ": player-input store", $"onPlayerStoreOrRemove {(grid.onPlayerStoreOrRemove == null ? "null (only InVentO subscribes)" : "set")}");
            Check(tag + ": isPlayerInput true: stack grows to 3; an exception, if any, is only the Quest build's NRE in AddToStack (0x4CB7AC8)",
                  n == 3 && ex.All(l => l.message.StartsWith("NullReferenceException") && l.stack.Contains("GridStorage.AddToStack")),
                  $"stack {n}; " + (ex.Count == 0 ? "no exception" : string.Join(" || ", ex.Select(Short))));
        }
    }
}
