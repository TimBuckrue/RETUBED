using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;
using Footlong;
using Footlong.Content;
using UnityEngine;
using UnityEngine.Rendering.Universal;

namespace PortTest
{
    // -porttest-strings: the game's localized texts (wp-strings, port/REPAIRS.md #420 / #421). Desktop run, no headset.
    // The game looks texts up through I2 Localization (Footlong.StringExtension .T() / .Title() / .Desc(), LocalizedString,
    // ActivityTracker toasts); a lookup that finds no translation returns the term itself ("UIStrings/sandboxes").
    // Sequence (start with --scene-ref extref://footlong.base/SceneDef_Hub): the Hub, then the indoor range
    // (extref://footlong.base/Scene/Sandbox_IndoorRange, else SceneDef_Sandbox_IndoorRange), then StartScreen last, each
    // by FLSceneManager.SceneTransitionAsync as FadeProbe; "reached" compares SceneSettings.Current.SceneDef with the
    // resolved SceneDef object (asset names are "Hub", not the reference id). A first scene off the route is scanned too.
    //  L1 I2 has a source: LocalizationManager.Sources holds the table "I2Languages" with as many terms as the shipped
    //     table, and CurrentLanguage is one of its languages with a language code (not a notes column such as
    //     "Description", which I2 falls back to on a system language the table lacks: port/REPAIRS.md #575).
    //  L2 20 sample terms (10 "UIStrings/..." + 10 spread over the table) through the game's StringExtension.T() and
    //     .Title() give the table's English / Title_English text.
    //  L3 every term of the table through T() / Title() / Desc() gives the table's English / Title_English / Desc_English
    //     text (the first 20 differences are logged).
    //  S  in every scene visited, and in the Hub after each step below: no ACTIVE text component (TMP_Text, UI.Text,
    //     TextMesh; rich-text tags stripped) shows an unresolved term: a text equal to a term whose English / Title /
    //     Desc text is something else, or a "<table category>/<key>" text (e.g. "UIStrings/...") that is no translation.
    //  V  the Hub's main VendOS (inactive ancestors switched on, as RecompProbe): every app in VendOS.AllApps (UpgradR
    //     first) opened with NavigateAppState, then one level down - UpgradR.GoToFirstCategory(), two WienRpedia pages and
    //     a tag (WikiAppState), every ConfiguR tab (SettingsAppState), the first safe entry button of the others - S after
    //     each, PNG porttest_strings_vendos_<app>[_n].png.
    //  H  Hub level selectors: every HubPanel of the Hub (the shipped "old" folder excluded), shown the game's way - the
    //     player stood (Player.Teleport) inside the panel's UIVolume, which switches its Canvas on and fades its
    //     CanvasGroup in; checks it shows (active, alpha > 0.9) and that its PNGs (from the head and from the front) are
    //     not blank (luminance std > 0.03) (SingleDestinationPanel, SandboxPanel, FacilityPanel) as it is,
    //     then FacilityPanel.GoToFreePlayScreen() and GoToCampaignScreen() (the game's own button handlers), then back
    //     with GoToModeSelectionScreen(); a PNG of each panel.
    //  W  a work-order notification through the game's own code, as WorkOrderManager.StartWorkOrder raises it: the title
    //     of a shipped WorkOrderDefinition (showToastOnStart; locID.Title(), else workOrderName), payload WorkOrderTitle /
    //     WorkOrderRefID, new SavedActivity(NewWorkOrder, payload), ActivityTracker.AddTemporaryActivity (not saved).
    //     W1 the toast (left hand) comes up within 10 s; W2 its title and description are the table's text for the
    //     NewWorkOrder localization in the current language with {NAME} = the work order's Title_English text; then S.
    //     PNG from the head toward the toast.
    // Language mode (-porttest-strings-language <English|French|...>, port/REPAIRS.md #575; with RecompI2StartLanguage's
    // -porttest-device-language / -porttest-culture standing in for a system set to another language): the Hub only
    // (L1-L3, H, V, W, S), the drawn-text check S and the toast W2 judged against that language's texts instead of the
    // current one, and:
    //  G1 CurrentLanguage is the expected language. G2 the VendO's own texts through the game's LocalizedString path
    //     (VendOS/SpawnR/FillableSpawnPrefix: the SpawnR fill button "Spawn ×<N>", FillableUnknownName,
    //     Vendos/SpawnR/EmptyablePrefix, VendOS/ChipR/UploadingItem, UploadComplete) read as the table's text in that
    //     language. G3 a term the game has in French (ItemSpawner/Blade/ItemSpawner) reads in the expected language
    //     through LocalizedString and in English through the game's StringExtension.T(), which pins English.
    //  G4 after the VendO pass: every LocalizedString field of every component in the Hub (VendO included) whose term is
    //     in the table reads as the table's text in that language. A census line counts those fields and the I2 Localize
    //     components (in the VendO and elsewhere): the texts that go through I2's current language.
    //  G5 numbers: the thread culture is the system's (-porttest-culture when given) and a mass formatted as the VendO
    //     does (float.ToString("F", CultureInfo.CurrentCulture)) reads in that culture's format, as on a Quest set to it.
    //  G6 the start did not save a language choice (I2's "I2 Language" setting unchanged).
    //  At the end: "keys drawn: N distinct texts" (the drawn texts that showed a key in any S scan, VendO counted apart).
    // Oracle: <content dir>/i2languages.json (tools/build_i2_languages.py's field-for-field copy of the APK's I2Languages
    // object), read here into the probe's own classes; the expected text follows I2's rule for a lookup (exact column, an
    // empty cell falls back to the other columns whose code shares the language prefix, then to any other column; a
    // column without a code has no fallback and the term is returned) - written from the I2 2.8.22 algorithm, not by
    // calling the code under test. The game's pause on focus loss is blocked while the probe runs (Pause.BlockPauseUnpause).
    // Images: <-porttest-content dir>/porttest_strings_<scene>_<what>.png. Logs "[PortTest] strings: PASS|FAIL|SKIP
    // <check> | <detail>" and "[PortTest] strings: N passed, M failed, K skipped"; with -porttest-auto quits 3 s later.
    // Run: python port/unity_test_kit/tools/run_boot.py --exe unity/PortRun/Builds/PortTest/PortTest.exe
    //        --content port/unity_test_kit_out_full --scene-ref extref://footlong.base/SceneDef_Hub --seconds 600
    //        --timeout 900 --tag strings --extra "-porttest-strings"
    [DefaultExecutionOrder(32005)]
    public sealed class StringsProbe : MonoBehaviour
    {
        const BindingFlags Any = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            var args = Environment.GetCommandLineArgs();
            if (Array.IndexOf(args, "-porttest-strings") < 0) return;
            var go = new GameObject("PortTest.StringsProbe");
            DontDestroyOnLoad(go);
            var p = go.AddComponent<StringsProbe>();
            p.outDir = Arg("-porttest-content") ?? RecompPaths.PersistentDataPath;
            p.contentDir = Arg("-footlong-content") ?? p.outDir;
            p.expectLang = Arg("-porttest-strings-language");
        }

        static string Arg(string name)
        {
            var a = Environment.GetCommandLineArgs();
            for (int i = 0; i < a.Length - 1; i++) if (a[i] == name) return a[i + 1];
            return null;
        }

