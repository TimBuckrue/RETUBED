using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Reflection;
using System.Text;
using Footlong;
using Footlong.SharedUI;
using Retubed;
using TMPro;
using UnityEngine;
using UnityEngine.Events;
using UnityEngine.SceneManagement;
using UnityEngine.UI;
using Handler = Footlong.WristMenuStateHandler;
using Math = System.Math;
using State = Footlong.WristMenuStateHandler.WristMenuState;

namespace PortTest
{
    // PORT - NOT recovered code: RETUBED's page on the game's wrist menu, the RETUBED tab. Ported from TubeKit's wrist
    // menu (src/WristMenu), without Harmony: the PC layer is compiled with the game and uses its types directly.
    //
    // What a player sees: one more tab, "RETUBED", beside the game's tab row (Kit, Work, Game), in the first free slot to
    // its left (then to its right). Nothing else changes until it is pressed. Its page is one flat list of entries, five a
    // screen (Previous, Next, and a counter only when there is more than one screen): RETUBED's sections, then mods'
    // action buttons, then mods' pages alphabetical by title. An entry opens its rows, paged by height, with Back. Two
    // levels, no more.
    //
    // Living beside the game and other mods (as TubeKit does):
    //   - one tab and one page per wrist menu (WristMenuStateHandler), never in the game's tab row (a layout group sized
    //     for its three tabs) and never on the game's own pages; the game's tabs, pages, and buttons are not touched;
    //   - its state value is the first free one from 0x52540000 ("RT"), per menu, never one of the game's four nor
    //     TubeKit's range (0x54420000);
    //   - its page is a new empty object with a plain WristMenuPage; only single game buttons the game itself wired and
    //     the LinkedObject page's field prefabs are copied, so nothing another mod added comes along;
    //   - the tab is copied under an inactive holder and gets its state before anything can see it.
    // When it is built: no Harmony prefix on WristMenuStateHandler.Start here. Each scene's menus are found after the
    // scene loads (and every 5 s, for a rig made later) while their open menu is still off, so the page is in the menu's
    // page list before its Start first shows a page; a menu found already running gets its page hidden at once, as
    // TubeKit's late pass does.
    //
    // Giving way to TubeKit (the design note's table of version mixes): a TubeKit that draws its own tab (any TubeKit
    // assembly without the client marker or a Claim, or its tab object TubeKit_ModsTab under a menu) means RETUBED
    // draws no tab of its own, so there is never a second tab and no mod's rows are lost. RETUBED's settings stay on
    // the VendO's ConfiguR then. A client TubeKit claims (WristHandshake.Claim or the assembly marker) and adds its
    // pages through the public hook.
    //
    // Game members used (v200609): WristMenuStateHandler (CurrentState, private _pages), WristMenuStateButton (private
    // _wristMenuStateHandler, _wristMenuState), WristMenuPage (State, Show, Hide), WristMenuScenePage,
    // MenuLinkedObjectController (private _wristMenuStateHandler, _labelPrefab, _floatIntFieldPrefab,
    // _floatIntArrayFieldPrefab), WristMenuManager (private wristMenuOpen, wristMenuClosed for the probes),
    // SharedUI.ReactiveButton (OnClick).
    public static class RecompWrist
    {
        public const string TabText = "RETUBED";
        public const string TabName = "RETUBED_WristTab", PageName = "RETUBED_WristPage", RowName = "RETUBED_TabRow";
        public const string EntryPrefix = "RETUBED_Entry ", RowPrefix = "RETUBED_Row ";
        public const string TubeKitTabName = "TubeKit_ModsTab", TubeKitRowName = "TubeKit_TabRow";
        public const string TubeKitAssembly = "TubeKit";
        public const string ClientMarker = "RETUBED.WristClient";
        public const int StateBase = 0x52540000;
        public const int GameStates = 4;
        public const int PerScreen = 5;
        public const float Spacing = 4f;
        public const string Back = "Back", Previous = "Previous", Next = "Next";
        public const string WidestCounter = "10/10";
        const BindingFlags Inst = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance;

        static FieldInfo fPages, fTabHandler, fTabState, fCtrlHandler, fLabelPrefab, fFloatIntPrefab, fArrayPrefab;
        public static FieldInfo ManagerOpen, ManagerClosed;

        /// <summary>a game member the host needs is missing: no tab anywhere (said once at start)</summary>
        public static string Missing { get; private set; }

        /// <summary>why RETUBED draws no tab now (it gives way to TubeKit), or null</summary>
        public static string YieldReason { get; private set; }

        // ------------------------------------------------------------------------------------------ one menu

        public sealed class View
        {
            public WristMenu.Page Page;
            public GameObject Root;
            public ReactiveButton Entry;
            public TMP_Text Title;
            public RectTransform TitleRect;
            public Transform Controls;
            public ReactiveButton BackButton, PrevButton, NextButton;
            public TMP_Text Counter;
            public readonly List<RecompWristRow> Rows = new List<RecompWristRow>();
            public int Screen;
            public int ScreenCount = 1;
            public string ShownSignature = "";
        }

        public sealed class Screen
        {
            public Handler Handler;
            public WristMenu.Menu Menu;
            public int State;
            public GameObject Tab;
            public string TabLeftOut;
            public RectTransform GameRow, Row;
            public string Band;
            public bool Pending;
            public string RowSignature;
            public string Measured;
            public WristMenuPage Page;
            public RectTransform Content;
            public GameObject List;
            public Transform ListControls;
            public ReactiveButton ListPrev, ListNext;
            public TMP_Text ListCounter;
            public int ListScreen;
            public View Current;
            public readonly Dictionary<WristMenu.Page, View> Views = new Dictionary<WristMenu.Page, View>();
            public readonly Dictionary<WristMenu.Button, ReactiveButton> Buttons = new Dictionary<WristMenu.Button, ReactiveButton>();
            public readonly List<object> Shown = new List<object>();
            public string ListSignature = "";
            public ReactiveButton ButtonTemplate;
            public GameObject LabelPrefab, FloatIntPrefab, ArrayPrefab;
            public TMP_FontAsset Font;
            public bool Dirty;
            public bool Late;
        }

        static readonly List<Screen> screens = new List<Screen>();
        static readonly HashSet<int> failed = new HashSet<int>();
        static readonly HashSet<string> claims = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        static volatile bool assembliesChanged = true;
        static float nextPoll, nextKeep;

        public static IList<Screen> Screens
        {
            get { Prune(); return screens.ToArray(); }
        }

        public static Screen ScreenOf(Handler h)
        {
            foreach (var s in screens) if (s.Handler != null && s.Handler == h) return s;
            return null;
        }

        public static Screen ScreenOf(WristMenu.Menu m)
        {
            foreach (var s in screens) if (s.Menu == m) return s;
            return null;
        }

        static void Prune()
        {
            for (int i = screens.Count - 1; i >= 0; i--)
                if (screens[i].Handler == null || screens[i].Page == null)
                {
                    screens[i].Menu.Detached = true;
                    screens.RemoveAt(i);
                }
            WristMenu.Prune();
        }

        // ------------------------------------------------------------------------------------------ start

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void Install()
        {
            Missing = Probe();
            if (Missing != null) { Debug.Log("[Recomp] wrist: no RETUBED tab on the wrist menu: " + Missing); return; }
            WristMenu.HostChanged = m => { var s = ScreenOf(m); if (s != null) s.Dirty = true; };
            WristMenu.ShowPageHost = ShowPage;
            AppDomain.CurrentDomain.AssemblyLoad -= OnAssemblyLoad;
            AppDomain.CurrentDomain.AssemblyLoad += OnAssemblyLoad;
            RecompSettings.Changed -= RefreshAll;
            RecompSettings.Changed += RefreshAll;
            RecompPreview.StateChanged -= RefreshAll;
            RecompPreview.StateChanged += RefreshAll;
            RecompPsvr2.AvailabilityChanged -= MarkAllDirty;
            RecompPsvr2.AvailabilityChanged += MarkAllDirty;
            var go = new GameObject("RETUBED wrist host (port)");
            UnityEngine.Object.DontDestroyOnLoad(go);
            go.AddComponent<RecompWristHost>();
        }

        // any thread: looked at on the main thread at the next tick
        static void OnAssemblyLoad(object sender, AssemblyLoadEventArgs e) => assembliesChanged = true;

