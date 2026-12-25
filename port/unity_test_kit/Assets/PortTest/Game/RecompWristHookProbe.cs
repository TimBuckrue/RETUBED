using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using Retubed;
using UnityEngine;

namespace PortTest
{
    // -porttest-wristhook (desktop, Hub): the public hook a mod uses without TubeKit (Retubed.WristMenu, RetubedWristMenu.cs),
    // called as a mod calls it, then pressed on the held wrist menu as the player does.
    //   menus     the live wrist menu is in WristMenu.PortMenus
    //   order     a test page and a test action button go on the list after RETUBED's sections, the button before the page
    //   button    pressing the button's entry runs it once; buttons go by their order (PortSetOrder, lower first, ties by
    //             title), also when one is added late or its order changes; a button whose press calls PortShowPage opens
    //             the test page; PortShowPage of a page whose entry is hidden says false
    //   rows      on the test page: a toggle press and a choice and a step moved call set with the index; the read-outs
    //             show the option's text; a list rebuilt while the page is open shows its new options; an action row runs;
    //             a label shows its text; a row hidden by ShownWhen is not drawn and leaves no gap, and shows once its rule
    //             says so; a row dimmed by EnabledWhen looks dimmed, shows its reason in place of its value, and takes no
    //             change; a row whose get throws is said once in the log and the page goes on
    //   handshake WristHandshake, found by reflection as TubeKit would (version 2): a test client claims, adds a page with a
    //             toggle row that works, a dimmed row whose reason is asked when drawn, and a button ordered first whose press
    //             opens the page through ShowPage
    //   removed   PortRemove takes the page and the button off the list
    // Logs "[PortTest] wristhook: <check>: PASS|FAIL (...)" and "[PortTest] wristhook: N passed, M failed".
    public sealed class RecompWristHookProbe : NewBuildProbe
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void InstallMe() => Install<RecompWristHookProbe>("-porttest-wristhook");

        protected override string Tag => "wristhook";

        const string Key = "porttest_hook", Title = "Probe Hook", ButtonId = "porttest_hook_button", ButtonTitle = "Probe Button";
        bool toggle, showHidden, hsToggle;
        int choice, steps, actions, buttonPresses;
        string[] choices = { "Red", "Green", "Blue" };
        static readonly string[] Percent = Enumerable.Range(0, 11).Select(i => (i * 10) + " %").ToArray();
        int throwLines;
        WristMenu.Page page, hsPage;
        WristMenu.Button button, first, opens;
        WristMenu.Page hiddenPage;
        string whyText = "Not now";
        object hsButton;

        void OnLog(string condition, string stack, LogType type)
        {
            if (condition != null && condition.Contains("Probe Throws") && condition.Contains("threw")) throwLines++;
        }

        void OnEnable() { Application.logMessageReceived += OnLog; }
        void OnDisable() { Application.logMessageReceived -= OnLog; }

        protected override void Cleanup()
        {
            base.Cleanup();
            page?.PortRemove();
            hsPage?.PortRemove();
            button?.PortRemove();
            opens?.PortRemove();
            first?.PortRemove();
            hiddenPage?.PortRemove();
            (hsButton as WristMenu.Button)?.PortRemove();
            RecompWristTest.Release();
        }

        protected override IEnumerator Run()
        {
            yield return WaitForGame();
            string why = null;
            yield return RecompWristTest.Open(30f, w => why = w);
            if (!Check("menus: the wrist menu is held open with the RETUBED tab", why == null, why ?? "")) yield break;
            yield return Guarded("menus", Menus());
            yield return Guarded("order", Order());
            yield return Guarded("button", PressButton());
            yield return Guarded("rows", Rows());
            yield return Guarded("handshake", Handshake());
            yield return Guarded("removed", Removed());
        }