        static bool Has(string name) => Array.IndexOf(Environment.GetCommandLineArgs(), name) >= 0;

        static void Log(string s) => Debug.Log("[PortTest] strings: " + s);

        int passed, failed, skipped;
        string outDir, contentDir;
        string expectLang;   // language mode: the language the texts must read in (null: the usual run)
        bool running, pauseBefore;

        void Check(string what, bool ok, object detail = null)
        {
            if (ok) passed++; else failed++;
            Debug.Log($"[PortTest] strings: {(ok ? "PASS" : "FAIL")} {what}" + (detail != null ? " | " + detail : ""));
        }

        void Skip(string what, object detail)
        {
            skipped++;
            Debug.Log($"[PortTest] strings: SKIP {what} | {detail}");
        }

        void LateUpdate()
        {
            if (!running) return;
            try
            {
                if (Pause.IsPaused) { Pause.BlockPauseUnpause = false; Pause.ForceUnpauseGame(); Log("game was paused - unpaused"); }
                Pause.BlockPauseUnpause = true;   // the game unblocks 2 s after a load; keep it held
            }
            catch (Exception) { }
        }

        // ---------------------------------------------------------------- the oracle: the shipped table

        [Serializable] class TTerm { public string Term; public string[] Languages; }
        [Serializable] class TLang { public string Name; public string Code; }
        [Serializable] class TSource { public List<TTerm> mTerms; public List<TLang> mLanguages; }
        [Serializable] class TDoc { public TSource mSource; }

        TSource table;
        Dictionary<string, TTerm> byTerm;
        HashSet<string> categories, allValues;

        bool LoadTable()
        {
            string file = Path.Combine(contentDir, "i2languages.json");
            if (!File.Exists(file)) { Check("L0 the shipped table is in the content folder", false, file + " missing (tools/build_i2_languages.py)"); return false; }
            var doc = JsonUtility.FromJson<TDoc>(File.ReadAllText(file, Encoding.UTF8));
            table = doc?.mSource;
            if (table?.mTerms == null || table.mLanguages == null || table.mTerms.Count == 0) { Check("L0 the shipped table reads", false, file); return false; }
            byTerm = new Dictionary<string, TTerm>(StringComparer.Ordinal);
            categories = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            allValues = new HashSet<string>(StringComparer.Ordinal);
            foreach (var t in table.mTerms)
            {
                byTerm[t.Term] = t;
                int slash = t.Term.IndexOf('/');
                if (slash > 0) categories.Add(t.Term.Substring(0, slash));
                foreach (var v in t.Languages) if (!string.IsNullOrEmpty(v)) allValues.Add(Norm(v));
            }
            Log($"table {file}: {table.mTerms.Count} terms, {table.mLanguages.Count} columns, categories [{string.Join(", ", categories)}]");
            return true;
        }

        int LangIndex(string name)
        {
            for (int i = 0; i < table.mLanguages.Count; i++)
                if (string.Equals(table.mLanguages[i].Name, name, StringComparison.OrdinalIgnoreCase)) return i;
            return -1;
        }

        // I2 2.8.22 LanguageSourceData.TryGetTranslation + TryGetFallbackTranslation (OnMissingTranslation = Fallback,
        // skipDisabled false), then LocalizationManager.GetTranslation's "the term when nothing is found"
        string Expected(string term, string language)
        {
            if (!byTerm.TryGetValue(term, out var t)) return term;
            int idx = LangIndex(language);
            if (idx < 0) return term;
            string v = t.Languages[idx];
            if (v == "---") return "";
            if (!string.IsNullOrEmpty(v)) return v;
            string code = table.mLanguages[idx].Code ?? "";
            if (code.Length == 0) return term;
            string prefix = code.Contains("-") ? code.Substring(0, code.IndexOf('-')) : code;
            for (int i = 0; i < table.mLanguages.Count; i++)
                if (i != idx && (table.mLanguages[i].Code ?? "").StartsWith(prefix, StringComparison.Ordinal) && !string.IsNullOrEmpty(t.Languages[i])) return t.Languages[i];
            for (int i = 0; i < table.mLanguages.Count; i++)
                if (i != idx && !(table.mLanguages[i].Code ?? "").StartsWith(prefix, StringComparison.Ordinal) && !string.IsNullOrEmpty(t.Languages[i])) return t.Languages[i];
            return term;
        }

        // ---------------------------------------------------------------- the game's lookups (reflection: the kit's asmdef has no I2 / TMP reference)

        static readonly Type LocMgr = Type.GetType("I2.Loc.LocalizationManager, I2.Runtime");

        static MethodInfo Ext(string name, string paramType)
        {
            foreach (var m in typeof(StringExtension).GetMethods(BindingFlags.Public | BindingFlags.Static))
            {
                var ps = m.GetParameters();
                if (m.Name == name && ps.Length == 1 && ps[0].ParameterType.Name == paramType) return m;
            }
            return null;
        }

        static readonly MethodInfo ExtT = Ext("T", "String"), ExtTitle = Ext("Title", "String"), ExtDesc = Ext("Desc", "String"),
                                   ExtTitleLoc = Ext("Title", "LocalizedString");

        static string Call(MethodInfo m, object arg)
        {
            try { return m.Invoke(null, new[] { arg }) as string; }
            catch (TargetInvocationException ex) { return "<threw " + ex.InnerException?.GetType().Name + ": " + ex.InnerException?.Message + ">"; }
        }

        static string CurrentLanguage()
        {
            try { return LocMgr?.GetProperty("CurrentLanguage", Any)?.GetValue(null) as string; }
            catch (Exception ex) { return "<threw " + ex.GetType().Name + ">"; }
        }

        void SourceChecks()
        {
            if (LocMgr == null) { Check("L1 I2 LocalizationManager present", false); return; }
            var portType = typeof(StringExtension).Assembly.GetType("Footlong.PortCompat.PortI2Languages");
            Log("PortI2Languages loaded from: " + (portType?.GetProperty("LoadedFrom", Any)?.GetValue(null) ?? "(not loaded / no such type)"));
            string lang = CurrentLanguage();   // also runs InitializeIfNeeded
            var sources = LocMgr.GetField("Sources", Any)?.GetValue(null) as IList;
            var parts = new List<string>();
            bool found = false;
            if (sources != null)
                foreach (var s in sources)
                {
                    var owner = s.GetType().GetField("owner", Any)?.GetValue(s) as UnityEngine.Object;
                    var terms = s.GetType().GetField("mTerms", Any)?.GetValue(s) as IList;
                    var langs = s.GetType().GetField("mLanguages", Any)?.GetValue(s) as IList;
                    string name = owner != null ? owner.name : "(no owner)";
                    parts.Add($"{name}: {terms?.Count ?? -1} terms, {langs?.Count ?? -1} languages");
                    if (name == "I2Languages" && terms != null && terms.Count == table.mTerms.Count) found = true;
                }
            Check("L1 I2 source I2Languages registered with the shipped table's terms", found,
                $"{sources?.Count ?? -1} source(s) [{string.Join("; ", parts)}], shipped table {table.mTerms.Count} terms");
            int li = string.IsNullOrEmpty(lang) ? -1 : LangIndex(lang);
            string code = li >= 0 ? table.mLanguages[li].Code ?? "" : "";
            Check("L1 CurrentLanguage is a language of the table with a language code", li >= 0 && code.Length > 0, $"'{lang}' (code '{code}')");
        }