        /// <summary>null when every game member the host needs is there, else the first one missing</summary>
        public static string Probe()
        {
            fPages = typeof(Handler).GetField("_pages", Inst);
            fTabHandler = typeof(WristMenuStateButton).GetField("_wristMenuStateHandler", Inst);
            fTabState = typeof(WristMenuStateButton).GetField("_wristMenuState", Inst);
            fCtrlHandler = typeof(MenuLinkedObjectController).GetField("_wristMenuStateHandler", Inst);
            fLabelPrefab = typeof(MenuLinkedObjectController).GetField("_labelPrefab", Inst);
            fFloatIntPrefab = typeof(MenuLinkedObjectController).GetField("_floatIntFieldPrefab", Inst);
            fArrayPrefab = typeof(MenuLinkedObjectController).GetField("_floatIntArrayFieldPrefab", Inst);
            ManagerOpen = typeof(WristMenuManager).GetField("wristMenuOpen", Inst);
            ManagerClosed = typeof(WristMenuManager).GetField("wristMenuClosed", Inst);
            var checks = new (string name, object member)[]
            {
                ("WristMenuStateHandler._pages", fPages), ("WristMenuStateButton._wristMenuStateHandler", fTabHandler),
                ("WristMenuStateButton._wristMenuState", fTabState), ("MenuLinkedObjectController._wristMenuStateHandler", fCtrlHandler),
                ("MenuLinkedObjectController._labelPrefab", fLabelPrefab), ("MenuLinkedObjectController._floatIntFieldPrefab", fFloatIntPrefab),
                ("MenuLinkedObjectController._floatIntArrayFieldPrefab", fArrayPrefab), ("WristMenuManager.wristMenuOpen", ManagerOpen),
            };
            foreach (var (name, member) in checks)
                if (member == null) return name + " is missing";
            if (!typeof(IList).IsAssignableFrom(fPages.FieldType)) return "WristMenuStateHandler._pages is not a list";
            if (Enum.GetValues(typeof(State)).Length != GameStates) return "the wrist menu has another number of tabs than RETUBED knows";
            return RecompWristRow.Probe();
        }

        // ------------------------------------------------------------------------------------------ finding menus, giving way

        /// <summary>finds the scenes' wrist menus and builds RETUBED's page in each that has none (main thread)</summary>
        public static void Scan()
        {
            if (Missing != null) return;
            Prune();
            UpdateYield();
            if (YieldReason != null) return;
            foreach (var h in UnityEngine.Object.FindObjectsByType<Handler>(FindObjectsInactive.Include, FindObjectsSortMode.None))
            {
                if (h == null || !h.gameObject.scene.IsValid() || ScreenOf(h) != null || failed.Contains(h.GetInstanceID())) continue;
                try
                {
                    if (Attach(h) != null) continue;
                    if (YieldReason != null) return;   // TubeKit's tab was found on it
                    failed.Add(h.GetInstanceID());
                }
                catch (Exception e)
                {
                    failed.Add(h.GetInstanceID());
                    Debug.Log($"[Recomp] wrist: could not add the RETUBED tab to the wrist menu at {PathOf(h.transform)}: {e.GetType().Name}: {e.Message}");
                    Debug.LogException(e);
                }
            }
        }

        /// <summary>a TubeKit that draws its own tab is loaded: why, else null</summary>
        public static string TubeKitWithItsOwnTab()
        {
            foreach (var a in AppDomain.CurrentDomain.GetAssemblies())
            {
                AssemblyName n;
                try { n = a.GetName(); } catch (Exception) { continue; }
                if (!string.Equals(n.Name, TubeKitAssembly, StringComparison.OrdinalIgnoreCase)) continue;
                if (claims.Contains(n.Name) || IsClient(a)) continue;
                return $"TubeKit {n.Version} draws its own wrist tab";
            }
            return null;
        }

        static bool IsClient(Assembly a)
        {
            try
            {
                foreach (var m in a.GetCustomAttributes(typeof(AssemblyMetadataAttribute), false))
                    if (m is AssemblyMetadataAttribute md && md.Key == ClientMarker) return true;
            }
            catch (Exception) { }
            return false;
        }

        static void UpdateYield()
        {
            if (!assembliesChanged) return;
            assembliesChanged = false;
            string why = TubeKitWithItsOwnTab();
            if (why != null) GiveWay(why);
            else if (YieldReason != null && YieldReason.StartsWith("TubeKit ", StringComparison.Ordinal))
            {
                Debug.Log("[Recomp] wrist: no TubeKit draws its own tab now: the RETUBED tab comes back");
                YieldReason = null;
            }
        }

        /// <summary>RETUBED draws no tab: every page it built is taken off again, and none is built while the reason holds</summary>
        public static void GiveWay(string why)
        {
            bool first = YieldReason == null;
            YieldReason = why;
            if (first) Debug.Log($"[Recomp] wrist: {why}: RETUBED adds no tab of its own (its settings stay on the VendO's ConfiguR)");
            foreach (var s in screens.ToArray()) Detach(s);
        }

        /// <summary>the handshake: a client says it draws no tab, so RETUBED keeps or brings back its own</summary>
        public static void Claim(string client, string version)
        {
            if (string.IsNullOrEmpty(client)) return;
            claims.Add(client);
            Debug.Log($"[Recomp] wrist: {client} {version} is a client of the RETUBED tab (handshake {WristHandshake.Version})");
            assembliesChanged = true;
            if (YieldReason != null && YieldReason.StartsWith("TubeKit's tab", StringComparison.Ordinal)) YieldReason = null;
            Scan();
        }

        /// <summary>for the probes: forget a tab object's reason so the next scan looks again</summary>
        public static void LookAgain()
        {
            assembliesChanged = true;
            if (YieldReason != null && YieldReason.StartsWith("TubeKit's tab", StringComparison.Ordinal)) YieldReason = null;
            failed.Clear();
        }

        static void Detach(Screen s)
        {
            RecompWristSections.ClosePreview(s, "the RETUBED tab is given up");
            screens.Remove(s);
            s.Menu.Detached = true;
            WristMenu.menus.Remove(s.Menu);
            if (s.Handler != null)
            {
                var pages = PagesOf(s.Handler);
                if (pages != null && s.Page != null) pages.Remove(s.Page);
                if ((int)s.Handler.CurrentState == s.State) s.Handler.CurrentState = State.Scene;
            }
            if (s.Page != null) UnityEngine.Object.Destroy(s.Page.gameObject);
            if (s.Row != null) UnityEngine.Object.Destroy(s.Row.gameObject);
            Debug.Log($"[Recomp] wrist: the RETUBED tab is off the wrist menu at {(s.Handler != null ? PathOf(s.Handler.transform) : "(gone)")}");
        }

        static Transform FindChild(Transform t, string name, int depth)
        {
            if (t == null || depth < 0) return null;
            if (t.name == name) return t;
            for (int i = 0; i < t.childCount; i++)
            {
                var f = FindChild(t.GetChild(i), name, depth - 1);
                if (f != null) return f;
            }
            return null;
        }

        // ------------------------------------------------------------------------------------------ the tick

        /// <summary>every frame from the host object: posted layouts, the quarter-second look at an open page, the tab's place</summary>
        public static void Tick()
        {
            if (Missing != null) return;
            if (assembliesChanged) UpdateYield();
            bool poll = Time.unscaledTime >= nextPoll, keep = Time.unscaledTime >= nextKeep;
            if (poll) nextPoll = Time.unscaledTime + 0.25f;
            if (keep) nextKeep = Time.unscaledTime + 0.5f;
            for (int i = screens.Count - 1; i >= 0; i--)
            {
                if (i >= screens.Count) continue;
                var s = screens[i];
                if (s.Handler == null || s.Page == null) { Prune(); continue; }
                try
                {
                    if (keep)
                    {
                        if (s.GameRow != null && FindChild(s.GameRow.parent, TubeKitTabName, 2) != null) { GiveWay("TubeKit's tab is on the wrist menu at " + PathOf(s.Handler.transform)); return; }
                        if (s.Pending || Signature(s) != s.RowSignature || Overlapped(s)) PlaceTab(s, false);
                    }
                    if (s.Dirty) { s.Dirty = false; Relayout(s); }
                    else if (poll && s.Page.gameObject.activeInHierarchy) Poll(s);
                }
                catch (Exception e)
                {
                    WristMenu.Warn("tick:" + s.State, "keeping the RETUBED page of " + PathOf(s.Handler.transform), e);
                }
            }
        }