        IEnumerator Menus()
        {
            var s = RecompWristTest.Live(out _);
            Check("menus: the live wrist menu is in WristMenu.PortMenus", WristMenu.PortMenus.Contains(s.Menu) && s.Menu.Handler == s.Handler,
                  $"{WristMenu.PortMenus.Count} menu(s)");
            // as a mod adds to a menu built before it started
            var m = s.Menu;
            page = m.PortAddPage(Key, Title);
            m.PortAddToggle(Key, "Probe Toggle", () => toggle, v => toggle = v);
            m.PortAddChoice(Key, "Probe Choice", () => choices, () => choice, i => choice = i);
            m.PortAddSteps(Key, "Probe Steps", () => Percent, () => steps, i => steps = i);
            m.PortAddLabel(Key, "Probe note");
            m.PortAddToggle(Key, "Probe Hidden", () => false, v => { }).ShownWhen(() => showHidden);
            m.PortAddAction(Key, "Probe Action", () => actions++);
            m.PortAddToggle(Key, "Probe Locked", () => true, v => toggle = false).EnabledWhen(() => false, "Not during a run");
            m.PortAddChoice(Key, "Probe Throws", () => choices, () => throw new InvalidOperationException("probe"), i => { });
            m.PortAddToggle(Key, "Probe Why", () => true, v => { }).EnabledWhen(() => false, () => whyText);
            button = m.PortAddButton(ButtonId, ButtonTitle, () => buttonPresses++);
            opens = m.PortAddButton("porttest_hook_opens", "Probe Opens", () => m.PortShowPage(page));
            first = m.PortAddButton("porttest_hook_first", "Probe First", () => { }).PortSetOrder(-1);   // added last, ordered first
            hiddenPage = m.PortAddPage("porttest_hook_hidden", "Probe Hidden Page").ShownWhen(() => false);
            m.PortAddLabel(hiddenPage.Key, "hidden");
            Check("menus: PortAddPage with the same key returns the same page", m.PortAddPage(Key, "Other") == page && page.PortRows.Count == 9, $"{page.PortRows.Count} rows");
            yield return RecompWristTest.Settle();
        }

        static string TitleOf(object o) => o is WristMenu.Page p ? p.Title : o is WristMenu.Button b ? b.Title : "?";

        IEnumerator Order()
        {
            var s = RecompWristTest.Live(out _);
            if ((int)s.Handler.CurrentState != s.State) { RecompWristTest.PressTab(RecompWrist.TabText); yield return RecompWristTest.Settle(); }
            var titles = RecompWrist.Entries(s).Select(TitleOf).ToList();
            int own = s.Menu.PortPages.Count(p => p.Key.StartsWith("retubed_", StringComparison.Ordinal) && titles.Contains(p.Title));
            int b = titles.IndexOf(ButtonTitle), p2 = titles.IndexOf(Title);
            int f = titles.IndexOf("Probe First"), o = titles.IndexOf("Probe Opens");
            Check("order: the buttons and the page come after RETUBED's sections, the buttons by order then title, the page last",
                  own >= 4 && f == own && b == own + 1 && o == own + 2 && p2 > o, string.Join(", ", titles));
            first.PortSetOrder(5);
            yield return RecompWristTest.Settle();
            titles = RecompWrist.Entries(s).Select(TitleOf).ToList();
            Check("order: a changed order moves the button", titles.IndexOf("Probe First") == own + 2 && titles.IndexOf(ButtonTitle) == own, string.Join(", ", titles));
        }

        IEnumerator PressButton()
        {
            var s = RecompWristTest.Live(out _);
            if (s.Current != null) yield return RecompWristTest.PressControl(RecompWrist.Back);
            yield return PageTo(s, button);
            string why = RecompWristTest.Press(ButtonTitle);
            yield return RecompWristTest.Settle();
            Check("button: pressing its entry runs it once", why == null && buttonPresses == 1 && button.Presses == 1, why ?? $"{buttonPresses} press(es)");
            yield return PageTo(s, opens);
            why = RecompWristTest.Press("Probe Opens");
            yield return RecompWristTest.Settle();
            Check("button: a button whose press calls PortShowPage opens the page", why == null && s.Current != null && s.Current.Page == page && s.Current.Root.activeInHierarchy,
                  why ?? $"shows {(s.Current != null ? s.Current.Page.Title : "the list")}");
            Check("button: PortShowPage of a page whose entry is hidden says false", !s.Menu.PortShowPage(hiddenPage) && s.Current != null && s.Current.Page == page, "");
            yield return RecompWristTest.PressControl(RecompWrist.Back);
        }

        /// <summary>pages the list with Next and Previous, as the player does, to the screen that shows the entry</summary>
        static IEnumerator PageTo(RecompWrist.Screen s, object entry)
        {
            for (int guard = 0; guard < 10; guard++)
            {
                int i = s.Shown.IndexOf(entry);
                if (i < 0) yield break;
                int want = RecompWrist.ScreenOfEntry(i);
                if (want == s.ListScreen) yield break;
                yield return RecompWristTest.PressControl(want > s.ListScreen ? RecompWrist.Next : RecompWrist.Previous);
            }
        }