        // ---------------------------------------------------------------- language mode (G1-G6, port/REPAIRS.md #575)

        static readonly Type LocString = Type.GetType("I2.Loc.LocalizedString, I2.Runtime");
        static readonly Type LocalizeComp = Type.GetType("I2.Loc.Localize, I2.Runtime");

        // the game's path for a LocalizedString text (its ToString: GetTranslation in the current language + parameters)
        static string ViaLocalizedString(object ls)
        {
            try { return ls.ToString(); }
            catch (Exception ex) { return "<threw " + ex.GetType().Name + ": " + ex.Message + ">"; }
        }

        static object NewLocalizedString(string term)
        {
            var ls = Activator.CreateInstance(LocString);   // a boxed struct: SetValue changes the box
            LocString.GetField("mTerm").SetValue(ls, term);
            return ls;
        }

        static readonly string[] VendoTerms =
        {
            "VendOS/SpawnR/FillableSpawnPrefix", "VendOS/SpawnR/FillableUnknownName", "Vendos/SpawnR/EmptyablePrefix",
            "VendOS/ChipR/UploadingItem", "VendOS/ChipR/UploadComplete",
        };
        const string FrenchTerm = "ItemSpawner/Blade/ItemSpawner";
        const float SampleMass = 7.62f;

        void LanguageChecks()
        {
            string lang = CurrentLanguage();
            Log($"language mode: expected '{expectLang}', current '{lang}', device language '{RecompI2StartLanguage.DeviceLanguage}', " +
                $"start language '{RecompI2StartLanguage.StartLanguage}', switched {RecompI2StartLanguage.Switched}, " +
                $"culture {System.Globalization.CultureInfo.CurrentCulture.Name} (test switches: language '{RecompI2StartLanguage.TestDeviceLanguage}', culture '{RecompI2StartLanguage.TestCulture}')");
            Check($"G1 CurrentLanguage is {expectLang}", lang == expectLang, $"'{lang}'");
            if (LocString == null) { Check("G2 I2 LocalizedString found", false); return; }
            foreach (var term in VendoTerms)
            {
                if (!byTerm.ContainsKey(term)) { Check($"G2 '{term}' is in the table", false); continue; }
                string got = ViaLocalizedString(NewLocalizedString(term)), exp = Expected(term, expectLang);
                Check($"G2 VendO '{term}' through LocalizedString", got == exp && got != term, $"'{Short(got)}' (table, {expectLang}: '{Short(exp)}')");
            }
            if (byTerm.TryGetValue(FrenchTerm, out var ft))
            {
                string got = ViaLocalizedString(NewLocalizedString(FrenchTerm)), exp = Expected(FrenchTerm, expectLang);
                Check($"G3 '{FrenchTerm}' through LocalizedString reads in {expectLang}", got == exp && got != FrenchTerm, $"'{Short(got)}' (table: '{Short(exp)}')");
                string gotT = ExtT != null ? Call(ExtT, FrenchTerm) : null, expT = Expected(FrenchTerm, "English");
                Check($"G3 '{FrenchTerm}' through StringExtension.T() stays English (the game pins it)", gotT == expT, $"'{Short(gotT)}' (table, English: '{Short(expT)}')");
            }
            else Check($"G3 '{FrenchTerm}' is in the table", false);
            var cur = System.Globalization.CultureInfo.CurrentCulture;
            string want = RecompI2StartLanguage.TestCulture ?? cur.Name;
            string shown = SampleMass.ToString("F", cur);
            string expNum = SampleMass.ToString("F", System.Globalization.CultureInfo.GetCultureInfo(want));
            Check("G5 the culture is the system's and a VendO number reads in its format", cur.Name == want && shown == expNum,
                $"culture {cur.Name} (system {want}), {SampleMass} as the VendO formats it: '{shown}' (expected '{expNum}')");
            string saved = null;
            try { saved = RecompI2StartLanguage.SavedLanguage() ?? ""; } catch (Exception ex) { saved = "<threw " + ex.GetType().Name + ">"; }
            Check("G6 the start saved no language choice", saved == (RecompI2StartLanguage.SavedLanguageAtStart ?? ""),
                $"'I2 Language' at start '{RecompI2StartLanguage.SavedLanguageAtStart}', now '{saved}'");
        }

        static bool InVendo(Transform t)
        {
            for (; t != null; t = t.parent)
                if (t.GetComponent<Footlong.VendOS.VendOS>() != null) return true;
            return false;
        }

        // G4 and the census: the LocalizedString fields of every component in the loaded scenes, the I2 Localize components
        void LocalizedStringCensus()
        {
            if (LocString == null) return;
            int fields = 0, vendoFields = 0, notInTable = 0, bad = 0;
            var diffs = new List<string>();
            var fieldCache = new Dictionary<Type, FieldInfo[]>();
            foreach (var mb in FindObjectsByType<MonoBehaviour>(FindObjectsInactive.Include, FindObjectsSortMode.None))
            {
                if (mb == null || !mb.gameObject.scene.IsValid()) continue;
                var type = mb.GetType();
                if (!fieldCache.TryGetValue(type, out var fs))
                {
                    var list = new List<FieldInfo>();
                    for (var t = type; t != null && t != typeof(MonoBehaviour); t = t.BaseType)
                        foreach (var f in t.GetFields(BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.DeclaredOnly))
                            if (f.FieldType == LocString || (f.FieldType.IsArray && f.FieldType.GetElementType() == LocString)) list.Add(f);
                    fieldCache[type] = fs = list.ToArray();
                }
                if (fs.Length == 0) continue;
                bool vendo = InVendo(mb.transform);
                foreach (var f in fs)
                {
                    object v;
                    try { v = f.GetValue(mb); } catch (Exception) { continue; }
                    var items = v is Array arr ? arr.Cast<object>() : new[] { v };
                    foreach (var ls in items)
                    {
                        string term = ls == null ? null : LocString.GetField("mTerm").GetValue(ls) as string;
                        if (string.IsNullOrEmpty(term)) continue;
                        fields++; if (vendo) vendoFields++;
                        if (!byTerm.ContainsKey(term)) { notInTable++; continue; }
                        string got = ViaLocalizedString(ls), exp = Expected(term, expectLang);
                        if (got == exp || exp.Contains("{[")) continue;   // {[...]} parameters are filled in by the game
                        bad++;
                        if (diffs.Count < 15) diffs.Add($"{type.Name}.{f.Name} '{term}' -> '{Short(got)}' (table '{Short(exp)}')" + (vendo ? " [VendO]" : ""));
                    }
                }
            }
            // the I2 Localize components: their term through I2's current language, as Localize.OnLocalize looks it up
            int loc = 0, vendoLoc = 0, locTerms = 0, locBad = 0;
            var locDiffs = new List<string>();
            var getTr = LocMgr?.GetMethod("GetTranslation", BindingFlags.Public | BindingFlags.Static);
            if (LocalizeComp != null)
                foreach (var o in FindObjectsByType(LocalizeComp, FindObjectsInactive.Include, FindObjectsSortMode.None))
                {
                    if (!(o is Component c) || !c.gameObject.scene.IsValid()) continue;
                    bool vendo = InVendo(c.transform);
                    loc++; if (vendo) vendoLoc++;
                    string term = LocalizeComp.GetField("FinalTerm")?.GetValue(c) as string;
                    if (string.IsNullOrEmpty(term)) term = LocalizeComp.GetField("mTerm")?.GetValue(c) as string;
                    if (string.IsNullOrEmpty(term) || !byTerm.ContainsKey(term) || getTr == null) continue;
                    locTerms++;
                    string got;
                    try { got = getTr.Invoke(null, new object[] { term, false, 0, true, false, null, null, true }) as string; }
                    catch (Exception ex) { got = "<threw " + (ex.InnerException ?? ex).GetType().Name + ">"; }
                    string exp = Expected(term, expectLang);
                    if (got == exp || exp.Contains("{[")) continue;
                    locBad++;
                    if (locDiffs.Count < 15) locDiffs.Add($"{PathOf(c.transform)} '{term}' -> '{Short(got)}' (table '{Short(exp)}')" + (vendo ? " [VendO]" : ""));
                }
            Log($"census: {fields} LocalizedString fields with a term in the loaded scenes ({vendoFields} in the VendO, {notInTable} with a term not in the table), " +
                $"{loc} I2 Localize components ({vendoLoc} in the VendO, {locTerms} with a table term)");
            Check($"G4 every LocalizedString field in the Hub reads as the table's {expectLang} text", bad == 0,
                $"{fields - notInTable} fields with a table term, {bad} different" + (diffs.Count > 0 ? ": " + string.Join(" || ", diffs) : ""));
            Check($"G4 every I2 Localize component in the Hub reads as the table's {expectLang} text", locBad == 0,
                $"{locTerms} components with a table term, {locBad} different" + (locDiffs.Count > 0 ? ": " + string.Join(" || ", locDiffs) : ""));
        }