        static void MarkAllDirty()
        {
            foreach (var s in screens) s.Dirty = true;
        }

        /// <summary>a setting changed (RecompSettings.Changed, the preview): every open page shows it now</summary>
        public static void RefreshAll()
        {
            foreach (var s in screens)
            {
                if (s.Current == null) { s.Dirty = true; continue; }
                foreach (var r in s.Current.Rows) if (r != null) r.Refresh();
                if (ShownSignature(s.Current) != s.Current.ShownSignature) ShowRows(s, s.Current);
            }
        }

        /// <summary>a quarter-second look at what is shown: the list's entries, the open page's rows</summary>
        static void Poll(Screen s)
        {
            if (s.Current == null)
            {
                if (ListSignature(s) != s.ListSignature) Relayout(s);
                return;
            }
            if (!s.Current.Page.IsShown() || s.Current.Page.Removed) { Relayout(s); return; }
            if (ShownSignature(s.Current) != s.Current.ShownSignature) { ShowRows(s, s.Current); return; }
            foreach (var r in s.Current.Rows) if (r != null && r.gameObject.activeSelf) r.Refresh();
        }

        // ------------------------------------------------------------------------------------------ building

        public static string PathOf(Transform t)
        {
            var parts = new List<string>();
            for (; t != null; t = t.parent) parts.Add(t.name);
            parts.Reverse();
            return string.Join("/", parts);
        }

        public static IList PagesOf(Handler h) => fPages.GetValue(h) as IList;

        public static int StateOf(WristMenuStateButton b) => Convert.ToInt32(fTabState.GetValue(b));

        static Handler HandlerOf(WristMenuStateButton b) => fTabHandler.GetValue(b) as Handler;

        /// <summary>every tab of the menu, any mod's included, found by type and menu</summary>
        public static List<WristMenuStateButton> TabsOf(Handler h)
        {
            var list = new List<WristMenuStateButton>();
            foreach (var b in UnityEngine.Object.FindObjectsByType<WristMenuStateButton>(FindObjectsInactive.Include, FindObjectsSortMode.InstanceID))
                if (b != null && HandlerOf(b) == h) list.Add(b);
            return list;
        }

        static HashSet<string> managedNames;
        static readonly Dictionary<Assembly, bool> gameAssembly = new Dictionary<Assembly, bool>();

        /// <summary>the simple names of the assemblies shipped in the game's Managed folder (read once)</summary>
        public static HashSet<string> ManagedNames()
        {
            if (managedNames != null) return managedNames;
            var set = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            try
            {
                foreach (var f in System.IO.Directory.GetFiles(System.IO.Path.Combine(Application.dataPath, "Managed"), "*.dll"))
                    set.Add(System.IO.Path.GetFileNameWithoutExtension(f));
            }
            catch (Exception e) { Debug.Log("[Recomp] wrist: the game's Managed folder could not be read: " + e.Message); }
            return managedNames = set;
        }

        /// <summary>
        /// the rule, by the assembly's name alone: the game's, Unity's, or TextMeshPro's when a file of that name ships in the
        /// game's Managed folder, never RETUBED's own (PortTest.*). Not by its Location: BepInEx's preloader patches Unity's
        /// own assemblies (UnityEngine.CoreModule) and loads them from memory, with an empty Location, so a Location test
        /// takes every Transform for a mod's. A mod's assembly, loaded from a file or from memory (Assembly.Load of bytes,
        /// Harmony's dynamic ones), has a name of its own that no Managed file has
        /// </summary>
        public static bool IsGameAssembly(string name, ICollection<string> managed) =>
            !string.IsNullOrEmpty(name) && !name.StartsWith("PortTest", StringComparison.Ordinal) && managed != null && managed.Contains(name);

        /// <summary>a component of the game, Unity, or TextMeshPro, not a mod's nor RETUBED's own (IsGameAssembly)</summary>
        public static bool GameComponent(Component c)
        {
            if (c == null) return false;
            var asm = c.GetType().Assembly;
            if (!gameAssembly.TryGetValue(asm, out bool game))
            {
                string name;
                try { name = asm.GetName().Name; } catch (Exception) { name = null; }
                gameAssembly[asm] = game = IsGameAssembly(name, ManagedNames());
            }
            return game;
        }

        public static bool GameOnly(GameObject g)
        {
            foreach (var c in g.GetComponentsInChildren<Component>(true))
                if (c == null || !GameComponent(c)) return false;
            return true;
        }

        static bool IsLocalization(Component c) => c != null && c.GetType().Name.IndexOf("Locali", StringComparison.OrdinalIgnoreCase) >= 0;

        public static WristMenuPage ScenePageOf(Handler h)
        {
            WristMenuPage any = null;
            foreach (var o in PagesOf(h))
            {
                var p = o as WristMenuPage;
                if (p == null || p.State != State.Scene) continue;
                if (p is WristMenuScenePage) return p;
                if (any == null) any = p;
            }
            return any;
        }

        public static WristMenuStateButton TabTemplate(Handler h)
        {
            WristMenuStateButton best = null;
            foreach (var b in TabsOf(h))
            {
                if (StateOf(b) != (int)State.Scene || !GameOnly(b.gameObject)) continue;
                if (best == null || (b.transform.parent == best.transform.parent && b.transform.GetSiblingIndex() < best.transform.GetSiblingIndex())) best = b;
            }
            return best;
        }

        /// <summary>a button the game itself wired on its Game page: text, the fewest pictures, first in order</summary>
        public static ReactiveButton ButtonTemplate(WristMenuPage scene)
        {
            if (scene == null) return null;
            ReactiveButton best = null;
            int bestScore = int.MaxValue;
            foreach (var b in scene.GetComponentsInChildren<ReactiveButton>(true))
            {
                if (b == null || b.OnClick == null || !GameOnly(b.gameObject)) continue;
                bool wired = false;
                for (int i = 0; i < b.OnClick.GetPersistentEventCount(); i++)
                    wired |= b.OnClick.GetPersistentTarget(i) is WristMenuScenePage && !string.IsNullOrEmpty(b.OnClick.GetPersistentMethodName(i));
                if (!wired) continue;
                int pictures = 0;
                foreach (var g in b.GetComponentsInChildren<Image>(true)) if (g.gameObject != b.gameObject) pictures++;
                int score = (b.GetComponentInChildren<TMP_Text>(true) != null ? 0 : 1000) + pictures;
                if (score < bestScore) { best = b; bestScore = score; }
            }
            return best;
        }

        static MenuLinkedObjectController ControllerOf(Handler h)
        {
            MenuLinkedObjectController any = null;
            foreach (var c in UnityEngine.Object.FindObjectsByType<MenuLinkedObjectController>(FindObjectsInactive.Include, FindObjectsSortMode.InstanceID))
            {
                if (c == null) continue;
                if (fCtrlHandler.GetValue(c) as Handler == h) return c;
                if (any == null) any = c;
            }
            return any;
        }

        static GameObject CopyQuiet(GameObject original, out GameObject holder)
        {
            holder = new GameObject("RETUBED holder");
            holder.SetActive(false);
            return UnityEngine.Object.Instantiate(original, holder.transform, false);
        }

        /// <summary>a copy of a game button: its click events cleared, its localization taken off, the text set</summary>
        public static ReactiveButton CopyButton(Screen s, Transform parent, string name, string text, UnityAction onClick)
        {
            var go = CopyQuiet(s.ButtonTemplate.gameObject, out var holder);
            go.name = name;
            var rb = go.GetComponent<ReactiveButton>();
            rb.OnClick = new UnityEvent();
            foreach (var b in go.GetComponentsInChildren<UnityEngine.UI.Button>(true)) b.onClick = new UnityEngine.UI.Button.ButtonClickedEvent();
            foreach (var c in go.GetComponentsInChildren<Component>(true))
                if (IsLocalization(c)) UnityEngine.Object.DestroyImmediate(c);
            SetText(go, text);
            if (onClick != null) rb.OnClick.AddListener(onClick);
            go.transform.SetParent(parent, false);
            go.SetActive(true);
            UnityEngine.Object.Destroy(holder);
            return rb;
        }

        public static void SetText(GameObject g, string text)
        {
            var t = g.GetComponentInChildren<TMP_Text>(true);
            if (t != null) t.text = text ?? "";
        }

