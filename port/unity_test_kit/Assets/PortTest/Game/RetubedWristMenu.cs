using System;
using System.Collections.Generic;
using UnityEngine;

// PORT - NOT recovered code: the public hook of RETUBED's page on the game's wrist menu (the RETUBED tab). The PC layer
// draws the page (PortTest.RecompWrist); this file is what a mod sees. It keeps its shape between RETUBED releases (the
// rest of PortTest.* does not: recomp/docs/MODDING.md).
//
// Shaped like RETUBED's ConfiguR hooks (port/REPAIRS.md #400, ConfiguR.PortPagesRequested / PortAddPage / PortAddRow):
//   WristMenu.PortPagesRequested += menu =>
//   {
//       menu.PortAddPage("mymod", "My Mod");
//       menu.PortAddToggle("mymod", "God Mode", () => god.Value, v => god.Value = v);
//       menu.PortAddButton("mymod_crate", "Spawn Crate", SpawnCrate);
//   };
// The event is raised once for each wrist menu the host builds (a scene's menu), after RETUBED's own sections are on it.
// A mod that starts after a menu was built adds to WristMenu.PortMenus the same way. Rows read and write through the
// mod's own delegates, so the page never holds a value of its own: whatever else changes the value (a config file, the
// launcher's Mods page, a ConfiguR tab) shows on the wrist the next time the row is looked at.
//
// Every delegate runs guarded: one that throws is logged once and the menu goes on.
namespace Retubed
{
    /// <summary>The control a wrist row is drawn as.</summary>
    public enum WristRowKind
    {
        /// <summary>Two values, Off and On (the game's few-option field).</summary>
        Toggle,
        /// <summary>A few named values, four at most for a good look (the game's few-option field).</summary>
        Choice,
        /// <summary>A slider in whole steps, its read-out the name of the step (the game's free slider).</summary>
        Steps,
        /// <summary>A button that runs an action (a copy of one of the game's wrist buttons).</summary>
        Button,
        /// <summary>A line of text (the game's wrist label).</summary>
        Label,
    }

    /// <summary>RETUBED's page on the game's wrist menu: its menus, and the event that asks for mods' pages.</summary>
    public static class WristMenu
    {
        /// <summary>The version of this hook. It goes up only when something is added (2: PortShowPage, button order, a reason asked when drawn).</summary>
        public const int HostVersion = 2;

        /// <summary>Raised once for each wrist menu RETUBED builds, after RETUBED's own sections are on it.</summary>
        public static event Action<Menu> PortPagesRequested;

        /// <summary>The wrist menus RETUBED has built and that are still there.</summary>
        public static IReadOnlyList<Menu> PortMenus
        {
            get { Prune(); return menus.ToArray(); }
        }

        internal static readonly List<Menu> menus = new List<Menu>();

        /// <summary>the host lays a menu out again (set by PortTest.RecompWrist)</summary>
        internal static Action<Menu> HostChanged;

        /// <summary>the host opens a page (set by PortTest.RecompWrist): false when its entry is not shown</summary>
        internal static Func<Page, bool> ShowPageHost;

        internal static readonly string[] OffOn = { "Off", "On" };

        internal static void Prune() => menus.RemoveAll(m => !m.Alive);

        internal static void Raise(Menu m)
        {
            var hook = PortPagesRequested;
            if (hook == null) return;
            foreach (Delegate d in hook.GetInvocationList())
            {
                try { ((Action<Menu>)d)(m); }
                catch (Exception e)
                {
                    Debug.Log($"[Recomp] wrist: a PortPagesRequested handler of {d.Method.DeclaringType?.Assembly.GetName().Name ?? "a mod"} threw: {e.GetType().Name}: {e.Message}");
                    Debug.LogException(e);
                }
            }
        }

        static readonly HashSet<string> warned = new HashSet<string>();

        /// <summary>one line the first time a delegate of a row, page, or button throws</summary>
        internal static void Warn(string key, string what, Exception e)
        {
            if (!warned.Add(key)) return;
            Debug.Log($"[Recomp] wrist: {what} threw {e.GetType().Name}: {e.Message} (said once)");
        }

        /// <summary>One wrist menu (one of the game's WristMenuStateHandler) and what is on its RETUBED tab.</summary>
        public sealed class Menu
        {
            internal Menu(Footlong.WristMenuStateHandler handler) { Handler = handler; }