        readonly HashSet<string> keysDrawn = new HashSet<string>(StringComparer.Ordinal);
        int keysDrawnVendo;

        void LookupChecks()
        {
            if (ExtT == null || ExtTitle == null || ExtDesc == null) { Check("L2 StringExtension.T / Title / Desc found", false); return; }
            // L2: 10 UIStrings terms + 10 spread over the rest, each with a non-empty English text
            var withEnglish = table.mTerms.Where(t => !string.IsNullOrEmpty(t.Languages[LangIndex("English")])).ToList();
            var ui = withEnglish.Where(t => t.Term.StartsWith("UIStrings/", StringComparison.Ordinal)).ToList();
            var rest = withEnglish.Where(t => !t.Term.StartsWith("UIStrings/", StringComparison.Ordinal)).ToList();
            var sample = new List<TTerm>();
            for (int i = 0; i < 10 && ui.Count > 0; i++) sample.Add(ui[i * ui.Count / 10]);
            for (int i = 0; i < 10 && rest.Count > 0; i++) sample.Add(rest[i * rest.Count / 10]);
            foreach (var t in sample.Distinct())
            {
                string got = Call(ExtT, t.Term), exp = Expected(t.Term, "English");
                string gotT = Call(ExtTitle, t.Term), expT = Expected(t.Term, "Title_English");
                Check($"L2 '{t.Term}'", got == exp && gotT == expT, $"T() '{Short(got)}' (table '{Short(exp)}'), Title() '{Short(gotT)}' (table '{Short(expT)}')");
            }
            // L3: every term, three columns
            int n = 0, bad = 0;
            var diffs = new List<string>();
            foreach (var t in table.mTerms)
            {
                foreach (var (m, col) in new[] { (ExtT, "English"), (ExtTitle, "Title_English"), (ExtDesc, "Desc_English") })
                {
                    n++;
                    string got = Call(m, t.Term), exp = Expected(t.Term, col);
                    if (got == exp) continue;
                    bad++;
                    if (diffs.Count < 20) diffs.Add($"{t.Term} [{col}] got '{Short(got)}' expected '{Short(exp)}'");
                }
            }
            Check("L3 every term x T() / Title() / Desc() gives the table's text", bad == 0, $"{n} lookups, {bad} different" + (diffs.Count > 0 ? ": " + string.Join(" || ", diffs) : ""));
        }

        static string Short(string s) => s == null ? "null" : (s.Length > 60 ? s.Substring(0, 60) + "..." : s).Replace("\n", "\\n");

        // ---------------------------------------------------------------- scanning the texts on screen

        static readonly Type TmpText = Type.GetType("TMPro.TMP_Text, Unity.TextMeshPro");
        static readonly Regex Tags = new Regex("<[^>]*>");

        static string Norm(string s) => Tags.Replace(s ?? "", "").Trim();

        static string PathOf(Transform t)
        {
            var parts = new List<string>();
            for (; t != null; t = t.parent) parts.Add(t.name);
            parts.Reverse();
            return string.Join("/", parts);
        }

        static IEnumerable<(Component c, string text)> ActiveTexts()
        {
            var found = new List<(Component, string)>();
            if (TmpText != null)
            {
                var textProp = TmpText.GetProperty("text");
                foreach (var o in FindObjectsByType(TmpText, FindObjectsInactive.Exclude, FindObjectsSortMode.None))
                    if (o is Behaviour b && b.isActiveAndEnabled) found.Add((b, textProp.GetValue(b) as string));
            }
            foreach (var t in FindObjectsByType<UnityEngine.UI.Text>(FindObjectsInactive.Exclude, FindObjectsSortMode.None))
                if (t.isActiveAndEnabled) found.Add((t, t.text));
            foreach (var t in FindObjectsByType<TextMesh>(FindObjectsInactive.Exclude, FindObjectsSortMode.None))
                if (t.gameObject.activeInHierarchy) found.Add((t, t.text));
            return found;
        }

        // why a text looks like an unresolved term, or null
        string Unresolved(string raw)
        {
            string s = Norm(raw);
            if (s.Length == 0 || allValues.Contains(s)) return null;
            if (byTerm.ContainsKey(s))
            {
                foreach (var col in new[] { "English", "Title_English", "Desc_English" })
                    if (Expected(s, col) != s) return "a term";   // the game would have shown its text instead
                return null;   // a term whose every text is the term itself: the Quest shows it too
            }
            int slash = s.IndexOf('/');
            if (slash > 0 && categories.Contains(s.Substring(0, slash)) && !s.Substring(slash).Any(char.IsWhiteSpace)) return "a <category>/<key> text";
            if (s.StartsWith("UIStrings/", StringComparison.OrdinalIgnoreCase)) return "a UIStrings/ text";
            return null;
        }

        // actually drawn: active and enabled (ActiveTexts), every Canvas above it enabled, CanvasGroup alpha above 0
        // (UI texts); a TextMesh / 3D TMP text needs its renderer enabled
        static bool Rendered(Component c)
        {
            if (c.GetComponentInParent<RectTransform>() != null && c.GetComponentInParent<Canvas>() != null)
            {
                foreach (var cv in c.GetComponentsInParent<Canvas>()) if (!cv.enabled) return false;
                return Alpha(c.transform) > 0f;
            }
            var r = c.GetComponent<Renderer>();
            return r == null || r.enabled;
        }