        IEnumerator Rows()
        {
            string why = null;
            yield return RecompWristTest.OpenPage(Key, w => why = w);
            if (!Check("rows: the test page opens on the wrist", why == null, why ?? "")) yield break;
            var s = RecompWristTest.Live(out _);
            var v = s.Current;
            RecompWristRow r = null;

            yield return RecompWristTest.ToRow("Probe Toggle", (x, w) => { r = x; why = w; });
            why = why ?? RecompWristTest.PressRow("Probe Toggle");
            yield return RecompWristTest.Settle();
            Check("rows: a toggle press calls set with On", why == null && toggle && r.Shown() == "On", why ?? $"value {toggle}, shows \"{r?.Shown()}\"");

            yield return RecompWristTest.ToRow("Probe Choice", (x, w) => { r = x; why = w; });
            why = why ?? RecompWristTest.SetRow(r, 2);
            yield return RecompWristTest.Settle();
            Check("rows: a choice moved calls set with the index and shows its text", why == null && choice == 2 && r.Shown() == "Blue", why ?? $"index {choice}, shows \"{r?.Shown()}\"");
            choices = new[] { "North", "East", "South", "West" };
            yield return RecompWristTest.Settle();
            Check("rows: a list rebuilt while the page is open shows its new options", r != null && r.CurrentOptions.Length == 4 && r.Shown() == "South",
                  $"{r?.CurrentOptions.Length} options, shows \"{r?.Shown()}\"");

            yield return RecompWristTest.ToRow("Probe Steps", (x, w) => { r = x; why = w; });
            why = why ?? RecompWristTest.SetRow(r, 7);
            yield return RecompWristTest.Settle();
            Check("rows: a step moved calls set with the index and shows its text", why == null && steps == 7 && r.Shown() == "70 %", why ?? $"index {steps}, shows \"{r?.Shown()}\"");

            yield return RecompWristTest.ToRow("Probe note", (x, w) => { r = x; why = w; });
            Check("rows: a label row shows its text", r != null && r.Shown() == "Probe note", why ?? r.Shown());

            var hidden = v.Rows.First(x => x != null && x.Row.Label == "Probe Hidden");
            Check("rows: a row hidden by ShownWhen is not drawn", !hidden.ShownNow && !hidden.gameObject.activeSelf, $"shown {hidden.ShownNow}");
            Check("rows: no gap where it is", RecompWristTest.NoGaps(v, out string gaps), gaps);
            showHidden = true;
            yield return RecompWristTest.Settle();
            Check("rows: it shows once its rule says so", hidden.ShownNow, $"shown {hidden.ShownNow}");
            showHidden = false;
            yield return RecompWristTest.Settle();

            yield return RecompWristTest.ToRow("Probe Action", (x, w) => { r = x; why = w; });
            why = why ?? RecompWristTest.PressRow("Probe Action");
            yield return RecompWristTest.Settle();
            Check("rows: an action row runs", why == null && actions == 1, why ?? $"{actions} run(s)");

            yield return RecompWristTest.ToRow("Probe Locked", (x, w) => { r = x; why = w; });
            bool dim = r != null && RecompWrist.LooksDimmed(r);
            string refused = r != null ? RecompWristTest.SetRow(r, 0) : why;
            yield return RecompWristTest.Settle();
            Check("rows: a row dimmed by EnabledWhen looks dimmed and shows its reason", dim && r.Shown() == "Not during a run", why ?? $"dimmed {dim}, shows \"{r?.Shown()}\"");
            Check("rows: it takes no change", refused != null && toggle, $"{refused ?? "the change was taken"}, toggle {toggle}");
            if (r != null && !string.IsNullOrEmpty(r.Shown()))
                Check("rows: the reason fits its control", RecompWristTest.Fits(r.ValueText, r.ValueText.rectTransform, out string f), f);

            yield return RecompWristTest.ToRow("Probe Why", (x, w) => { r = x; why = w; });
            string before = r?.Shown();
            whyText = "Later";
            yield return RecompWristTest.Settle();
            Check("rows: a reason given as a function is asked when the row is drawn", before == "Not now" && r != null && r.Shown() == "Later", $"\"{before}\" then \"{r?.Shown()}\"");

            yield return RecompWristTest.ToRow("Probe Throws", (x, w) => { r = x; why = w; });
            yield return RecompWristTest.Settle();
            yield return RecompWristTest.Settle();
            Check("rows: a get that throws is said once and the page goes on", throwLines == 1 && r != null && r.gameObject.activeSelf && s.Current == v,
                  $"{throwLines} log line(s), row {(r != null && r.gameObject.activeSelf ? "shown" : "not shown")}");
            yield return RecompWristTest.PressControl(RecompWrist.Back);
        }