            /// <summary>The game's wrist menu this belongs to.</summary>
            public Footlong.WristMenuStateHandler Handler { get; }

            /// <summary>False once the menu is gone (its scene unloaded) or RETUBED gave its tab up.</summary>
            public bool Alive => !Detached && Handler != null;

            internal bool Detached;
            internal readonly List<Page> pages = new List<Page>();
            internal readonly List<Button> buttons = new List<Button>();
            internal int builtinOrder = -1;     // >= 0 while RETUBED adds its own sections: their order on the list

            /// <summary>The pages on this menu, in the order they were added.</summary>
            public IReadOnlyList<Page> PortPages => pages.FindAll(p => !p.Removed).ToArray();

            /// <summary>The action buttons on this menu's list.</summary>
            public IReadOnlyList<Button> PortButtons => buttons.FindAll(b => !b.Removed).ToArray();

            /// <summary>
            /// Adds a page (one entry on the RETUBED list, its rows behind it). A key already added returns that page,
            /// as ConfiguR's PortAddPage does. Mods' pages are listed after RETUBED's sections and the action buttons,
            /// alphabetical by title.
            /// </summary>
            public Page PortAddPage(string key, string title)
            {
                if (string.IsNullOrEmpty(key)) throw new ArgumentException("a wrist page needs a key", nameof(key));
                var p = PortPage(key);
                if (p != null) return p;
                p = new Page(this, key, string.IsNullOrEmpty(title) ? key : title);
                if (builtinOrder >= 0) p.Order = builtinOrder++;
                pages.Add(p);
                Changed();
                return p;
            }

            /// <summary>The page with this key, or null.</summary>
            public Page PortPage(string key)
            {
                foreach (var p in pages) if (!p.Removed && p.Key == key) return p;
                return null;
            }

            Page Need(string key) => PortPage(key) ?? throw new InvalidOperationException($"this wrist menu has no page '{key}': add it with PortAddPage first");

            static T NotNull<T>(T v, string name) where T : class => v ?? throw new ArgumentNullException(name);

            /// <summary>An Off and On row on the page with this key.</summary>
            public Row PortAddToggle(string key, string label, Func<bool> get, Action<bool> set)
            {
                NotNull(get, nameof(get)); NotNull(set, nameof(set));
                return Need(key).Add(new Row(WristRowKind.Toggle, label) { options = () => OffOn, get = () => get() ? 1 : 0, set = i => set(i == 1) });
            }

            /// <summary>
            /// A row of a few named values on the page with this key. options is asked again whenever the row is shown,
            /// so the list can change while the page is open. get and set take the index into it.
            /// </summary>
            public Row PortAddChoice(string key, string label, Func<string[]> options, Func<int> get, Action<int> set)
            {
                NotNull(options, nameof(options)); NotNull(get, nameof(get)); NotNull(set, nameof(set));
                return Need(key).Add(new Row(WristRowKind.Choice, label) { options = options, get = get, set = set });
            }

            /// <summary>
            /// A slider in whole steps on the page with this key: one step for each entry of options, the read-out the
            /// entry's text ("75 %", "2560 x 1440"). options is asked again whenever the row is shown.
            /// </summary>
            public Row PortAddSteps(string key, string label, Func<string[]> options, Func<int> get, Action<int> set)
            {
                NotNull(options, nameof(options)); NotNull(get, nameof(get)); NotNull(set, nameof(set));
                return Need(key).Add(new Row(WristRowKind.Steps, label) { options = options, get = get, set = set });
            }

            /// <summary>A button row on the page with this key that runs press.</summary>
            public Row PortAddAction(string key, string label, Action press)
            {
                NotNull(press, nameof(press));
                return Need(key).Add(new Row(WristRowKind.Button, label) { press = press });
            }

            /// <summary>A line of text on the page with this key.</summary>
            public Row PortAddLabel(string key, string text) => Need(key).Add(new Row(WristRowKind.Label, text));

            /// <summary>
            /// An action button on the RETUBED list itself, after RETUBED's sections and before the mods' pages. An id
            /// already added returns that button.
            /// </summary>
            public Button PortAddButton(string id, string title, Action press)
            {
                if (string.IsNullOrEmpty(id)) throw new ArgumentException("a wrist button needs an id", nameof(id));
                NotNull(press, nameof(press));
                foreach (var b in buttons) if (!b.Removed && b.Id == id) return b;
                var nb = new Button(this, id, string.IsNullOrEmpty(title) ? id : title, press);
                buttons.Add(nb);
                Changed();
                return nb;
            }