        void Scan(string where)
        {
            var active = ActiveTexts().ToList();
            var texts = active.Where(t => Rendered(t.c)).ToList();
            var bad = new List<string>();
            int hiddenBad = 0;
            foreach (var (c, text) in active)
            {
                string why = Unresolved(text);
                // language mode, the tally only (not the check): a drawn term the expected language has a text for, also
                // one whose FullKey column (the term itself) puts it among the table's values
                if (expectLang != null && Rendered(c))
                {
                    string s = Norm(text);
                    if ((why != null || (byTerm.ContainsKey(s) && Expected(s, expectLang) != s)) &&
                        keysDrawn.Add(PathOf(c.transform) + "=" + s) && InVendo(c.transform)) keysDrawnVendo++;
                }
                if (why == null) continue;
                if (Rendered(c)) bad.Add($"{PathOf(c.transform)} = '{Short(Norm(text))}' ({why})");
                else hiddenBad++;
            }
            Check($"S {where}: no drawn text shows an unresolved term", bad.Count == 0,
                $"{texts.Count} drawn texts of {active.Count} active ({texts.Count(t => t.c.GetType().FullName.StartsWith("TMPro."))} TMP), {bad.Count} unresolved" +
                (hiddenBad > 0 ? $", {hiddenBad} unresolved in active-but-hidden texts" : "") +
                (bad.Count > 0 ? ": " + string.Join(" || ", bad.Take(15)) : ""));
        }

        // ---------------------------------------------------------------- pictures

        static Camera HeadCamera()
        {
            try
            {
                var p = Singleton<Player>.I;
                if (p != null && p.Head != null && p.Head.TryGetComponent(out Camera c)) return c;
            }
            catch (Exception) { }
            return Camera.main;
        }

        static bool WorldRect(Component target, out Vector3 center, out float width, out float height)
        {
            center = default; width = height = 0f;
            var rects = target.GetComponentsInChildren<RectTransform>(false);
            if (rects.Length == 0) return false;
            var root = target.transform;
            var b = new Bounds(root.InverseTransformPoint(rects[0].position), Vector3.zero);
            var corners = new Vector3[4];
            foreach (var r in rects)
            {
                r.GetWorldCorners(corners);
                foreach (var c in corners) b.Encapsulate(root.InverseTransformPoint(c));
            }
            center = root.TransformPoint(b.center);
            width = Vector3.Scale(b.size, root.lossyScale).x;
            height = Vector3.Scale(b.size, root.lossyScale).y;
            return width > 0f && height > 0f;
        }

        // one frame of a temporary camera into a PNG: `face` = in front of the target (UI is read looking along its
        // +Z), `fromHead` = from the headset camera's position toward the target (what the player sees)
        float lastStd;

        IEnumerator Picture(Component target, string tag, bool fromHead)
        {
            lastStd = 0f;
            if (target == null) yield break;
            if (!WorldRect(target, out var center, out float w, out float h)) { Log($"image {tag}: no rect"); yield break; }
            var head = HeadCamera();
            int W = 1024;   // -porttest-strings-width N: larger pictures (for documentation screenshots)
            var cl = Environment.GetCommandLineArgs();
            int wi = Array.IndexOf(cl, "-porttest-strings-width");
            if (wi >= 0 && wi + 1 < cl.Length && int.TryParse(cl[wi + 1], out int wArg)) W = Mathf.Clamp(wArg, 256, 4096);
            int H = Mathf.Clamp(Mathf.RoundToInt(W * h / w), 128, 2 * W);
            var rt = new RenderTexture(W, H, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB) { name = "PortTest strings " + tag };
            rt.Create();
            var go = new GameObject("PortTest strings camera");
            var cam = go.AddComponent<Camera>();
            cam.stereoTargetEye = StereoTargetEyeMask.None;
            cam.targetTexture = rt;
            cam.clearFlags = CameraClearFlags.SolidColor;
            cam.backgroundColor = new Color(0.2f, 0.2f, 0.2f, 1f);
            cam.cullingMask = (head != null ? head.cullingMask : ~0) | (1 << target.gameObject.layer);
            cam.nearClipPlane = 0.01f; cam.farClipPlane = 50f;
            var data = go.AddComponent<UniversalAdditionalCameraData>();
            data.renderPostProcessing = false;
            float span = Mathf.Max(w, h);
            if (fromHead && head != null)
            {
                go.transform.position = head.transform.position;
                go.transform.LookAt(center, head.transform.up);
                float d = Vector3.Distance(head.transform.position, center);
                cam.fieldOfView = Mathf.Clamp(2f * Mathf.Rad2Deg * Mathf.Atan(0.6f * span / Mathf.Max(d, 0.01f)), 5f, 120f);
            }
            else
            {
                var fwd = target.transform.forward;
                go.transform.SetPositionAndRotation(center - fwd * (span + 0.5f), Quaternion.LookRotation(fwd, target.transform.up));
                cam.orthographic = true;
                cam.orthographicSize = 0.55f * Mathf.Max(h, w * H / (float)W);
            }
            yield return new WaitForEndOfFrame();
            yield return new WaitForEndOfFrame();
            var prev = RenderTexture.active;
            var tex = new Texture2D(W, H, TextureFormat.RGBA32, false);
            try
            {
                RenderTexture.active = rt;
                tex.ReadPixels(new Rect(0, 0, W, H), 0, 0, false);
                tex.Apply(false);
                double sum = 0, sum2 = 0;
                var px = tex.GetPixels32();
                foreach (var q in px) { double l = (0.2126 * q.r + 0.7152 * q.g + 0.0722 * q.b) / 255.0; sum += l; sum2 += l * l; }
                double mean = sum / px.Length;
                lastStd = (float)System.Math.Sqrt(System.Math.Max(0, sum2 / px.Length - mean * mean));
                string path = Path.Combine(outDir, $"porttest_strings_{tag}.png");
                File.WriteAllBytes(path, tex.EncodeToPNG());
                Log($"image {tag} -> {path} ({PathOf(target.transform)}, {w:0.00} x {h:0.00} m)");
            }
            catch (Exception ex) { Log($"image {tag} failed: {ex.Message}"); }
            finally
            {
                RenderTexture.active = prev;
                cam.targetTexture = null;
                Destroy(go); rt.Release(); Destroy(rt); Destroy(tex);
            }
        }

        // ---------------------------------------------------------------- scenes

        static bool Settled() => Singleton<Player>.I != null && !FLSceneManager.IsLoadingNewScene && FLSceneManager._loadingScreen == null && SceneSettings.Current != null;

        IEnumerator WaitSettled(float timeout)
        {
            float t0 = Time.realtimeSinceStartup;
            while (!Settled() && Time.realtimeSinceStartup - t0 < timeout) yield return null;
            yield return new WaitForSecondsRealtime(3f);
        }

        static SceneDef CurrentDef()
        {
            try { return SceneSettings.Current != null ? SceneSettings.Current.SceneDef : null; }
            catch (Exception) { return null; }
        }

        // the first reference that resolves to a SceneDef asset (the ids differ from the asset names: SceneDef_Hub -> "Hub")
        static SceneDef Resolve(string[] refs, out string used)
        {
            used = null;
            foreach (var r in refs)
            {
                SceneDef d = null;
                try { if (ExternalReference<SceneDef>.Create(r).TryGetAsset(out d) && d != null) { used = r; return d; } } catch (Exception) { }
            }
            return null;
        }