        public static string TextOf(Component c) => c != null ? c.GetComponentInChildren<TMP_Text>(true)?.text : null;

        static RectTransform NewRect(string name, Transform parent)
        {
            var go = new GameObject(name, typeof(RectTransform));
            go.layer = parent.gameObject.layer;
            var rt = (RectTransform)go.transform;
            rt.SetParent(parent, false);
            return rt;
        }

        static void Stretch(RectTransform rt, float pad)
        {
            rt.anchorMin = Vector2.zero;
            rt.anchorMax = Vector2.one;
            rt.pivot = new Vector2(0.5f, 0.5f);
            rt.offsetMin = new Vector2(pad, pad);
            rt.offsetMax = new Vector2(-pad, -pad);
        }

        static void Column(RectTransform rt)
        {
            var v = rt.gameObject.AddComponent<VerticalLayoutGroup>();
            v.childAlignment = TextAnchor.UpperCenter;
            v.childControlWidth = true;
            v.childForceExpandWidth = true;
            v.childControlHeight = false;
            v.childForceExpandHeight = false;
            v.spacing = Spacing;
        }

        /// <summary>the tab's label on one line: sized down only as far as needed (never below 60 percent), cut with an ellipsis below that</summary>
        static void FitOwnLabel(GameObject tab)
        {
            var t = tab.GetComponentInChildren<TMP_Text>(true);
            if (t == null) return;
            float size = t.enableAutoSizing ? t.fontSizeMax : t.fontSize;
            t.textWrappingMode = TextWrappingModes.NoWrap;
            t.enableAutoSizing = true;
            t.fontSizeMax = size;
            t.fontSizeMin = size * 0.6f;
            t.overflowMode = TextOverflowModes.Ellipsis;
        }

        /// <summary>a row of controls: Back (on a page), Previous, the counter, Next, as high as a button</summary>
        static Transform Controls(Screen s, Transform parent, out ReactiveButton back, out ReactiveButton prev, out TMP_Text counter, out ReactiveButton next,
                                  bool withBack, Action onBack, Action onPrev, Action onNext)
        {
            var row = NewRect("RETUBED_Controls", parent);
            row.sizeDelta = new Vector2(0f, ((RectTransform)s.ButtonTemplate.transform).rect.height);
            var hl = row.gameObject.AddComponent<HorizontalLayoutGroup>();
            hl.childControlWidth = true;
            hl.childForceExpandWidth = false;
            hl.childControlHeight = true;
            hl.childForceExpandHeight = true;
            hl.spacing = Spacing;
            back = withBack ? CopyButton(s, row, "RETUBED_Back", Back, () => Guard("Back", onBack)) : null;
            prev = CopyButton(s, row, "RETUBED_Previous", Previous, () => Guard("Previous", onPrev));
            var ct = NewRect("RETUBED_Counter", row);
            var t = ct.gameObject.AddComponent<TextMeshProUGUI>();
            var like = s.ButtonTemplate.GetComponentInChildren<TMP_Text>(true);
            if (like != null) { t.font = like.font; t.color = like.color; t.fontSize = like.enableAutoSizing ? Math.Max(like.fontSize, like.fontSizeMin) : like.fontSize; }
            else { if (s.Font != null) t.font = s.Font; t.color = Color.white; }
            t.enableAutoSizing = false;
            t.textWrappingMode = TextWrappingModes.NoWrap;
            t.overflowMode = TextOverflowModes.Overflow;
            t.alignment = TextAlignmentOptions.Center;
            t.raycastTarget = false;
            ct.gameObject.AddComponent<LayoutElement>().flexibleWidth = 0f;
            counter = t;
            next = CopyButton(s, row, "RETUBED_Next", Next, () => Guard("Next", onNext));
            foreach (var b in new[] { back, prev, next })
            {
                if (b == null) continue;
                var le = b.GetComponent<LayoutElement>() ?? b.gameObject.AddComponent<LayoutElement>();
                le.minWidth = 0f;
                le.preferredWidth = 0f;
                le.flexibleWidth = 1f;
            }
            return row;
        }

        static void Guard(string what, Action a)
        {
            try { a?.Invoke(); }
            catch (Exception e) { WristMenu.Warn("control:" + what, "the wrist menu's " + what, e); }
        }

        static void SyncCounter(TMP_Text counter, Component button)
        {
            if (counter == null) return;
            var like = button != null ? button.GetComponentInChildren<TMP_Text>(true) : null;
            if (like != null)
            {
                if (like.gameObject.activeInHierarchy) like.ForceMeshUpdate();
                if (like.fontSize > counter.fontSize) counter.fontSize = like.fontSize;
            }
            var le = counter.GetComponent<LayoutElement>();
            if (le == null) return;
            float width = counter.GetPreferredValues(WidestCounter).x + counter.fontSize;
            le.minWidth = le.preferredWidth = width;
        }

        public static void Dim(Component w, bool on)
        {
            if (w == null) return;
            var g = w.GetComponent<CanvasGroup>();
            if (g == null)
            {
                if (on) return;
                g = w.gameObject.AddComponent<CanvasGroup>();
            }
            g.interactable = on;
            g.blocksRaycasts = on;
            g.alpha = on ? 1f : RecompPage.DisabledAlpha;
        }

        public static bool LooksDimmed(Component w)
        {
            var g = w != null ? w.GetComponent<CanvasGroup>() : null;
            return g != null && !g.interactable && !g.blocksRaycasts && g.alpha < 0.5f;
        }

        static int PickState(IEnumerable<int> taken)
        {
            var set = new HashSet<int>(taken);
            for (int v = StateBase; v < int.MaxValue; v++)
                if (v >= GameStates && !set.Contains(v) && (v < 0x54420000 || v > 0x5442FFFF)) return v;
            throw new InvalidOperationException("no state value is free");
        }