            /// <summary>
            /// Opens a page of this menu as its entry does (from a list button's press, for example). False when the page
            /// is not on this menu, was removed, or its entry is not shown now.
            /// </summary>
            public bool PortShowPage(Page page) => page != null && page.Menu == this && Alive && ShowPageHost != null && ShowPageHost(page);

            /// <summary>Shows every row of this menu again from its delegates now (the host also looks every quarter second while a page is open).</summary>
            public void PortRefresh() => Changed();

            internal void Changed()
            {
                if (Alive) HostChanged?.Invoke(this);
            }
        }

        /// <summary>One entry on the RETUBED list and the rows behind it.</summary>
        public sealed class Page
        {
            internal Page(Menu menu, string key, string title) { Menu = menu; Key = key; Title = title; }

            /// <summary>The menu the page is on.</summary>
            public Menu Menu { get; }

            /// <summary>The key it was added with.</summary>
            public string Key { get; }

            /// <summary>Its title, on its entry and above its rows.</summary>
            public string Title { get; internal set; }

            /// <summary>A shorter title the host uses when Title does not fit its entry (RETUBED's own sections).</summary>
            internal string ShortTitle;

            internal readonly List<Row> rows = new List<Row>();
            internal int Order = int.MaxValue;     // RETUBED's own sections: their place; mods' pages: alphabetical
            internal Func<bool> shown;
            internal bool Removed;

            /// <summary>The rows in order.</summary>
            public IReadOnlyList<Row> PortRows => rows.ToArray();

            /// <summary>Shows the page's entry only while shown returns true.</summary>
            public Page ShownWhen(Func<bool> shown)
            {
                this.shown = shown;
                Menu.Changed();
                return this;
            }

            /// <summary>Takes the page off the menu (its entry and rows).</summary>
            public void PortRemove()
            {
                if (Removed) return;
                Removed = true;
                Menu.Changed();
            }

            internal Row Add(Row r)
            {
                r.Page = this;
                rows.Add(r);
                Menu.Changed();
                return r;
            }

            internal bool IsShown()
            {
                if (Removed) return false;
                if (shown == null) return true;
                try { return shown(); }
                catch (Exception e) { Warn("page-shown:" + Key, $"the ShownWhen of the wrist page \"{Title}\"", e); return false; }
            }
        }

        /// <summary>One row of a page.</summary>
        public sealed class Row
        {
            internal Row(WristRowKind kind, string label) { Kind = kind; Label = label ?? ""; }

            /// <summary>The control it is drawn as.</summary>
            public WristRowKind Kind { get; }

            /// <summary>Its label (a label row's text).</summary>
            public string Label { get; }

            /// <summary>The page it is on.</summary>
            public Page Page { get; internal set; }

            internal Func<string[]> options;
            internal Func<int> get;
            internal Action<int> set;
            internal Action press;
            internal Func<bool> shown, enabled;
            internal string reason;
            internal Func<string> reasonFunc;
            internal bool breakBefore;

            /// <summary>
            /// Shows the row only while shown returns true. A hidden row takes no room: the rows after it move up.
            /// </summary>
            public Row ShownWhen(Func<bool> shown)
            {
                this.shown = shown;
                Page?.Menu.Changed();
                return this;
            }

            /// <summary>
            /// Dims the row while enabled returns false: it takes no input. reason, when given, is shown in place of the
            /// value (keep it to two or three words, such as "Not during a run").
            /// </summary>
            public Row EnabledWhen(Func<bool> enabled, string reason = null)
            {
                this.enabled = enabled;
                this.reason = reason;
                reasonFunc = null;
                Page?.Menu.Changed();
                return this;
            }

            /// <summary>
            /// As EnabledWhen with a fixed reason, but the reason is asked each time the dimmed row is drawn (a reason that
            /// changes, such as the place the player is in).
            /// </summary>
            public Row EnabledWhen(Func<bool> enabled, Func<string> reason)
            {
                this.enabled = enabled;
                this.reason = null;
                reasonFunc = reason;
                Page?.Menu.Changed();
                return this;
            }

            /// <summary>Starts a new screen of the page with this row (RETUBED's Reset to Quest Defaults).</summary>
            internal Row OnItsOwnScreen()
            {
                breakBefore = true;
                return this;
            }

            string Where => $"the wrist row \"{Label}\" of \"{Page?.Title}\"";