        int activations;
        bool reached;

        // to the scene unless already there. Reached = the loaded scene's SceneSettings names the target SceneDef, or a
        // new scene was activated after the transition started and the settled scene's SceneDef differs from the one
        // before (the range: loaded through its SceneDef, its SceneSettings names "ProvingGrounds")
        IEnumerator GoTo(SceneDef target, string label)
        {
            reached = false;
            var before = CurrentDef();
            if (before == target) { Log($"already in {label} ({target.name})"); reached = true; yield break; }
            Log($"transition to {label} ({target.name})");
            int startActivations = activations;
            _ = FLSceneManager.SceneTransitionAsync(target, keepPlayerState: false, keepPlayerHealth: false);
            float t0 = Time.realtimeSinceStartup;
            yield return new WaitForSecondsRealtime(1f);   // let the transition start before testing for the settled state
            while (Time.realtimeSinceStartup - t0 < 180f)
            {
                var now = CurrentDef();
                if (Settled() && (now == target || (activations > startActivations && now != null && now != before))) { reached = true; break; }
                yield return null;
            }
            if (reached) Log($"{label} reached: scene SceneDef '{CurrentDef()?.name}' (loaded through '{target.name}')");
            yield return new WaitForSecondsRealtime(3f);
        }

        static string Tag(string sceneDef) => (sceneDef ?? "scene").Replace("SceneDef_", "");

        // Hub first (the usual start: --scene-ref extref://footlong.base/SceneDef_Hub), then the range, StartScreen last
        static readonly (string label, string[] refs)[] Route =
        {
            ("Hub", new[] { "extref://footlong.base/SceneDef_Hub" }),
            ("IndoorRange", new[] { "extref://footlong.base/Scene/Sandbox_IndoorRange", "extref://footlong.base/SceneDef_Sandbox_IndoorRange" }),
            ("StartScreen", new[] { "extref://footlong.base/SceneDef_StartScreen", "extref://footlong.base/Scene/StartScreen" }),
        };

        IEnumerator Start()
        {
            UnityEngine.SceneManagement.SceneManager.activeSceneChanged += (a, b) => activations++;
            float w0 = Time.realtimeSinceStartup;
            while (!Settled())
            {
                if (Time.realtimeSinceStartup - w0 > 300f) { Log("no content scene with a player after 300 s - giving up"); yield break; }
                yield return null;
            }
            yield return new WaitForSecondsRealtime(3f);
            pauseBefore = Pause.BlockPauseUnpause;
            running = true;
            if (!LoadTable()) { Finish(); yield break; }
            try { SourceChecks(); } catch (Exception ex) { Check("L1 source checks ran", false, ex.ToString()); }
            try { LookupChecks(); } catch (Exception ex) { Check("L2/L3 lookups ran", false, ex.ToString()); }
            if (expectLang != null)
                try { LanguageChecks(); } catch (Exception ex) { Check("G language checks ran", false, ex.ToString()); }

            var first = CurrentDef();
            Log($"first scene {(first != null ? first.name : "(none)")}");
            bool firstScanned = false;
            if (!Route.Any(r => Resolve(r.refs, out _) == first)) { Scan((first != null ? first.name : "scene") + " (first scene, not on the route)"); firstScanned = true; }
            foreach (var (label, refs) in expectLang != null ? Route.Take(1) : Route)   // language mode: the Hub only
            {
                var target = Resolve(refs, out string used);
                if (target == null) { Check($"scene {label} found", false, "none of " + string.Join(", ", refs) + " resolves"); continue; }
                Log($"{label} = {used} ({target.name})");
                yield return GoTo(target, label);
                var now = CurrentDef();
                if (!reached) { Check($"reached {label}", false, $"in {(now != null ? now.name : "(none)")} after 180 s"); continue; }
                if (now == first) firstScanned = true;
                Scan(label);
                if (label == "Hub")
                {
                    yield return HubPanels();
                    yield return VendOSPass();
                    if (expectLang != null)
                        try { LocalizedStringCensus(); } catch (Exception ex) { Check("G4 census ran", false, ex.ToString()); }
                    yield return WorkOrderToast();
                }
                if (label == "StartScreen")
                {
                    var menuGo = GameObject.Find("UI/Main Menu/Canvas");   // the StartScreen main menu (content scene)
                    Component menu = menuGo != null ? menuGo.GetComponent<Canvas>() : FindFirstObjectByType<Canvas>();
                    if (menu != null) yield return Picture(menu, "StartScreen_main_menu", false);
                }
            }
            if (!firstScanned) Log("the first scene was never reached again (not scanned)");
            Finish();
        }

        // The Hub's panels are shown by Footlong.UIVolume (on a "ui volume" object next to each panel): Start switches the
        // panel's Canvas GameObject off; every frame, while the player's head is inside its Footlong.Volume (leaving
        // once more than 1 m outside), the Canvas GameObject is on and its CanvasGroup alpha fades 0 -> 1 over 0.3 s.
        // So the panels show only to a player standing in front of them. The probe stands the player there: the
        // Volume's center (box: boxBounds.center, else shapeCenter) as the head position, through Player.Teleport
        // (the game's own teleport), facing the panel. Panels under the shipped Hub's authored-off "old" folder
        // (tools/hub_panels.py) are left out. A panel without a UIVolume is switched on directly (logged).
        static GameObject UIVolumeCanvas(Component uv) => (Member(uv, "canvas") as Component)?.gameObject;

        static bool Related(Transform a, Transform b) => a != null && b != null && (a == b || a.IsChildOf(b) || b.IsChildOf(a));

