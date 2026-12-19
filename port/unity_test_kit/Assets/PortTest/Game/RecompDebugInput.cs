using System;
using System.Collections.Generic;
using System.Globalization;
using System.Reflection;
using System.Text;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.XR;

namespace PortTest
{
    // PORT - NOT recovered code: the controllers and the menus in the Play (Debug) log (RecompDebugLog).
    //
    // Why: a player report (2026-12-18) of five sessions that all stayed on the save slot screen. The logs could not say
    // whether a controller was there, whether it was tracked, whether the trigger was ever pressed, or whether a press
    // reached a menu. These lines say it.
    //
    // Runs only inside RecompDebugLog (so only with -recomp-debug): Tick every frame, AppendHeartbeat once a second.
    // It reads and listens, nothing else: the XR controllers through UnityEngine.XR.InputDevices, and the UI input
    // module's own public events (the XR Interaction Toolkit's UIInputModule: pointerEnter, pointerDown, pointerClick),
    // found by name, so this assembly needs no reference to the toolkit. Every handler is in a try/catch.
    //
    // EV lines:
    //   left controller: connected: 'Oculus Touch Controller OpenXR', tracked
    //   left controller: tracking lost after 12.3 s          (not tracked, or only its position or only its rotation)
    //   left controller: tracked again after 0.4 s
    //   left controller: gone (was 'Oculus Touch Controller OpenXR')
    //   menu input: watching XRUIInputModule on 'EventSystem'     (once per module; or: has no pointer events to watch)
    //   menu press: Button 'Slot 1' "New game" (right hand)       (the trigger went down on a menu item; "desktop
    //                                                              pointer" when it was the mouse)
    //   menu click: Button 'Slot 1' "New game" (right hand)       (and came up on it: the item was chosen)
    //   right trigger pressed, pointing at Button 'Slot 1' "New game"
    //   right trigger pressed, pointing at no menu item           (only where there is no game mode: the start screen)
    // At most 10 of these lines a second; the rest are counted in the heartbeat.
    // HB: "; controllers: left tracked, right none; pointing: left -, right Button 'Slot 1' "New game"; presses: trigger
    //      L 0 R 1, grip L 0 R 0, menu presses 1, menu clicks 1"
    // Self-test: RecompDebugLogCheck (selftest.py's "debuglog" probe) with a made-up controller and a made-up button.
    public static class RecompDebugInput
    {
        public struct Sample
        {
            public bool Present, Tracked, Trigger, Grip;
            public string Name;
            public InputTrackingState State;
        }

        /// <summary>Test seam: a hand's controller instead of the runtime's (0 left, 1 right); null = the runtime's.</summary>
        public static Func<int, Sample> TestSource;

        const int MaxLines = 10;
        const InputTrackingState Pose = InputTrackingState.Position | InputTrackingState.Rotation;
        static readonly string[] Hand = { "left", "right" };
        static readonly InputDeviceCharacteristics[] Side = { InputDeviceCharacteristics.Left, InputDeviceCharacteristics.Right };

        static readonly Sample[] last = new Sample[2];
        static readonly string[] status = { "none", "none" };
        static readonly float[] since = new float[2];
        static readonly InputDevice[] device = new InputDevice[2];
        static readonly List<InputDevice> found = new List<InputDevice>();
        static float nextLook, secondStart;
        static int lines, dropped, menuPresses, menuClicks;
        static readonly int[] triggers = new int[2], grips = new int[2];

        // the menus
        static object watched;                         // the UI input module whose events are listened to
        static int refusedModule;                      // the instance id of a module without those events (said once)
        static Type tmpText;
        static bool tmpLooked;
        static readonly Dictionary<int, PointerEventData> pointers = new Dictionary<int, PointerEventData>();
        static readonly Dictionary<int, string> pointerHand = new Dictionary<int, string>();
        static readonly Action<GameObject, PointerEventData> onEnter = OnEnter, onDown = OnDown, onClick = OnClick;

        // ------------------------------------------------------------------------------------------------ every frame
        internal static void Tick()
        {
            float now = Time.unscaledTime;
            if (now - secondStart >= 1f) { secondStart = now; lines = 0; }
            bool look = now >= nextLook;
            if (look)
            {
                nextLook = now + 0.5f;
                try { WatchMenus(); } catch (Exception) { }
            }
            for (int h = 0; h < 2; h++)
            {
                Sample s;
                try { s = TestSource != null ? TestSource(h) : Read(h, look); }
                catch (Exception) { continue; }
                Controller(h, s, now);
            }
        }