            internal bool IsShown()
            {
                if (shown == null) return true;
                try { return shown(); }
                catch (Exception e) { Warn("row-shown:" + Page?.Key + ":" + Label, Where + "'s ShownWhen", e); return false; }
            }

            internal bool IsEnabled()
            {
                if (enabled == null) return true;
                try { return enabled(); }
                catch (Exception e) { Warn("row-enabled:" + Page?.Key + ":" + Label, Where + "'s EnabledWhen", e); return false; }
            }

            internal string Reason
            {
                get
                {
                    if (reasonFunc == null) return reason;
                    try { return reasonFunc(); }
                    catch (Exception e) { Warn("row-reason:" + Page?.Key + ":" + Label, Where + "'s reason", e); return null; }
                }
            }

            /// <summary>the options now, or null when the delegate threw (the row keeps what it had)</summary>
            internal string[] Options()
            {
                if (options == null) return null;
                try { return options() ?? new string[0]; }
                catch (Exception e) { Warn("row-options:" + Page?.Key + ":" + Label, Where + "'s options", e); return null; }
            }

            /// <summary>the index now, or -1 when the delegate threw</summary>
            internal int Get()
            {
                if (get == null) return 0;
                try { return get(); }
                catch (Exception e) { Warn("row-get:" + Page?.Key + ":" + Label, Where + "'s get", e); return -1; }
            }

            internal void Set(int index)
            {
                if (set == null) return;
                try { set(index); }
                catch (Exception e) { Warn("row-set:" + Page?.Key + ":" + Label, Where + "'s set", e); }
            }

            internal void Press()
            {
                if (press == null) return;
                try { press(); }
                catch (Exception e) { Warn("row-press:" + Page?.Key + ":" + Label, Where + "'s action", e); }
            }
        }

        /// <summary>An action button on the RETUBED list.</summary>
        public sealed class Button
        {
            internal Button(Menu menu, string id, string title, Action press) { Menu = menu; Id = id; Title = title; this.press = press; }

            /// <summary>The menu it is on.</summary>
            public Menu Menu { get; }

            /// <summary>The id it was added with.</summary>
            public string Id { get; }

            /// <summary>Its text.</summary>
            public string Title { get; }

            /// <summary>How often it was pressed.</summary>
            public int Presses { get; private set; }

            /// <summary>Its place among the list's buttons: lower first, ties by title. 0 unless set.</summary>
            public int Order { get; private set; }

            /// <summary>Gives the button its place among the list's buttons (lower first, ties by title). It can be changed at any time.</summary>
            public Button PortSetOrder(int order)
            {
                if (Order == order) return this;
                Order = order;
                Menu.Changed();
                return this;
            }

            internal readonly Action press;
            internal Func<bool> shown;
            internal bool Removed;

            /// <summary>Shows the button only while shown returns true.</summary>
            public Button ShownWhen(Func<bool> shown)
            {
                this.shown = shown;
                Menu.Changed();
                return this;
            }

            /// <summary>Takes the button off the list.</summary>
            public void PortRemove()
            {
                if (Removed) return;
                Removed = true;
                Menu.Changed();
            }

            internal bool IsShown()
            {
                if (Removed) return false;
                if (shown == null) return true;
                try { return shown(); }
                catch (Exception e) { Warn("button-shown:" + Id, $"the ShownWhen of the wrist button \"{Title}\"", e); return false; }
            }

            internal void Press()
            {
                Presses++;
                try { press(); }
                catch (Exception e) { Warn("button-press:" + Id, $"the wrist button \"{Title}\"", e); }
            }
        }
    }

    /// <summary>
    /// The handshake for a modding library that draws its own wrist tab on older RETUBED builds (TubeKit). It finds this
    /// class by reflection ("Retubed.WristHandshake, PortTest.Game"), calls Claim, and from then on adds its pages to
    /// RETUBED's menus through these methods instead of drawing a tab. Every parameter and result is a plain .NET type
    /// (the handles are the WristMenu objects as object). See the design note's "The handshake".
    /// </summary>
    public static class WristHandshake
    {
        /// <summary>The version of the handshake. It goes up only when something is added (2: ShowPage, SetOrder, SetEnabledReason).</summary>
        public const int Version = 2;

        /// <summary>
        /// Says the client draws no wrist tab of its own. RETUBED then never gives its tab up for that client's
        /// assembly, and a tab it gave up for it comes back. client is the assembly's simple name ("TubeKit").
        /// </summary>
        public static void Claim(string client, string version) => PortTest.RecompWrist.Claim(client, version);