        IEnumerator StandAt(Component panel)
        {
            var player = Singleton<Player>.I;
            UIVolume uv = null;
            foreach (var u in FindObjectsByType<UIVolume>(FindObjectsInactive.Include, FindObjectsSortMode.None))
                if (u != null && Related(UIVolumeCanvas(u)?.transform, panel.transform)) { uv = u; break; }
            if (uv == null || player == null || player.Head == null)
            {
                var chain = new List<string>();
                for (var t = panel.transform; t != null; t = t.parent)
                    if (!t.gameObject.activeSelf) { chain.Add(t.name); t.gameObject.SetActive(true); }
                Log($"{PathOf(panel.transform)}: no UIVolume{(player == null ? " / no player" : "")} - switched on directly (off: {string.Join(", ", chain)})");
                yield return new WaitForSecondsRealtime(1f);
                yield break;
            }
            var vol = uv.GetComponent<Footlong.Volume>();
            Vector3 headAt = vol.shape == Footlong.Volume.Shape.Box ? vol.transform.TransformPoint(vol.boxBounds.center) : vol.transform.TransformPoint(vol.shapeCenter);
            Vector3 feet = headAt - (player.Head.position - player.transform.position);
            Vector3 face = Vector3.ProjectOnPlane(panel.transform.position - headAt, Vector3.up);
            if (face.sqrMagnitude < 1e-6f) face = panel.transform.forward;
            player.Teleport(feet, face.normalized);
            float t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < 3f && !(uv.canvasActive && UIVolumeCanvas(uv).activeInHierarchy)) yield return null;
            yield return new WaitForSecondsRealtime(0.8f);   // the 0.3 s fade, and the panels' own Start
            Log($"{PathOf(panel.transform)}: player stood in {PathOf(uv.transform)} (head {player.Head.position}, inside {vol.ContainsPoint(player.Head.position)}), " +
                $"UIVolume canvasActive {uv.canvasActive}, panel active {panel.gameObject.activeInHierarchy}, alpha {Alpha(panel.transform):0.00}");
        }

        static float Alpha(Transform t)
        {
            float a = 1f;
            for (; t != null; t = t.parent)
                foreach (var g in t.GetComponents<CanvasGroup>()) { if (g.enabled) a *= g.alpha; if (g.enabled && g.ignoreParentGroups) return a; }
            return a;
        }

        IEnumerator PanelShot(Component panel, string tag)
        {
            yield return Picture(panel, tag + "_head", true);
            float headStd = lastStd;
            yield return Picture(panel, tag, false);
            Check($"H picture {tag} is not blank (luminance spread in the panel area)", Mathf.Max(headStd, lastStd) > 0.03f,
                $"std from the head {headStd:0.000}, front {lastStd:0.000}");
        }

        IEnumerator HubPanels()
        {
            var panels = FindObjectsByType<HubPanel>(FindObjectsInactive.Include, FindObjectsSortMode.None)
                .Where(p => p != null && p.gameObject.scene.IsValid() && !PathOf(p.transform).Split('/').Contains("old")).ToList();
            Log($"Hub panels: {panels.Count} [{string.Join(", ", panels.Select(p => p.GetType().Name + " " + PathOf(p.transform)))}]");
            if (panels.Count == 0) { Skip("H Hub level selectors", "no HubPanel in the Hub scene"); yield break; }
            int k = 0;
            foreach (var p in panels)
            {
                yield return StandAt(p);
                Check($"H {p.GetType().Name} {PathOf(p.transform)} shows to a player standing at it", p.gameObject.activeInHierarchy && Alpha(p.transform) > 0.9f,
                    $"active {p.gameObject.activeInHierarchy}, alpha {Alpha(p.transform):0.00}");
                Scan($"Hub at {p.GetType().Name} {p.name}");
                yield return PanelShot(p, $"Hub_panel{k++}_{p.GetType().Name}");
                if (p is FacilityPanel fp)
                {
                    foreach (var step in new[] { "GoToFreePlayScreen", "GoToCampaignScreen" })
                    {
                        bool ok = true;
                        try { if (step == "GoToFreePlayScreen") fp.GoToFreePlayScreen(); else fp.GoToCampaignScreen(); }
                        catch (Exception ex) { ok = false; Check($"H FacilityPanel.{step}() runs", false, ex.ToString()); }
                        if (!ok) continue;
                        yield return new WaitForSecondsRealtime(1f);
                        Scan($"Hub after FacilityPanel.{step}()");
                        yield return PanelShot(fp, $"Hub_level_selector_{step}");
                    }
                    try { fp.GoToModeSelectionScreen(); } catch (Exception ex) { Log("GoToModeSelectionScreen threw " + ex.GetType().Name); }
                    yield return new WaitForSecondsRealtime(0.5f);
                }
            }
        }

        // ---------------------------------------------------------------- VendOS: every app, its first sub-page

        static readonly Regex Unsafe = new Regex("spawn|buy|purchase|delete|remove|reset|recycl|scrap|sell|confirm|upgrade|cheat|exit|quit|back|home|close|give|pay|withdraw|deposit", RegexOptions.IgnoreCase);

        static object NewNested(Type outer, string nested, params object[] args)
        {
            var t = outer.GetNestedType(nested, BindingFlags.Public | BindingFlags.NonPublic);
            return t == null ? null : Activator.CreateInstance(t, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic, null, args, null);
        }

        static object Member(object o, string name)
        {
            for (var t = o.GetType(); t != null; t = t.BaseType)
            {
                var f = t.GetField(name, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.DeclaredOnly);
                if (f != null) return f.GetValue(o);
                var p = t.GetProperty(name, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.DeclaredOnly);
                if (p != null) return p.GetValue(o);
            }
            return null;
        }

        // the first navigation entry of an app: an active, interactable Button with a label, whose name / label is not an
        // action that spends, spawns or deletes (Unsafe); clicked through its own onClick
        static string ClickFirstEntry(Component app)
        {
            foreach (var b in app.GetComponentsInChildren<UnityEngine.UI.Button>(false))
            {
                if (b == null || !b.IsInteractable() || !b.isActiveAndEnabled) continue;
                string label = null;
                foreach (var c in b.GetComponentsInChildren<Component>(false))
                    if (c != null && c.GetType().FullName.StartsWith("TMPro.") && c.GetType().GetProperty("text") != null) { label = Norm(c.GetType().GetProperty("text").GetValue(c) as string); break; }
                if (string.IsNullOrEmpty(label) || Unsafe.IsMatch(b.name) || Unsafe.IsMatch(label)) continue;
                b.onClick.Invoke();
                return $"{PathOf(b.transform)} '{Short(label)}'";
            }
            return null;
        }

        IEnumerator AfterNav(Footlong.VendOS.VendOS os, Component app, string what, string tag)
        {
            for (int i = 0; i < 5; i++) yield return null;
            yield return new WaitForSecondsRealtime(0.5f);
            Scan($"VendOS {what}");
            yield return Picture(os, "vendos_" + Regex.Replace(tag, "[^A-Za-z0-9_]+", "_"), false);
        }

        IEnumerator VendOSPass()
        {
            Footlong.VendOS.VendOS os = null;
            foreach (var v in FindObjectsByType<Footlong.VendOS.VendOS>(FindObjectsInactive.Include, FindObjectsSortMode.None))
            {
                if (v == null || !v.gameObject.scene.IsValid()) continue;
                bool onboarding = PathOf(v.transform).Contains("Onboarding");
                if (os == null || (!onboarding && PathOf(os.transform).Contains("Onboarding"))) os = v;
            }
            if (os == null) { Check("V a VendOS in the Hub", false); yield break; }
            var switched = new List<GameObject>();
            for (var t = os.transform; t != null; t = t.parent)
                if (!t.gameObject.activeSelf) { switched.Add(t.gameObject); t.gameObject.SetActive(true); }
            Log($"VendOS {PathOf(os.transform)}" + (switched.Count > 0 ? $" (switched on: {string.Join(", ", switched.Select(g => g.name))}, as RecompProbe)" : ""));
            float t0 = Time.realtimeSinceStartup;
            while ((os.AllApps.Count == 0 || os.CurrentApp == null) && Time.realtimeSinceStartup - t0 < 10f) yield return null;
            if (os.AllApps.Count == 0) { Check("V VendOS has its apps", false, "no apps after 10 s"); yield break; }
            var apps = os.AllApps.Where(a => a != null).OrderBy(a => a.GetType().Name == "UpgradR" ? 0 : 1).ToList();
            Log($"VendOS apps: {string.Join(", ", apps.Select(a => $"{a.GetType().Name} '{a.AppName}' unlocked {SafeUnlocked(a)}"))}");
            foreach (var app in apps)
            {
                string name = app.GetType().Name;
                bool ok = true;
                try { os.NavigateAppState(app, null); } catch (Exception ex) { ok = false; Check($"V open {name}", false, ex.ToString()); }
                if (!ok) continue;
                yield return AfterNav(os, app, $"{name} (opened)", name);
                // the app's own first level down
                var steps = new List<(string what, Func<string> go)>();
                if (name == "UpgradR")
                    steps.Add(("first category", () => { app.GetType().GetMethod("GoToFirstCategory")?.Invoke(app, null); return "GoToFirstCategory()"; }));
                else if (name == "WienRpedia")
                {
                    var pages = (Member(app, "_pageLookup") as IDictionary)?.Keys.Cast<string>().OrderBy(k => k, StringComparer.Ordinal).Take(2).ToList() ?? new List<string>();
                    var tags = (Member(app, "_tagLookup") as IDictionary)?.Keys.Cast<string>().OrderBy(k => k, StringComparer.Ordinal).Take(1).ToList() ?? new List<string>();
                    foreach (var key in pages.Concat(tags))
                        steps.Add(($"page '{key}'", () => { os.NavigateAppState(app, (Footlong.VendOS.App.IAppState)NewNested(app.GetType(), "WikiAppState", key)); return "WikiAppState(" + key + ")"; }));
                    if (pages.Count == 0) Log("WienRpedia: no page lookup yet");
                }
                else if (name == "ConfiguR")
                {
                    var tabs = Member(app, "PortTabs") as IEnumerable;
                    var keys = new List<string>();
                    if (tabs != null) foreach (var kv in tabs) keys.Add(Member(kv, "Key") as string);
                    foreach (var key in keys.Where(k => k != null))
                        steps.Add(($"tab '{key}'", () => { os.NavigateAppState(app, (Footlong.VendOS.App.IAppState)NewNested(app.GetType(), "SettingsAppState", key)); return "SettingsAppState(" + key + ")"; }));
                }
                else
                    steps.Add(("first entry", () => ClickFirstEntry(app) ?? "(no safe entry button)"));
                int n = 0;
                foreach (var (what, go) in steps)
                {
                    string did = null;
                    try { did = go(); } catch (Exception ex) { Check($"V {name} {what}", false, (ex.InnerException ?? ex).ToString()); continue; }
                    Log($"{name}: {what} -> {did}");
                    yield return AfterNav(os, app, $"{name} {what}", $"{name}_{n++}");
                }
            }
            try { os.NavigateHome(); } catch (Exception) { }
            foreach (var g in switched) if (g != null) g.SetActive(false);
        }

        static string SafeUnlocked(Footlong.VendOS.App a)
        {
            try { return a.Unlocked.ToString(); } catch (Exception ex) { return ex.GetType().Name; }
        }

        IEnumerator WorkOrderToast()
        {
            var tracker = Singleton<ActivityTracker>.I;
            if (tracker == null) { Check("W1 ActivityTracker present in the Hub", false); yield break; }
            if (ExtTitleLoc == null) { Check("W StringExtension.Title(LocalizedString) found", false); yield break; }
            // a shipped work order that toasts on start, as WorkOrderManager.StartWorkOrder(ExternalReference) (0x4C4E6E0)
            WorkOrderDefinition def = null;
            object locID = null;
            string locTerm = null;
            foreach (var d in ContentLoadManager.GetAssetsOfType<WorkOrderDefinition>())
            {
                var data = d != null ? d.workOrderData : null;
                if (data == null || !data.showToastOnStart) continue;
                var l = data.GetType().GetField("locID", Any)?.GetValue(data);
                var term = l?.GetType().GetField("mTerm", Any)?.GetValue(l) as string;
                if (string.IsNullOrEmpty(term) || !byTerm.ContainsKey(term)) continue;
                def = d; locID = l; locTerm = term;
                break;
            }
            if (def == null) { Skip("W work-order toast", "no WorkOrderDefinition with showToastOnStart and a table term"); yield break; }
            string title = Call(ExtTitleLoc, locID);
            string name = title.Length > 0 ? title : def.workOrderData.workOrderName;   // WorkOrderManager.StartWorkOrder
            var payload = new Dictionary<string, object> { { "WorkOrderTitle", name }, { "WorkOrderRefID", def.RefId.RefId } };
            var activity = new SavedActivity(SavedActivityType.NewWorkOrder, payload);
            Log($"toast for work order {def.name} ('{locTerm}' -> '{name}'): '{activity.Title}' / '{activity.Description}'");
            tracker.AddTemporaryActivity(activity);

            var toast = typeof(ActivityTracker).GetField("toast", Any)?.GetValue(tracker) as Component;
            float t0 = Time.realtimeSinceStartup;
            while (toast != null && !toast.gameObject.activeInHierarchy && Time.realtimeSinceStartup - t0 < 10f) yield return null;
            Check("W1 the work-order toast comes up", toast != null && toast.gameObject.activeInHierarchy, $"after {Time.realtimeSinceStartup - t0:0.0} s");
            yield return new WaitForSecondsRealtime(0.8f);

            // expected: the NewWorkOrder localization's terms in the current language, {NAME} = the work order's title
            string expTitle = null, expDesc = null, lang = expectLang ?? CurrentLanguage();
            try
            {
                var locs = typeof(ActivityTracker).GetProperty("Localizations", Any).GetValue(tracker) as IDictionary;
                var entry = locs[SavedActivityType.NewWorkOrder];
                string Term(string f)
                {
                    var ls = entry.GetType().GetField(f, Any).GetValue(entry);
                    return ls.GetType().GetField("mTerm", Any).GetValue(ls) as string;
                }
                string expName = Expected(locTerm, "Title_English");
                expTitle = Expected(Term("Title"), lang).Replace("{NAME}", expName);
                expDesc = Expected(Term("Description"), lang).Replace("{NAME}", expName);
            }
            catch (Exception ex) { Log("expected toast text failed: " + ex.Message); }
            string shownTitle = null, shownDesc = null;
            if (toast != null)
            {
                var tt = toast.GetType().GetField("titleText", Any)?.GetValue(toast) as Component;
                var td = toast.GetType().GetField("descriptionText", Any)?.GetValue(toast) as Component;
                shownTitle = tt?.GetType().GetProperty("text")?.GetValue(tt) as string;
                shownDesc = td?.GetType().GetProperty("text")?.GetValue(td) as string;
            }
            Check("W2 the toast shows the table's text", shownTitle != null && shownTitle == expTitle && shownDesc == expDesc,
                $"title '{Short(shownTitle)}' (table '{Short(expTitle)}'), description '{Short(shownDesc)}' (table '{Short(expDesc)}'), language '{lang}'");
            Scan("Hub with the work-order toast up");
            if (toast != null) yield return Picture(toast, "Hub_workorder_toast", true);
        }

        void Finish()
        {
            running = false;
            try { Pause.BlockPauseUnpause = pauseBefore; } catch (Exception) { }
            if (expectLang != null) Log($"keys drawn: {keysDrawn.Count} distinct texts ({keysDrawnVendo} in the VendO)");
            Log($"{passed} passed, {failed} failed, {skipped} skipped");
            if (Has("-porttest-auto")) StartCoroutine(QuitSoon());
        }

        IEnumerator QuitSoon() { yield return new WaitForSecondsRealtime(3f); Application.Quit(0); }
    }
}