        /// <summary>builds RETUBED's tab and page in a wrist menu, then RETUBED's sections and the mods' pages on it</summary>
        public static Screen Attach(Handler h)
        {
            var pages = PagesOf(h);
            var scene = pages != null ? ScenePageOf(h) : null;
            var tabTemplate = TabTemplate(h);
            var buttonTemplate = ButtonTemplate(scene);
            var ctrl = ControllerOf(h);
            string missing = pages == null ? "no page list" : scene == null ? "no Game page" : tabTemplate == null ? "no Game tab of the game's own"
                : buttonTemplate == null ? "no button of the game's own on its Game page" : ctrl == null ? "no linked item page" : null;
            if (missing != null)
            {
                Debug.Log($"[Recomp] wrist: no RETUBED tab on the wrist menu at {PathOf(h.transform)}: it has {missing}");
                return null;
            }
            // TubeKit was there first (its tab sits in a row of its own beside the game's)
            if (FindChild(tabTemplate.transform.parent != null ? tabTemplate.transform.parent.parent : null, TubeKitTabName, 2) != null)
            {
                GiveWay("TubeKit's tab is on the wrist menu at " + PathOf(h.transform));
                return null;
            }
            var s = new Screen
            {
                Handler = h, ButtonTemplate = buttonTemplate, Late = h.isActiveAndEnabled,
                LabelPrefab = fLabelPrefab.GetValue(ctrl) as GameObject, FloatIntPrefab = fFloatIntPrefab.GetValue(ctrl) as GameObject,
                ArrayPrefab = fArrayPrefab.GetValue(ctrl) as GameObject,
            };
            s.Font = (tabTemplate.GetComponentInChildren<TMP_Text>(true) ?? buttonTemplate.GetComponentInChildren<TMP_Text>(true))?.font;
            var taken = new List<int>();
            foreach (var o in pages) if (o is WristMenuPage p && p != null) taken.Add((int)p.State);
            foreach (var b in TabsOf(h)) taken.Add(StateOf(b));
            s.State = PickState(taken);

            GameObject pageObject = null, tab = null, tabRow = null;
            try
            {
                var srt = (RectTransform)scene.transform;
                var prt = NewRect(PageName, srt.parent);
                pageObject = prt.gameObject;
                pageObject.SetActive(false);
                prt.anchorMin = srt.anchorMin;
                prt.anchorMax = srt.anchorMax;
                prt.pivot = srt.pivot;
                prt.sizeDelta = srt.sizeDelta;
                prt.anchoredPosition = srt.anchoredPosition;
                prt.localRotation = srt.localRotation;
                prt.localScale = Vector3.one;
                s.Page = pageObject.AddComponent<WristMenuPage>();
                s.Page.State = (State)s.State;
                s.Content = NewRect("RETUBED_Content", prt);
                Stretch(s.Content, 4f);
                var list = NewRect("RETUBED_List", s.Content);
                Stretch(list, 0f);
                Column(list);
                s.List = list.gameObject;
                s.ListControls = Controls(s, list, out _, out s.ListPrev, out s.ListCounter, out s.ListNext, false, null,
                                          () => { s.ListScreen--; Relayout(s); }, () => { s.ListScreen++; Relayout(s); });

                var copy = CopyQuiet(tabTemplate.gameObject, out var holder);
                tab = copy;
                copy.name = TabName;
                var stateButton = copy.GetComponent<WristMenuStateButton>();
                fTabState.SetValue(stateButton, Enum.ToObject(typeof(State), s.State));
                fTabHandler.SetValue(stateButton, h);
                var rb = copy.GetComponent<ReactiveButton>();
                if (rb != null) rb.OnClick = new UnityEvent();
                foreach (var c in copy.GetComponentsInChildren<Component>(true))
                    if (IsLocalization(c)) UnityEngine.Object.DestroyImmediate(c);
                SetText(copy, TabText);
                FitOwnLabel(copy);
                s.GameRow = tabTemplate.transform.parent as RectTransform;
                s.Row = NewRect(RowName, s.GameRow.parent);
                tabRow = s.Row.gameObject;
                copy.transform.SetParent(s.Row, false);
                copy.SetActive(tabTemplate.gameObject.activeSelf);
                UnityEngine.Object.Destroy(holder);
                s.Tab = copy;
                pages.Add(s.Page);
            }
            catch (Exception)
            {
                if (pageObject != null) UnityEngine.Object.Destroy(pageObject);
                if (tab != null) UnityEngine.Object.Destroy(tab);
                if (tabRow != null) UnityEngine.Object.Destroy(tabRow);
                if (s.Page != null) pages.Remove(s.Page);
                throw;
            }
            if (s.Late && (int)h.CurrentState != s.State) s.Page.Hide(false);
            AddBacking(s);
            s.Menu = new WristMenu.Menu(h);
            screens.Add(s);
            WristMenu.menus.Add(s.Menu);
            PlaceTab(s, true);
            Debug.Log($"[Recomp] wrist: {PathOf(h.transform)} has the RETUBED tab (state {s.State}{(s.Late ? ", built late" : "")}). {s.Measured}");
            s.Menu.builtinOrder = 0;
            try { RecompWristSections.Add(s.Menu); }
            catch (Exception e) { Debug.Log("[Recomp] wrist: RETUBED's sections could not be added: " + e.GetType().Name + ": " + e.Message); Debug.LogException(e); }
            finally { s.Menu.builtinOrder = -1; }
            WristMenu.Raise(s.Menu);
            Relayout(s);
            s.Dirty = false;
            return s;
        }

        // ------------------------------------------------------------------------------------------ the tab's place

        static WristBox BoxIn(RectTransform r, RectTransform space)
        {
            var c = new Vector3[4];
            r.GetWorldCorners(c);
            float x0 = float.MaxValue, y0 = float.MaxValue, x1 = float.MinValue, y1 = float.MinValue;
            foreach (var w in c)
            {
                var p = space.InverseTransformPoint(w);
                x0 = Math.Min(x0, p.x); y0 = Math.Min(y0, p.y); x1 = Math.Max(x1, p.x); y1 = Math.Max(y1, p.y);
            }
            return new WristBox(x0, y0, x1 - x0, y1 - y0);
        }

        static bool Under(Transform t, Transform root) => t != null && root != null && (t == root || t.IsChildOf(root));

        static bool WouldShow(Transform t, Transform root)
        {
            for (; t != null; t = t.parent)
            {
                if (!t.gameObject.activeSelf) return false;
                if (t == root) return true;
            }
            return true;
        }

        /// <summary>what the tab must not cover: every other tab and its bar, and every picture and text of the menu that would show, outside the pages</summary>
        static List<WristBox> Obstacles(Screen s, RectTransform space, List<string> names)
        {
            var list = new List<WristBox>();
            var rowBox = BoxIn(s.GameRow, space);
            foreach (var b in TabsOf(s.Handler))
            {
                if (b == null || b.gameObject == s.Tab) continue;
                list.Add(BoxIn((RectTransform)b.transform, space));
                names?.Add("tab " + TextOf(b));
                var bar = b.transform.parent as RectTransform;
                if (bar != null && bar != s.GameRow && bar != s.Row && bar != space)
                {
                    list.Add(BoxIn(bar, space));
                    names?.Add("bar " + bar.name);
                }
            }
            foreach (var g in s.Handler.GetComponentsInChildren<Graphic>(true))
            {
                if (g == null || !g.enabled || !WouldShow(g.transform, s.Handler.transform)) continue;
                if (Under(g.transform, s.GameRow) || (s.Row != null && Under(g.transform, s.Row))) continue;
                if (g.GetComponentInParent<WristMenuPage>(true) != null) continue;
                var box = BoxIn(g.rectTransform, space);
                if (box.W <= 0.1f || box.H <= 0.1f || WristTabSlot.Decoration(box, rowBox, g.color.a)) continue;
                list.Add(box);
                names?.Add(g.name);
            }
            return list;
        }

        /// <summary>
        /// puts the tab beside the game's tab row, at the row's height and a game tab's size, in the first free slot to the
        /// left, then to the right, within the menu. No free slot: no tab and one line
        /// </summary>
        public static void PlaceTab(Screen s, bool first)
        {
            if (s.Tab == null || s.GameRow == null || s.Row == null) return;
            var space = s.GameRow.parent as RectTransform;
            if (space == null) return;
            if (s.GameRow.GetComponent<LayoutGroup>() != null && s.GameRow.gameObject.activeInHierarchy) LayoutRebuilder.ForceRebuildLayoutImmediate(s.GameRow);
            var row = BoxIn(s.GameRow, space);
            var group = s.GameRow.GetComponent<HorizontalOrVerticalLayoutGroup>();
            float gap = group != null ? Math.Max(0.5f, group.spacing) : 1f;
            var gameBoxes = new List<WristBox>();
            foreach (var b in TabsOf(s.Handler))
                if (b != null && b.transform.parent == s.GameRow && StateOf(b) < GameStates)
                    gameBoxes.Add(BoxIn((RectTransform)b.transform, space));
            s.RowSignature = Signature(s);
            if (!WristTabSlot.LaidOut(gameBoxes))
            {
                s.Pending = true;
                if (s.Tab.activeSelf) s.Tab.SetActive(false);
                if (first) s.Measured = $"game tab row {s.GameRow.name} {row} not laid out yet at the build";
                return;
            }
            bool wasPending = s.Pending;
            s.Pending = false;
            float tabH = 0f, tabY = float.MaxValue;
            foreach (var tb in gameBoxes) { tabH = Math.Max(tabH, tb.H); tabY = Math.Min(tabY, tb.Y); }
            float padding = group != null ? group.padding.left + group.padding.right : 0f;
            float w = WristTabSlot.NaturalWidth(row.W, Math.Max(1, gameBoxes.Count), group != null ? group.spacing : 0f, padding);
            float hgt = tabH > 0.1f ? tabH : row.H;
            float y = tabY < float.MaxValue ? tabY : row.Y;
            var menu = BoxIn((RectTransform)s.Handler.transform, space);
            var names = new List<string>();
            var obstacles = Obstacles(s, space, names);
            var sb = new StringBuilder();
            sb.Append($"game tab row {s.GameRow.name} {row} ({gameBoxes.Count} game tabs, spacing {gap:F1}), menu {menu.X:F1} to {menu.X + menu.W:F1}, RETUBED {w:F1} x {hgt:F1} at y {y:F1}");
            if (WristTabSlot.Find(row, w, hgt, y, gap, menu.X, menu.X + menu.W, obstacles, out var slot, out string side, out string why))
            {
                var rrt = s.Row;
                rrt.anchorMin = rrt.anchorMax = rrt.pivot = new Vector2(0.5f, 0.5f);
                rrt.sizeDelta = new Vector2(slot.W, slot.H);
                rrt.localPosition = new Vector3(slot.X + slot.W * 0.5f, slot.Y + slot.H * 0.5f, 0f);
                rrt.localRotation = Quaternion.identity;
                rrt.localScale = Vector3.one;
                var own = (RectTransform)s.Tab.transform;
                own.anchorMin = own.anchorMax = own.pivot = new Vector2(0.5f, 0.5f);
                own.sizeDelta = new Vector2(slot.W, slot.H);
                own.localPosition = Vector3.zero;
                own.localRotation = Quaternion.identity;
                own.localScale = Vector3.one;
                s.Band = side;
                s.TabLeftOut = null;
                sb.Append($", RETUBED to the {side} of the row at {slot}");
                if (!s.Tab.activeSelf && s.Shown.Count > 0) s.Tab.SetActive(true);
            }
            else
            {
                s.TabLeftOut = why;
                s.Tab.SetActive(false);
                sb.Append(", no room: " + why);
                Debug.Log("[Recomp] wrist: the RETUBED tab is left out of a wrist menu: " + why + ". RETUBED's settings stay on the VendO.");
            }
            if (first || wasPending) s.Measured = sb.ToString();
            if (!first) Debug.Log("[Recomp] wrist: the RETUBED tab placed again. " + sb);
            if (wasPending) Relayout(s);
        }

