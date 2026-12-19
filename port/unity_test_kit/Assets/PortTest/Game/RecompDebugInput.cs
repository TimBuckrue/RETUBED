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
    //   head 2.85 m above the floor for 3 s: ...                  (once: under 0.4 m or over 2.3 m, the floor height
    //                                                              from the VR runtime is probably wrong)
    // At most 10 of these lines a second; the rest are counted in the heartbeat.
    // HB: "; controllers: left tracked at (-0.21, -0.38, 0.33), right none; pointing: left -, right Button 'Slot 1'
    //      "New game"; presses: trigger L 0 R 1, grip L 0 R 0, menu presses 1, menu clicks 1; menu 'Canvas' (5 controls)
    //      3.4 m away, 12 deg right, 25 deg below the view (4 menus)"
    //   - "at (x, y, z)": where the controller is from the head, in meters: x to the head's right, y up, z ahead of it
    //     (the head's facing, level). A controller held in front of the chest reads about (0.2, -0.4, 0.3).
    //   - "menu": only where there is no game mode (the start screen and the other menu scenes): the world-space menu
    //     with the most controls on it, and where its middle is from where the player looks. "behind" over 90 degrees.
    // Self-test: RecompDebugLogCheck (selftest.py's "debuglog" probe) with a made-up controller and a made-up button.
    public static class RecompDebugInput
    {
        public struct Sample
        {
            public bool Present, Tracked, Trigger, Grip;
            public string Name;
            public InputTrackingState State;
            public bool HasOffset;           // Offset is known (the controller's and the head's positions were both read)
            public Vector3 Offset;           // from the head: x right, y up, z ahead, meters, in the head's level facing
        }

        /// <summary>Test seam: a hand's controller instead of the runtime's (0 left, 1 right); null = the runtime's.</summary>
        public static Func<int, Sample> TestSource;

        /// <summary>Test seam: count the scene as a menu scene (true) whatever its game mode; null = the scene's own.</summary>
        public static bool? TestMenuScene;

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
                try { HeadHeight(now); } catch (Exception) { }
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
            // where it is from the head (both in the tracking space)
            var hd = InputDevices.GetDeviceAtXRNode(XRNode.Head);
            if (hd.isValid && dev.TryGetFeatureValue(CommonUsages.devicePosition, out Vector3 at)
                && (hd.TryGetFeatureValue(CommonUsages.centerEyePosition, out Vector3 eye) || hd.TryGetFeatureValue(CommonUsages.devicePosition, out eye))
                && (hd.TryGetFeatureValue(CommonUsages.centerEyeRotation, out Quaternion facing) || hd.TryGetFeatureValue(CommonUsages.deviceRotation, out facing)))
            {
                Vector3 fwd = facing * Vector3.forward;
                fwd.y = 0f;
                if (fwd.sqrMagnitude > 1e-6f)
                {
                    s.Offset = Quaternion.Inverse(Quaternion.LookRotation(fwd.normalized, Vector3.up)) * (at - eye);
                    s.HasOffset = true;
                }
            }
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

        // ------------------------------------------------------------------------------------------------ the head's height
        static float heightSince = -1f;
        static bool heightSaid;

        // once: a head under 0.4 m or over 2.3 m above the play space's floor for 3 s (nobody stands or sits so)
        static void HeadHeight(float now)
        {
            if (heightSaid) return;
            var p = RecompDebugLog.PlayerNow;
            if (p == null || p.Head == null || !XRSettings.isDeviceActive) { heightSince = -1f; return; }
            float y = p.Head.localPosition.y;
            if (y > 0.4f && y < 2.3f) { heightSince = -1f; return; }
            if (Mathf.Abs(y) < 0.001f) { heightSince = -1f; return; }       // no pose yet
            if (heightSince < 0f) { heightSince = now; return; }
            if (now - heightSince < 3f) return;
            heightSaid = true;
            RecompDebugLog.Event("head " + y.ToString("0.00", CultureInfo.InvariantCulture) + " m above the floor for 3 s: a standing player is about 1.5 to 1.9 m, a seated one about 1.1 to 1.3 m. " +
                                 "The floor height from the VR runtime is probably wrong (its room or play area setup), and menus sit at the wrong height.");
        }

        // ------------------------------------------------------------------------------------------------ where the menu is
        static readonly List<UnityEngine.UI.Selectable> controls = new List<UnityEngine.UI.Selectable>();

        // the world-space menu with the most controls, and where its middle is from the view: only in menu scenes
        static void AppendMenu(StringBuilder sb)
        {
            if (!NoGameMode()) return;
            var p = RecompDebugLog.PlayerNow;
            Transform view = p != null && p.Head != null ? p.Head : (Camera.main != null ? Camera.main.transform : null);
            if (view == null) return;
            Canvas best = null;
            int bestCount = 0, menus = 0;
            foreach (var c in UnityEngine.Object.FindObjectsByType<Canvas>(FindObjectsSortMode.None))
            {
                if (c == null || !c.isActiveAndEnabled || c.renderMode != RenderMode.WorldSpace || !c.isRootCanvas) continue;
                controls.Clear();
                c.GetComponentsInChildren(false, controls);
                int n = 0;
                foreach (var x in controls) if (x != null && x.isActiveAndEnabled && x.interactable) n++;
                if (n == 0) continue;
                menus++;
                if (n > bestCount) { bestCount = n; best = c; }
            }
            controls.Clear();
            if (best == null) { sb.Append("; menu none"); return; }
            var rt = best.transform as RectTransform;
            Vector3 mid = rt != null ? rt.TransformPoint(rt.rect.center) : best.transform.position;
            Vector3 to = mid - view.position;
            float dist = to.magnitude;
            Vector3 flatTo = new Vector3(to.x, 0f, to.z), flatLook = view.forward;
            float lookPitch = Mathf.Asin(Mathf.Clamp(flatLook.y, -1f, 1f)) * Mathf.Rad2Deg;
            flatLook.y = 0f;
            float yaw = flatTo.sqrMagnitude > 1e-6f && flatLook.sqrMagnitude > 1e-6f ? Vector3.SignedAngle(flatLook, flatTo, Vector3.up) : 0f;
            float pitch = (dist > 1e-3f ? Mathf.Asin(Mathf.Clamp(to.y / dist, -1f, 1f)) * Mathf.Rad2Deg : 0f) - lookPitch;
            var ci = CultureInfo.InvariantCulture;
            sb.Append("; menu '").Append(best.name).Append("' (").Append(bestCount).Append(" controls) ")
              .Append(dist.ToString("0.0", ci)).Append(" m away, ");
            if (Mathf.Abs(yaw) > 90f) sb.Append("behind (").Append(Mathf.Abs(yaw).ToString("0", ci)).Append(" deg ").Append(yaw < 0 ? "left" : "right").Append("), ");
            else sb.Append(Mathf.Abs(yaw).ToString("0", ci)).Append(" deg ").Append(yaw < 0 ? "left" : "right").Append(", ");
            sb.Append(Mathf.Abs(pitch).ToString("0", ci)).Append(" deg ").Append(pitch < 0 ? "below" : "above").Append(" the view (").Append(menus).Append(menus == 1 ? " menu)" : " menus)");
        }

        static string StatusAt(int h)
        {
            var s = last[h];
            if (!s.Present || !s.HasOffset) return status[h];
            var ci = CultureInfo.InvariantCulture;
            return status[h] + " at (" + s.Offset.x.ToString("0.00", ci) + ", " + s.Offset.y.ToString("0.00", ci) + ", " + s.Offset.z.ToString("0.00", ci) + ")";
        }

        static bool NoGameMode()
        {
            if (TestMenuScene.HasValue) return TestMenuScene.Value;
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
            sb.Append("; controllers: left ").Append(StatusAt(0)).Append(", right ").Append(StatusAt(1));
            sb.Append("; pointing: left ");
            GameObject l = Safe("left"), r = Safe("right");
            sb.Append(l != null ? Describe(l) : "-").Append(", right ").Append(r != null ? Describe(r) : "-");
            sb.Append("; presses: trigger L ").Append(triggers[0]).Append(" R ").Append(triggers[1])
              .Append(", grip L ").Append(grips[0]).Append(" R ").Append(grips[1])
              .Append(", menu presses ").Append(menuPresses).Append(", menu clicks ").Append(menuClicks);
            if (dropped > 0) sb.Append(", ").Append(dropped).Append(" more controller and menu lines not listed");
            triggers[0] = triggers[1] = grips[0] = grips[1] = menuPresses = menuClicks = dropped = 0;
            try { AppendMenu(sb); } catch (Exception) { }
        }

        static GameObject Safe(string hand)
        {
            try { return PointedAt(hand); } catch (Exception) { return null; }
        }
    }
}