        IEnumerator Handshake()
        {
            var t = Type.GetType("Retubed.WristHandshake, PortTest.Game");
            if (!Check("handshake: found by reflection as Retubed.WristHandshake, PortTest.Game, version 2", t != null && (int)t.GetField("Version").GetValue(null) >= 2, t != null ? "version " + t.GetField("Version").GetValue(null) : "not found")) yield break;
            t.GetMethod("Claim").Invoke(null, new object[] { "PortTestClient", "1" });
            var menus = new List<object>();
            t.GetMethod("OnMenu").Invoke(null, new object[] { new Action<object>(menus.Add) });
            var s = RecompWristTest.Live(out _);
            Check("handshake: OnMenu calls back for the menu already built", menus.Contains(s.Menu), $"{menus.Count} menu(s)");
            hsPage = (WristMenu.Page)t.GetMethod("AddPage").Invoke(null, new object[] { s.Menu, "porttest_handshake", "Probe Handshake" });
            t.GetMethod("AddRow").Invoke(null, new object[] { hsPage, "toggle", "Probe HS", null, new Func<int>(() => hsToggle ? 1 : 0), new Action<int>(i => hsToggle = i == 1), null });
            var dim = t.GetMethod("AddRow").Invoke(null, new object[] { hsPage, "toggle", "Probe HS Dim", null, new Func<int>(() => 0), new Action<int>(i => { }), null });
            t.GetMethod("SetEnabledReason").Invoke(null, new object[] { dim, new Func<bool>(() => false), new Func<string>(() => "Not here") });
            var menu = s.Menu;
            var pg = hsPage;
            hsButton = t.GetMethod("AddButton").Invoke(null, new object[] { s.Menu, "porttest_hs_button", "Probe HS Open", new Action(() => t.GetMethod("ShowPage").Invoke(null, new object[] { menu, pg })) });
            t.GetMethod("SetOrder").Invoke(null, new object[] { hsButton, -100 });
            yield return RecompWristTest.Settle();
            var titles = RecompWrist.Entries(s).Select(TitleOf).ToList();
            int own = s.Menu.PortPages.Count(p => p.Key.StartsWith("retubed_", StringComparison.Ordinal) && titles.Contains(p.Title));
            Check("handshake: SetOrder puts its button first among the buttons", titles.IndexOf("Probe HS Open") == own, string.Join(", ", titles));
            string why = null;
            if (s.Current != null) yield return RecompWristTest.PressControl(RecompWrist.Back);
            yield return PageTo(s, hsButton);
            why = RecompWristTest.Press("Probe HS Open");
            yield return RecompWristTest.Settle();
            Check("handshake: its button opens its page through ShowPage", why == null && s.Current != null && s.Current.Page == hsPage, why ?? $"shows {(s.Current != null ? s.Current.Page.Title : "the list")}");
            RecompWristRow dr = null;
            yield return RecompWristTest.ToRow("Probe HS Dim", (x, w) => dr = x);
            Check("handshake: SetEnabledReason dims the row with its reason", dr != null && RecompWrist.LooksDimmed(dr) && dr.Shown() == "Not here", $"shows \"{dr?.Shown()}\"");
            why = null;
            yield return RecompWristTest.OpenPage("porttest_handshake", w => why = w);
            yield return RecompWristTest.ToRow("Probe HS", (x, w) => why = why ?? w);
            why = why ?? RecompWristTest.PressRow("Probe HS");
            yield return RecompWristTest.Settle();
            Check("handshake: its page opens and its toggle works", why == null && hsToggle, why ?? $"value {hsToggle}");
            yield return RecompWristTest.PressControl(RecompWrist.Back);
        }

        IEnumerator Removed()
        {
            var s = RecompWristTest.Live(out _);
            page.PortRemove();
            hsPage.PortRemove();
            button.PortRemove();
            opens.PortRemove();
            first.PortRemove();
            hiddenPage.PortRemove();
            ((WristMenu.Button)hsButton).PortRemove();
            yield return RecompWristTest.Settle();
            var titles = RecompWrist.Entries(s).Select(TitleOf).ToList();
            Check("removed: PortRemove takes the pages and the button off the list", !titles.Contains(Title) && !titles.Contains(ButtonTitle) && !titles.Contains("Probe Handshake")
                  && !titles.Any(x => x.StartsWith("Probe", StringComparison.Ordinal))
            && s.List.transform.Cast<Transform>().All(x => !x.name.Contains("porttest_")), string.Join(", ", titles));
        }
    }
}