        public static string Signature(Screen s)
        {
            var space = s.GameRow != null ? s.GameRow.parent as RectTransform : null;
            if (space == null) return "";
            var sb = new StringBuilder();
            foreach (var b in TabsOf(s.Handler))
                if (b != null && b.transform.parent == s.GameRow && StateOf(b) < GameStates)
                    sb.Append(BoxIn((RectTransform)b.transform, space)).Append(';');
            return sb.ToString();
        }

        /// <summary>the tab's backing: outside the game's row it stands over the world, so it gets a plate of its own (a copy of the row's picture)</summary>
        static void AddBacking(Screen s)
        {
            Image bar = s.GameRow.GetComponent<Image>();
            for (var t = s.GameRow.parent; bar == null && t != null && t != s.Handler.transform; t = t.parent) bar = t.GetComponent<Image>();
            var rt = NewRect("RETUBED_Backing", s.Tab.transform);
            rt.SetAsFirstSibling();
            Stretch(rt, 0f);
            var img = rt.gameObject.AddComponent<Image>();
            if (bar != null)
            {
                img.sprite = bar.sprite;
                img.type = bar.type;
                img.color = bar.color;
                img.pixelsPerUnitMultiplier = bar.pixelsPerUnitMultiplier;
            }
            else img.color = new Color(0f, 0f, 0f, 0.75f);
            img.raycastTarget = false;
        }

        static bool Overlapped(Screen s)
        {
            if (s.Tab == null || !s.Tab.activeInHierarchy || s.GameRow == null) return false;
            var space = s.GameRow.parent as RectTransform;
            if (space == null) return false;
            var own = BoxIn((RectTransform)s.Tab.transform, space);
            foreach (var b in TabsOf(s.Handler))
                if (b != null && b.gameObject != s.Tab && b.gameObject.activeInHierarchy && own.Overlaps(BoxIn((RectTransform)b.transform, space))) return true;
            return false;
        }

        /// <summary>where the RETUBED tab sits against the game's row, for the probes: "left" or "right", or null</summary>
        public static string Side(Screen s) => s.TabLeftOut == null && !s.Pending ? s.Band : null;

        // ------------------------------------------------------------------------------------------ the list

        /// <summary>the list's entries in order: RETUBED's sections, the mods' buttons, the mods' pages (alphabetical)</summary>
        public static List<object> Entries(Screen s)
        {
            var own = new List<WristMenu.Page>();
            var mods = new List<WristMenu.Page>();
            foreach (var p in s.Menu.pages)
            {
                if (!p.IsShown()) continue;
                if (p.Order != int.MaxValue) own.Add(p);
                else if (p.rows.Count > 0) mods.Add(p);
            }
            own.Sort((a, b) => a.Order.CompareTo(b.Order));
            mods.Sort((a, b) =>
            {
                int c = string.Compare(a.Title, b.Title, StringComparison.OrdinalIgnoreCase);
                return c != 0 ? c : string.CompareOrdinal(a.Key, b.Key);
            });
            var list = new List<object>(own);
            var buttons = s.Menu.buttons.FindAll(b => b.IsShown());
            buttons.Sort((a, b) =>
            {
                int c = a.Order.CompareTo(b.Order);
                if (c == 0) c = string.Compare(a.Title, b.Title, StringComparison.OrdinalIgnoreCase);
                return c != 0 ? c : string.CompareOrdinal(a.Id, b.Id);
            });
            foreach (var b in buttons) list.Add(b);
            list.AddRange(mods);
            return list;
        }

        static string ListSignature(Screen s)
        {
            var sb = new StringBuilder();
            foreach (var o in Entries(s))
                sb.Append(o is WristMenu.Page p ? "p" + p.Key : "b" + ((WristMenu.Button)o).Id + ":" + ((WristMenu.Button)o).Order).Append('|');
            return sb.ToString();
        }

        public static int ScreenCount(int n) => n <= 0 ? 1 : (n + PerScreen - 1) / PerScreen;

        public static int ScreenOfEntry(int i) => i < 0 ? 0 : i / PerScreen;

        public static string ScreenText(int screen, int count) =>
            (screen + 1).ToString(CultureInfo.InvariantCulture) + "/" + count.ToString(CultureInfo.InvariantCulture);

        /// <summary>shows the list's current screen, the tab when something is on it, and the page shown</summary>
        public static void Relayout(Screen s)
        {
            if (s.Handler == null || s.Page == null) return;
            var entries = Entries(s);
            // pages and buttons gone from the menu lose their objects
            foreach (var p in new List<WristMenu.Page>(s.Views.Keys))
                if (p.Removed)
                {
                    var v = s.Views[p];
                    if (s.Current == v) s.Current = null;
                    if (v.Entry != null) UnityEngine.Object.Destroy(v.Entry.gameObject);
                    if (v.Root != null) UnityEngine.Object.Destroy(v.Root);
                    s.Views.Remove(p);
                }
            foreach (var b in new List<WristMenu.Button>(s.Buttons.Keys))
                if (b.Removed)
                {
                    if (s.Buttons[b] != null) UnityEngine.Object.Destroy(s.Buttons[b].gameObject);
                    s.Buttons.Remove(b);
                }
            foreach (var o in entries)
            {
                if (o is WristMenu.Button b && !s.Buttons.ContainsKey(b))
                {
                    var btn = b;
                    s.Buttons[b] = CopyButton(s, s.List.transform, EntryPrefix + b.Id, b.Title, () => btn.Press());
                }
                else if (o is WristMenu.Page p && !s.Views.ContainsKey(p)) AddView(s, p);
            }
            s.Shown.Clear();
            s.Shown.AddRange(entries);
            s.ListSignature = ListSignature(s);
            int count = ScreenCount(entries.Count);
            s.ListScreen = Math.Max(0, Math.Min(s.ListScreen, count - 1));
            int first = s.ListScreen * PerScreen, last = Math.Min(entries.Count, first + PerScreen);
            var on = new HashSet<Component>();
            for (int i = 0; i < entries.Count; i++)
            {
                var c = EntryOf(s, entries[i]);
                if (c == null) continue;
                c.transform.SetSiblingIndex(i);
                if (i >= first && i < last) on.Add(c);
            }
            foreach (var kv in s.Buttons) if (kv.Value != null) kv.Value.gameObject.SetActive(on.Contains(kv.Value));
            foreach (var v in s.Views.Values) if (v.Entry != null) v.Entry.gameObject.SetActive(on.Contains(v.Entry));
            s.ListControls.SetAsLastSibling();
            s.ListControls.gameObject.SetActive(count > 1);
            s.ListCounter.text = ScreenText(s.ListScreen, count);
            if (count > 1) SyncCounter(s.ListCounter, s.ListPrev);
            Dim(s.ListPrev, s.ListScreen > 0);
            Dim(s.ListNext, s.ListScreen < count - 1);
            if (s.Current != null && !entries.Contains(s.Current.Page)) s.Current = null;
            s.List.SetActive(s.Current == null);
            foreach (var v in s.Views.Values) if (v.Root != null) v.Root.SetActive(v == s.Current);
            if (s.Current != null) ShowRows(s, s.Current);
            bool tab = entries.Count > 0 && s.TabLeftOut == null && !s.Pending;
            if (s.Tab != null && s.Tab.activeSelf != tab)
            {
                s.Tab.SetActive(tab);
                if (!tab && (int)s.Handler.CurrentState == s.State) s.Handler.CurrentState = State.Scene;
            }
        }