        /// <summary>Calls built for every wrist menu RETUBED has now and for each one it builds later. The menu is a WristMenu.Menu.</summary>
        public static void OnMenu(Action<object> built)
        {
            if (built == null) return;
            WristMenu.PortPagesRequested += m => built(m);
            foreach (var m in WristMenu.PortMenus)
            {
                try { built(m); }
                catch (Exception e) { WristMenu.Warn("handshake-menu", "a handshake client's menu callback", e); }
            }
        }

        /// <summary>Adds a page to a menu (WristMenu.Menu.PortAddPage). Returns the page.</summary>
        public static object AddPage(object menu, string key, string title) => ((WristMenu.Menu)menu).PortAddPage(key, title);

        /// <summary>
        /// Adds a row to a page. kind is "toggle", "choice", "steps", "button", or "label". A toggle takes two options
        /// (its Off and On texts, null for "Off" and "On"); get and set take the index. Returns the row.
        /// </summary>
        public static object AddRow(object page, string kind, string label, Func<string[]> options, Func<int> get, Action<int> set, Action press)
        {
            var p = (WristMenu.Page)page;
            var m = p.Menu;
            switch ((kind ?? "").ToLowerInvariant())
            {
                case "toggle":
                {
                    var r = new WristMenu.Row(WristRowKind.Toggle, label) { options = options ?? (() => WristMenu.OffOn), get = get, set = set };
                    if (get == null || set == null) throw new ArgumentNullException(get == null ? nameof(get) : nameof(set));
                    return p.Add(r);
                }
                case "choice": return m.PortAddChoice(p.Key, label, options, get, set);
                case "steps": return m.PortAddSteps(p.Key, label, options, get, set);
                case "button": return m.PortAddAction(p.Key, label, press);
                case "label": return m.PortAddLabel(p.Key, label);
            }
            throw new ArgumentException($"no wrist row kind '{kind}' (toggle, choice, steps, button, label)", nameof(kind));
        }

        /// <summary>Shows a row, page, or button only while shown returns true.</summary>
        public static void SetShown(object item, Func<bool> shown)
        {
            switch (item)
            {
                case WristMenu.Row r: r.ShownWhen(shown); break;
                case WristMenu.Page p: p.ShownWhen(shown); break;
                case WristMenu.Button b: b.ShownWhen(shown); break;
                default: throw new ArgumentException("not a wrist row, page, or button", nameof(item));
            }
        }

        /// <summary>Dims a row while enabled returns false, with reason in place of its value when given.</summary>
        public static void SetEnabled(object row, Func<bool> enabled, string reason) => ((WristMenu.Row)row).EnabledWhen(enabled, reason);

        /// <summary>Adds an action button to a menu's list (WristMenu.Menu.PortAddButton). Returns the button.</summary>
        public static object AddButton(object menu, string id, string title, Action press) => ((WristMenu.Menu)menu).PortAddButton(id, title, press);

        /// <summary>Takes a page or a button off its menu.</summary>
        public static void Remove(object item)
        {
            switch (item)
            {
                case WristMenu.Page p: p.PortRemove(); break;
                case WristMenu.Button b: b.PortRemove(); break;
                default: throw new ArgumentException("not a wrist page or button", nameof(item));
            }
        }

        /// <summary>Shows every row of every menu again from its delegates.</summary>
        public static void Refresh()
        {
            foreach (var m in WristMenu.PortMenus) m.PortRefresh();
        }

        /// <summary>
        /// Version 2. Opens a page of a menu as its entry does (from a button's press). False when the page is not on that
        /// menu, was removed, or its entry is not shown now.
        /// </summary>
        public static bool ShowPage(object menu, object page) =>
            menu is WristMenu.Menu m && page is WristMenu.Page p && m.PortShowPage(p);

        /// <summary>Version 2. Gives a button its place among the list's buttons (lower first, ties by title), now or later.</summary>
        public static void SetOrder(object button, int order) => ((WristMenu.Button)button).PortSetOrder(order);

        /// <summary>Version 2. Dims a row while enabled returns false, with reason asked each time it is drawn (null or empty: no reason).</summary>
        public static void SetEnabledReason(object row, Func<bool> enabled, Func<string> reason) => ((WristMenu.Row)row).EnabledWhen(enabled, reason);
    }
}