        static Sample Read(int h, bool look)
        {
            if (look && !device[h].isValid)
            {
                found.Clear();
                InputDevices.GetDevicesWithCharacteristics(InputDeviceCharacteristics.Controller | Side[h], found);
                foreach (var d in found) if (d.isValid) { device[h] = d; break; }
            }
            var dev = device[h];
            var s = new Sample();
            if (!dev.isValid) return s;
            s.Present = true;
            s.Name = dev.name;
            if (!dev.TryGetFeatureValue(CommonUsages.isTracked, out s.Tracked)) s.Tracked = false;
            if (!dev.TryGetFeatureValue(CommonUsages.trackingState, out s.State)) s.State = InputTrackingState.None;
            if (!dev.TryGetFeatureValue(CommonUsages.triggerButton, out s.Trigger)) s.Trigger = false;
            if (!dev.TryGetFeatureValue(CommonUsages.gripButton, out s.Grip)) s.Grip = false;
            return s;
        }

        static string Status(Sample s)
        {
            if (!s.Present) return "none";
            if (!s.Tracked) return "not tracked";
            if ((s.State & Pose) == Pose) return "tracked";
            if ((s.State & InputTrackingState.Rotation) != 0) return "rotation only";
            if ((s.State & InputTrackingState.Position) != 0) return "position only";
            return "not tracked";
        }

        static void Controller(int h, Sample s, float now)
        {
            var was = last[h];
            string st = Status(s), before = status[h];
            if (st != before)
            {
                float held = now - since[h];
                string secs = held.ToString("0.0", CultureInfo.InvariantCulture);
                if (!was.Present) State(Hand[h] + " controller: connected: '" + s.Name + "', " + st);
                else if (!s.Present) State(Hand[h] + " controller: gone (was '" + was.Name + "')");
                else if (before == "tracked") State(Hand[h] + " controller: tracking lost after " + secs + " s" + (st != "not tracked" ? " (" + st + ")" : ""));
                else if (st == "tracked") State(Hand[h] + " controller: tracked again after " + secs + " s");
                else State(Hand[h] + " controller: " + st + " (was " + before + ")");
                status[h] = st;
                since[h] = now;
            }
            if (s.Present && s.Trigger && !(was.Present && was.Trigger))
            {
                triggers[h]++;
                GameObject over = PointedAt(Hand[h]);
                if (over != null || NoGameMode())
                    Press(Hand[h] + " trigger pressed, pointing at " + (over != null ? Describe(over) : "no menu item"));
            }
            if (s.Present && s.Grip && !(was.Present && was.Grip)) grips[h]++;
            last[h] = s;
        }

        static bool NoGameMode()
        {
            string m = RecompDebugLog.Mode;
            return string.IsNullOrEmpty(m) || m == "-" || m.StartsWith("none", StringComparison.Ordinal) || m.StartsWith("no ", StringComparison.Ordinal);
        }

        // a controller's state: also among the last events a stall report lists
        static void State(string text)
        {
            if (lines++ < MaxLines) RecompDebugLog.Event(text); else dropped++;
        }

        // a press: an EV line, not kept among the last events (a stall report has better use for those)
        static void Press(string text)
        {
            if (lines++ < MaxLines) RecompDebugLog.Line("EV", text); else dropped++;
        }

        // ------------------------------------------------------------------------------------------------ the menus
        static void WatchMenus()
        {
            var es = EventSystem.current;
            var module = es != null ? es.currentInputModule : null;
            if (module == null || ReferenceEquals(module, watched) || module.GetInstanceID() == refusedModule) return;
            Type t = module.GetType();
            const BindingFlags f = BindingFlags.Public | BindingFlags.Instance;
            EventInfo enter = t.GetEvent("pointerEnter", f), down = t.GetEvent("pointerDown", f), click = t.GetEvent("pointerClick", f);
            Type want = typeof(Action<GameObject, PointerEventData>);
            if (enter == null || down == null || click == null || enter.EventHandlerType != want || down.EventHandlerType != want || click.EventHandlerType != want)
            {
                refusedModule = module.GetInstanceID();
                RecompDebugLog.Event("menu input: the UI module " + t.Name + " on '" + module.name + "' has no pointer events to watch: menu presses are not listed");
                return;
            }
            enter.AddEventHandler(module, onEnter);
            down.AddEventHandler(module, onDown);
            click.AddEventHandler(module, onClick);
            watched = module;
            pointers.Clear();
            pointerHand.Clear();
            RecompDebugLog.Event("menu input: watching " + t.Name + " on '" + module.name + "'");
        }

        static void OnEnter(GameObject go, PointerEventData d)
        {
            try { if (d != null) pointers[d.pointerId] = d; } catch (Exception) { }
        }

        static void OnDown(GameObject go, PointerEventData d)
        {
            try
            {
                menuPresses++;
                if (d != null) pointers[d.pointerId] = d;
                Press("menu press: " + Describe(go) + " (" + HandOf(d) + ")");
            }
            catch (Exception) { }
        }