        static Component EntryOf(Screen s, object o)
        {
            if (o is WristMenu.Button b) return s.Buttons.TryGetValue(b, out var c) ? c : null;
            if (o is WristMenu.Page p) return s.Views.TryGetValue(p, out var v) ? v.Entry : null;
            return null;
        }

        /// <summary>opens a page as its entry does (WristMenu.Menu.PortShowPage): false when its entry is not on the list now</summary>
        static bool ShowPage(WristMenu.Page page)
        {
            var s = ScreenOf(page.Menu);
            if (s == null || s.Page == null) return false;
            var entries = Entries(s);
            if (!entries.Contains(page)) return false;
            if (!s.Views.ContainsKey(page)) Relayout(s);
            if (!s.Views.TryGetValue(page, out var v)) return false;
            s.ListScreen = ScreenOfEntry(entries.IndexOf(page));
            Show(s, v);
            return true;
        }

        /// <summary>shows a page's rows (null: the list)</summary>
        public static void Show(Screen s, View v)
        {
            s.Current = v;
            if (v != null) v.Screen = 0;
            Relayout(s);
        }

        // ------------------------------------------------------------------------------------------ pages

        /// <summary>the width the entry's text has: the list is as wide as the content, the text keeps its own insets</summary>
        static float TextRoom(Screen s, TMP_Text t)
        {
            var rt = t.rectTransform;
            float buttonW = s.Content.rect.width;
            var button = (RectTransform)s.ButtonTemplate.transform;
            float w = Mathf.Approximately(rt.anchorMin.x, 0f) && Mathf.Approximately(rt.anchorMax.x, 1f) && rt.parent == button
                ? buttonW + rt.sizeDelta.x : Math.Min(rt.rect.width, buttonW);
            return w - t.margin.x - t.margin.z;
        }

        /// <summary>the text at the label's own size (its largest when it sizes itself) on one line in the room it has</summary>
        public static bool FitsOneLine(TMP_Text t, string text, float room, out float width)
        {
            bool auto = t.enableAutoSizing;
            float size = t.fontSize;
            if (auto) { t.enableAutoSizing = false; t.fontSize = t.fontSizeMax; }
            width = t.GetPreferredValues(text, float.PositiveInfinity, float.PositiveInfinity).x;
            if (auto) { t.fontSize = size; t.enableAutoSizing = true; }
            return width <= room + 0.01f;
        }

        static void AddView(Screen s, WristMenu.Page page)
        {
            var v = new View { Page = page };
            var root = NewRect("RETUBED_Page " + page.Key, s.Content);
            Stretch(root, 0f);
            Column(root);
            v.Root = root.gameObject;
            v.Root.SetActive(false);
            v.Entry = CopyButton(s, s.List.transform, EntryPrefix + page.Key, page.Title, () => Show(s, v));
            // a shorter title when the long one does not fit its entry (measured, at the entry's own text size)
            var et = v.Entry.GetComponentInChildren<TMP_Text>(true);
            if (et != null && page.ShortTitle != null)
            {
                float room = TextRoom(s, et);
                bool fits = FitsOneLine(et, page.Title, room, out float wLong);
                Debug.Log($"[Recomp] wrist: entry \"{page.Title}\" is {wLong:F1} wide in {room:F1}{(fits ? "" : ", too wide: \"" + page.ShortTitle + "\" instead")}");
                if (!fits) { page.Title = page.ShortTitle; et.text = page.Title; }
            }
            if (s.LabelPrefab != null)
            {
                var title = UnityEngine.Object.Instantiate(s.LabelPrefab, root, false);
                title.name = "RETUBED_Title";
                v.TitleRect = title.transform as RectTransform;
                v.Title = title.GetComponentInChildren<TMP_Text>(true);
                if (v.Title != null) v.Title.text = page.Title;
            }
            v.Controls = Controls(s, root, out v.BackButton, out v.PrevButton, out v.Counter, out v.NextButton, true,
                                  () => Show(s, null), () => { v.Screen--; ShowRows(s, v); }, () => { v.Screen++; ShowRows(s, v); });
            v.Root.AddComponent<RecompWristPageWatch>().Init(s, v);
            s.Views[page] = v;
        }

        /// <summary>the rows a mod added since the page was last shown get their fields</summary>
        static void EnsureRows(Screen s, View v)
        {
            for (int i = v.Rows.Count; i < v.Page.rows.Count; i++)
            {
                RecompWristRow w = null;
                try { w = RecompWristRow.Build(s, v, v.Page.rows[i]); }
                catch (Exception e) { WristMenu.Warn("row-build:" + v.Page.Key + ":" + i, $"building the wrist row \"{v.Page.rows[i].Label}\" of \"{v.Page.Title}\"", e); }
                v.Rows.Add(w);
            }
            v.Controls.SetAsLastSibling();
        }

        static float RowRoom(Screen s, View v)
        {
            float room = s.Content.rect.height;
            if (v.TitleRect != null) room -= v.TitleRect.rect.height + Spacing;
            room -= ((RectTransform)v.Controls).rect.height + Spacing;
            return room;
        }

        static string ShownSignature(View v)
        {
            var sb = new StringBuilder(v.Page.rows.Count + 1);
            sb.Append(v.Page.rows.Count).Append(':');
            foreach (var r in v.Page.rows) sb.Append(r.IsShown() ? '1' : '0');
            return sb.ToString();
        }

        /// <summary>
        /// the screens of a page's rows: the index of each screen's first row. Rows go on a screen while they fit the room; a
        /// hidden row takes no room and starts no screen; a row marked for its own screen starts one
        /// </summary>
        public static List<int> RowScreens(IList<float> heights, IList<bool> shown, IList<bool> breaks, float room, float spacing)
        {
            var starts = new List<int>();
            float used = 0f;
            int onScreen = 0;
            for (int i = 0; i < heights.Count; i++)
            {
                if (!shown[i]) continue;
                float h = Math.Max(0f, heights[i]);
                float need = onScreen == 0 ? h : used + spacing + h;
                if (starts.Count == 0) { starts.Add(i); used = h; onScreen = 1; continue; }
                if (onScreen > 0 && (need > room + 0.01f || breaks[i])) { starts.Add(i); used = h; onScreen = 1; continue; }
                used = need;
                onScreen++;
            }
            if (starts.Count == 0) starts.Add(0);
            return starts;
        }

        /// <summary>a page's current screen of rows, and its controls</summary>
        public static void ShowRows(Screen s, View v)
        {
            EnsureRows(s, v);
            var heights = new List<float>();
            var shown = new List<bool>();
            var breaks = new List<bool>();
            for (int i = 0; i < v.Rows.Count; i++)
            {
                var r = v.Rows[i];
                heights.Add(r != null ? ((RectTransform)r.transform).rect.height : 0f);
                bool on = r != null && v.Page.rows[i].IsShown();
                shown.Add(on);
                breaks.Add(v.Page.rows[i].breakBefore);
                if (r != null) r.ShownNow = on;
            }
            v.ShownSignature = ShownSignature(v);
            var starts = RowScreens(heights, shown, breaks, RowRoom(s, v), Spacing);
            v.ScreenCount = starts.Count;
            v.Screen = Math.Max(0, Math.Min(v.Screen, starts.Count - 1));
            int from = starts[v.Screen], to = v.Screen + 1 < starts.Count ? starts[v.Screen + 1] : v.Rows.Count;
            for (int i = 0; i < v.Rows.Count; i++)
                if (v.Rows[i] != null)
                {
                    bool active = shown[i] && i >= from && i < to;
                    v.Rows[i].gameObject.SetActive(active);
                    if (active) v.Rows[i].Refresh();
                }
            v.Controls.SetAsLastSibling();
            bool paged = starts.Count > 1;
            v.PrevButton.gameObject.SetActive(paged);
            v.NextButton.gameObject.SetActive(paged);
            v.Counter.gameObject.SetActive(paged);
            v.Counter.text = ScreenText(v.Screen, starts.Count);
            if (paged) SyncCounter(v.Counter, v.PrevButton);
            Dim(v.PrevButton, v.Screen > 0);
            Dim(v.NextButton, v.Screen < starts.Count - 1);
        }

        /// <summary>after the player changed a row: the page shows what follows from it (rows that show or hide, values)</summary>
        public static void AfterChange(Screen s, View v)
        {
            if (s == null || v == null || s.Current != v) return;
            foreach (var r in v.Rows) if (r != null && r.gameObject.activeSelf) r.Refresh();
            if (ShownSignature(v) != v.ShownSignature) ShowRows(s, v);
        }

        // ------------------------------------------------------------------------------------------ the report

        /// <summary>the handler of the live wrist menu: the one of an active manager's open menu, else any shown one</summary>
        public static Handler LiveHandler()
        {
            Handler any = null;
            foreach (var m in UnityEngine.Object.FindObjectsByType<WristMenuManager>(FindObjectsInactive.Exclude, FindObjectsSortMode.InstanceID))
            {
                if (m == null) continue;
                var open = ManagerOpen.GetValue(m) as GameObject;
                var h = open != null ? open.GetComponentInChildren<Handler>(true) : null;
                if (h != null) return h;
            }
            foreach (var h in UnityEngine.Object.FindObjectsByType<Handler>(FindObjectsInactive.Include, FindObjectsSortMode.InstanceID))
                if (h != null && h.gameObject.scene.IsValid() && (any == null || h.isActiveAndEnabled)) any = h;
            return any;
        }

        public static WristMenuManager ManagerOf(Handler h)
        {
            foreach (var m in UnityEngine.Object.FindObjectsByType<WristMenuManager>(FindObjectsInactive.Include, FindObjectsSortMode.InstanceID))
            {
                var open = ManagerOpen.GetValue(m) as GameObject;
                if (open != null && h != null && h.transform.IsChildOf(open.transform)) return m;
            }
            return null;
        }

        /// <summary>one line a menu: its tabs, RETUBED's state, the tab's place, the list</summary>
        public static string Report()
        {
            var sb = new StringBuilder();
            sb.Append($"yield {YieldReason ?? "none"}, {screens.Count} menu(s) with the RETUBED tab");
            foreach (var h in UnityEngine.Object.FindObjectsByType<Handler>(FindObjectsInactive.Include, FindObjectsSortMode.InstanceID))
            {
                if (h == null || !h.gameObject.scene.IsValid()) continue;
                var s = ScreenOf(h);
                sb.Append($"\nhandler {PathOf(h.transform)}: active {h.isActiveAndEnabled}, state {(int)h.CurrentState}, tabs [");
                foreach (var b in TabsOf(h)) sb.Append($"'{TextOf(b)}' {StateOf(b)} {(b.gameObject.activeInHierarchy ? "shown" : "off")}; ");
                sb.Append("]");
                if (s != null) sb.Append($"\n  RETUBED: state {s.State}{(s.Late ? ", built late" : "")}, {s.Measured}, {s.Shown.Count} entries, side {Side(s) ?? "none"}");
            }
            return sb.ToString();
        }
    }

    /// <summary>a rectangle in the tab row's space (x, y the lower left corner)</summary>
    public struct WristBox
    {
        public float X, Y, W, H;

        public WristBox(float x, float y, float w, float h) { X = x; Y = y; W = w; H = h; }

        public bool Overlaps(WristBox o) => X < o.X + o.W - 0.1f && o.X < X + W - 0.1f && Y < o.Y + o.H - 0.1f && o.Y < Y + H - 0.1f;

        public override string ToString() => string.Format(CultureInfo.InvariantCulture, "({0:F1}, {1:F1}, {2:F1} x {3:F1})", X, Y, W, H);
    }

    /// <summary>where the RETUBED tab goes: beside the game's tab row, at its height and a game tab's size, never in it</summary>
    public static class WristTabSlot
    {
        /// <summary>the first free slot for a tab of w x h at height y: to the left of the row first (the design's place, left of Kit), then to the right</summary>
        public static bool Find(WristBox row, float w, float h, float y, float gap, float minX, float maxX, IList<WristBox> obstacles,
                                out WristBox slot, out string side, out string why)
        {
            slot = default(WristBox);
            side = null;
            why = null;
            if (w <= 0.1f || h <= 0.1f) { why = $"a tab of {w:F1} x {h:F1} has no size"; return false; }
            var tried = new List<string>();
            float right = row.X - gap;
            for (int guard = 0; guard < 64 && right - w >= minX - 0.1f; guard++)
            {
                var c = new WristBox(right - w, y, w, h);
                if (!Hit(c, obstacles, out var hit)) { slot = c; side = "left"; return true; }
                tried.Add($"left {c} hits {hit}");
                right = Math.Min(right - 0.5f, hit.X - gap);
            }
            float x = row.X + row.W + gap;
            for (int guard = 0; guard < 64 && x + w <= maxX + 0.1f; guard++)
            {
                var c = new WristBox(x, y, w, h);
                if (!Hit(c, obstacles, out var hit)) { slot = c; side = "right"; return true; }
                tried.Add($"right {c} hits {hit}");
                x = Math.Max(x + 0.5f, hit.X + hit.W + gap);
            }
            why = $"no free slot beside the game's tab row within the menu ({minX:F1} to {maxX:F1}): " + (tried.Count > 0 ? string.Join(", ", tried.ToArray())
                : $"a tab {w:F1} wide does not fit between the row ({row.X:F1} to {row.X + row.W:F1}) and either edge");
            return false;
        }

        public static bool LaidOut(IList<WristBox> gameTabs)
        {
            if (gameTabs == null || gameTabs.Count == 0) return false;
            foreach (var t in gameTabs) if (t.W <= 0.1f || t.H <= 0.1f) return false;
            return true;
        }

        static bool Hit(WristBox c, IList<WristBox> obstacles, out WristBox hit)
        {
            hit = default(WristBox);
            if (obstacles == null) return false;
            foreach (var o in obstacles)
                if (c.Overlaps(o)) { hit = o; return true; }
            return false;
        }

        /// <summary>a plate or shadow at least as large as the whole tab row, or a picture nearly see-through, is decoration</summary>
        public static bool Decoration(WristBox picture, WristBox row, float alpha) =>
            (picture.W >= row.W - 0.1f && picture.H >= row.H - 0.1f) || alpha < 0.2f;

        public static float NaturalWidth(float rowWidth, int tabs, float spacing, float padding) =>
            tabs <= 0 ? rowWidth : Math.Max(0f, (rowWidth - padding - spacing * (tabs - 1)) / tabs);
    }

    /// <summary>the host object: finds the scenes' wrist menus and keeps RETUBED's pages</summary>
    public sealed class RecompWristHost : MonoBehaviour
    {
        readonly List<int> scanAt = new List<int>();
        float nextSlow;

        void OnEnable()
        {
            SceneManager.sceneLoaded += Loaded;
            Schedule();
        }

        void OnDisable() => SceneManager.sceneLoaded -= Loaded;

        void Loaded(Scene scene, LoadSceneMode mode) => Schedule();

        // a scene's rig may be made a few frames after the load: looked for again a few times
        void Schedule()
        {
            int f = Time.frameCount;
            foreach (int d in new[] { 0, 1, 5, 30, 120 }) scanAt.Add(f + d);
        }

        void Update()
        {
            bool scan = false;
            for (int i = scanAt.Count - 1; i >= 0; i--)
                if (Time.frameCount >= scanAt[i]) { scanAt.RemoveAt(i); scan = true; }
            if (Time.unscaledTime >= nextSlow) { nextSlow = Time.unscaledTime + 5f; scan = true; }
            try
            {
                if (scan) RecompWrist.Scan();
                RecompWrist.Tick();
            }
            catch (Exception e) { WristMenu.Warn("host", "the RETUBED wrist host", e); }
        }
    }

    /// <summary>on a page's root: leaving the page (Back, another tab, the menu closed) closes what the page opened</summary>
    public sealed class RecompWristPageWatch : MonoBehaviour
    {
        RecompWrist.Screen screen;
        RecompWrist.View view;

        public void Init(RecompWrist.Screen s, RecompWrist.View v) { screen = s; view = v; }

        void OnDisable()
        {
            if (screen != null && view != null) RecompWristSections.PageLeft(screen, view);
        }
    }
}