        static void OnClick(GameObject go, PointerEventData d)
        {
            try
            {
                menuClicks++;
                Press("menu click: " + Describe(go) + " (" + HandOf(d) + ")");
            }
            catch (Exception) { }
        }

        /// <summary>Test seam: a press and a click on a menu item, as the UI module reports them.</summary>
        public static void TestMenuClick(GameObject go)
        {
            var d = new PointerEventData(EventSystem.current);
            OnDown(go, d);
            OnClick(go, d);
        }

        // whose pointer: the interactor behind the event (the toolkit's TrackedDeviceEventData.interactor), by the
        // names above it in the scene ("Left Controller", "Right Controller")
        static string HandOf(PointerEventData d)
        {
            if (d == null) return "pointer ?";
            if (pointerHand.TryGetValue(d.pointerId, out string known)) return known;
            string hand = "desktop pointer";                 // no interactor behind it: the mouse, or a touch
            try
            {
                var p = d.GetType().GetProperty("interactor", BindingFlags.Public | BindingFlags.Instance);
                var c = p != null ? p.GetValue(d, null) as Component : null;
                for (Transform t = c != null ? c.transform : null; t != null; t = t.parent)
                {
                    string n = t.name.ToLowerInvariant();
                    if (n.Contains("left")) { hand = "left hand"; break; }
                    if (n.Contains("right")) { hand = "right hand"; break; }
                }
                if (c != null) pointerHand[d.pointerId] = hand;      // a pointer without its interactor yet is asked again
            }
            catch (Exception) { }
            return hand;
        }

        // the menu item a hand's pointer is on now (the module's own last raycast for that pointer), or null
        static GameObject PointedAt(string hand)
        {
            string want = hand + " hand";
            foreach (var kv in pointers)
            {
                var d = kv.Value;
                if (d == null || HandOf(d) != want) continue;
                var go = d.pointerCurrentRaycast.gameObject;
                if (go != null) return go;
            }
            return null;
        }

        // Button 'Slot 1' "New game": the control the object belongs to, its name, and the text on it
        static string Describe(GameObject go)
        {
            if (go == null) return "nothing";
            try
            {
                var sel = go.GetComponentInParent<UnityEngine.UI.Selectable>();
                GameObject item = sel != null ? sel.gameObject : go;
                var sb = new StringBuilder();
                sb.Append(sel != null ? sel.GetType().Name : "item").Append(" '").Append(item.name).Append('\'');
                string label = Label(item);
                if (label.Length > 0) sb.Append(" \"").Append(label).Append('"');
                else if (item.transform.parent != null)
                {
                    // no text on it: the two names above it say where it is ("Window Mode/Image")
                    Transform up = item.transform.parent;
                    string where = up.name;
                    if (up.parent != null) where = up.parent.name + "/" + where;
                    sb.Append(" in '").Append(where).Append('\'');
                }
                return sb.ToString();
            }
            catch (Exception) { return "'" + go.name + "'"; }
        }

        static string Label(GameObject item)
        {
            string text = null;
            var ui = item.GetComponentInChildren<UnityEngine.UI.Text>();
            if (ui != null) text = ui.text;
            if (string.IsNullOrEmpty(text))
            {
                if (!tmpLooked) { tmpLooked = true; tmpText = Type.GetType("TMPro.TMP_Text, Unity.TextMeshPro"); }
                var tmp = tmpText != null ? item.GetComponentInChildren(tmpText) : null;
                if (tmp != null) text = tmpText.GetProperty("text").GetValue(tmp, null) as string;
            }
            if (string.IsNullOrEmpty(text)) return "";
            text = text.Replace('\r', ' ').Replace('\n', ' ').Replace('"', '\'').Trim();
            return text.Length > 40 ? text.Substring(0, 40) + "..." : text;
        }

        // ------------------------------------------------------------------------------------------------ once a second
        internal static void AppendHeartbeat(StringBuilder sb)
        {
            sb.Append("; controllers: left ").Append(status[0]).Append(", right ").Append(status[1]);
            sb.Append("; pointing: left ");
            GameObject l = Safe("left"), r = Safe("right");
            sb.Append(l != null ? Describe(l) : "-").Append(", right ").Append(r != null ? Describe(r) : "-");
            sb.Append("; presses: trigger L ").Append(triggers[0]).Append(" R ").Append(triggers[1])
              .Append(", grip L ").Append(grips[0]).Append(" R ").Append(grips[1])
              .Append(", menu presses ").Append(menuPresses).Append(", menu clicks ").Append(menuClicks);
            if (dropped > 0) sb.Append(", ").Append(dropped).Append(" more controller and menu lines not listed");
            triggers[0] = triggers[1] = grips[0] = grips[1] = menuPresses = menuClicks = dropped = 0;
        }

        static GameObject Safe(string hand)
        {
            try { return PointedAt(hand); } catch (Exception) { return null; }
        }
    }
}
