using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq.Expressions;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.SceneManagement;
using UnityEngine.XR;

namespace PortTest
{
    // PORT (wp-recomp) - NOT recovered code: the game's menus take input from the headset's controllers only, as on
    // Quest.
    //
    // In the running game the Hub's EventSystem works through the XR Interaction Toolkit's XRUIInputModule (the probe
    // and the log line "EventSystem ...: XRUIInputModule (the current module)" show it). Besides the XR interactors (ray,
    // poke; TrackedDeviceGraphicRaycaster), it reads the desktop devices itself every frame when no input actions are
    // assigned to it ("built-in actions as fallback"): Mouse.current as a pointer (position, buttons, scroll),
    // Gamepad.current (left stick and d-pad: navigation; south: submit; east: cancel), Joystick.current (stick and hat:
    // navigation; trigger: submit), Touchscreen.current, each behind its enable switch, all on. (Scenes that still carry
    // the Input System's own UI module have the Input System's default UI actions: mouse, gamepads, joysticks, and the
    // keyboard as well.) On Quest none of those devices exists. On PC they do, and while the game's window has the
    // desktop focus (the Input System switches desktop devices off in the background) the mouse is a second pointer on
    // every menu: its position on the game window is turned into a ray through the headset's camera (the canvas's
    // event camera), and every VendOS canvas has a GraphicRaycaster that answers it. A click into the game window
    // presses whatever menu control lies along that ray, and a drag goes on for as long as the button is seen down.
    //
    // A player's report (RETUBED 0.2.10, PlayStation VR2: "the toggles start freaking out when the game is my active
    // window; it goes away when I click it"): in two sessions the Window Mode setting changed by itself the moment the
    // game window got the desktop focus, then flipped between Windowed and Borderless Windowed (and Full Screen) about
    // ten times a second for up to 13 seconds. Each change resizes the window, which moves the same mouse position to
    // another point of the window, so a mouse button the game still saw pressed dragged the Window Mode slider to another
    // option, and so on. A new click (pressed and released) ends the drag.
    //
    // Navigation from a stick moves a slider one way only and submit does nothing on a slider, so neither explains the
    // Windowed / Borderless alternation; a mouse drag whose screen point the window's own resizing keeps moving does.
    //
    // So, while a headset is in use (XRSettings.isDeviceActive): the XRUIInputModule has its mouse, touch, gamepad, and
    // joystick input off (checked again at every poll; a module made anew on a scene change gets the same), and what it
    // last read from them is let go (buttons up, no move); the actions assets of any UI module (the Input System's, or
    // action references on the XRUIInputModule) are limited to XR devices (InputActionAsset.devices: the tracked
    // devices). XR input (enableXRInput, the interactors, the tracked-device raycasters) is not touched. Without a
    // headset nothing is changed (and what was changed is put back).
    //   -pcvr-desktop-ui on    the desktop devices reach the menus again (as in 0.2.10)
    // Logged: the input devices the game sees (each change), each UI input module found (once), and in debug mode
    // (-recomp-debug) every change of the menu's selected control and of the current UI module.
    public sealed class RecompUiInput : MonoBehaviour
    {
        public const string Switch = "-pcvr-desktop-ui";
        public const float PollSeconds = 0.5f;

        /// <summary>False with -pcvr-desktop-ui on: the desktop devices reach the menus.</summary>
        public static bool Enabled { get; private set; } = true;

        /// <summary>Probe seam: true limits the menus to XR devices without a headset, false never limits them; null:
        /// as in play (only while a headset is in use).</summary>
        public static bool? TestOverride;

        /// <summary>True while the menus' input is limited to XR devices.</summary>
        public static bool Limited { get; private set; }

        /// <summary>How many times the limit was (re)applied to an actions asset (probe).</summary>
        public static int Applies { get; private set; }

        /// <summary>The last device list written to the log.</summary>
        public static string DeviceList { get; private set; } = "";

        static RecompUiInput instance;

        /// <summary>-pcvr-desktop-ui on (or the switch alone) lets the desktop devices in; off, anything else, or
        /// nothing: the menus take XR devices only.</summary>
        public static bool ParseSwitch(string[] args)
        {
            if (args == null) return true;
            for (int i = 0; i < args.Length; i++)
            {
                if (!string.Equals(args[i], Switch, StringComparison.OrdinalIgnoreCase)) continue;
                string v = i + 1 < args.Length ? (args[i + 1] ?? "").Trim() : "";
                if (v.Length == 0 || v.StartsWith("-")) return false;
                return !(string.Equals(v, "on", StringComparison.OrdinalIgnoreCase) || v == "1" || string.Equals(v, "true", StringComparison.OrdinalIgnoreCase));
            }
            return true;
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (instance != null) return;
            Enabled = ParseSwitch(Environment.GetCommandLineArgs());
            if (!R.Ready)
            {
                Debug.Log("[Recomp] ui input: the Input System is not there; nothing to do (" + R.Missing + ")");
                return;
            }
            var go = new GameObject("Recomp.UiInput");
            DontDestroyOnLoad(go);
            instance = go.AddComponent<RecompUiInput>();
            Debug.Log(Enabled
                ? $"[Recomp] ui input: with a headset the game's menus take its controllers only, as on Quest ({Switch} on lets the mouse, keyboard, and gamepads in)"
                : $"[Recomp] ui input: the mouse, keyboard, and gamepads reach the game's menus ({Switch} on)");
        }

        // ------------------------------------------------------------------ the Input System, by reflection (the kit does
        // not reference it)

        static class R
        {
            public static readonly Type InputSystem = T("UnityEngine.InputSystem.InputSystem, Unity.InputSystem");
            public static readonly Type InputDevice = T("UnityEngine.InputSystem.InputDevice, Unity.InputSystem");
            public static readonly Type TrackedDevice = T("UnityEngine.InputSystem.TrackedDevice, Unity.InputSystem");
            public static readonly Type ActionAsset = T("UnityEngine.InputSystem.InputActionAsset, Unity.InputSystem");
            public static readonly Type ActionReference = T("UnityEngine.InputSystem.InputActionReference, Unity.InputSystem");
            public static readonly Type InputAction = T("UnityEngine.InputSystem.InputAction, Unity.InputSystem");
            public static readonly Type ActionMap = T("UnityEngine.InputSystem.InputActionMap, Unity.InputSystem");
            public static readonly Type UiModule = T("UnityEngine.InputSystem.UI.InputSystemUIInputModule, Unity.InputSystem");
            public static readonly Type XrUiModule = T("UnityEngine.XR.Interaction.Toolkit.UI.XRUIInputModule, Unity.XR.Interaction.Toolkit");
            public static readonly PropertyInfo Devices = InputSystem?.GetProperty("devices", BindingFlags.Public | BindingFlags.Static);
            public static readonly PropertyInfo DeviceId = InputDevice?.GetProperty("deviceId", BindingFlags.Public | BindingFlags.Instance);
            public static readonly PropertyInfo DeviceEnabled = InputDevice?.GetProperty("enabled", BindingFlags.Public | BindingFlags.Instance);
            public static readonly PropertyInfo AssetDevices = ActionAsset?.GetProperty("devices");
            public static readonly PropertyInfo RefAction = ActionReference?.GetProperty("action");
            public static readonly PropertyInfo ActionMapOf = InputAction?.GetProperty("actionMap");
            public static readonly PropertyInfo MapAsset = ActionMap?.GetProperty("asset");
            public static readonly PropertyInfo ActionControls = InputAction?.GetProperty("controls");
            public static readonly PropertyInfo[] XrSwitchProps = MakeXrSwitchProps();
            static readonly Dictionary<(Type, string), PropertyInfo> propCache = new Dictionary<(Type, string), PropertyInfo>();
            static readonly Dictionary<Type, PropertyInfo[]> actionRefProps = new Dictionary<Type, PropertyInfo[]>();
            static readonly ConstructorInfo arrayCtor = MakeArrayCtor();

            public static bool Ready => InputSystem != null && InputDevice != null && TrackedDevice != null && ActionAsset != null
                                        && Devices != null && AssetDevices != null && arrayCtor != null;

            public static string Missing => $"InputSystem {InputSystem != null}, InputDevice {InputDevice != null}, TrackedDevice {TrackedDevice != null}, " +
                                            $"InputActionAsset {ActionAsset != null}, devices {Devices != null}/{AssetDevices != null}, array {arrayCtor != null}";

            static Type T(string name)
            {
                try { return Type.GetType(name, false); }
                catch (Exception) { return null; }
            }

            static ConstructorInfo MakeArrayCtor()
            {
                try
                {
                    var open = Type.GetType("UnityEngine.InputSystem.Utilities.ReadOnlyArray`1, Unity.InputSystem", false);
                    return open?.MakeGenericType(InputDevice).GetConstructor(new[] { InputDevice.MakeArrayType() });
                }
                catch (Exception) { return null; }
            }

            /// <summary>A boxed ReadOnlyArray of these devices, for InputActionAsset.devices.</summary>
            public static object DeviceArray(List<object> devices)
            {
                var a = Array.CreateInstance(InputDevice, devices.Count);
                for (int i = 0; i < devices.Count; i++) a.SetValue(devices[i], i);
                return arrayCtor.Invoke(new object[] { a });
            }

            public static void AllDevices(List<object> into)
            {
                into.Clear();
                if (Devices.GetValue(null) is IEnumerable e) foreach (var d in e) if (d != null) into.Add(d);
            }

            static PropertyInfo[] MakeXrSwitchProps()
            {
                if (XrUiModule == null) return new PropertyInfo[0];
                var props = new PropertyInfo[XrModuleSwitches.Length];
                for (int i = 0; i < XrModuleSwitches.Length; i++)
                    props[i] = XrUiModule.GetProperty(XrModuleSwitches[i], BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                return props;
            }

            public static bool HookDeviceChange(Action onChange, out Delegate handler)
            {
                handler = null;
                try
                {
                    var ev = InputSystem?.GetEvent("onDeviceChange", BindingFlags.Public | BindingFlags.Static);
                    if (ev == null || ev.EventHandlerType == null) return false;
                    var invoke = ev.EventHandlerType.GetMethod("Invoke");
                    if (invoke == null) return false;
                    var ps = invoke.GetParameters();
                    var pExps = new ParameterExpression[ps.Length];
                    for (int i = 0; i < ps.Length; i++) pExps[i] = Expression.Parameter(ps[i].ParameterType, "p" + i);
                    Expression body = Expression.Call(onChange.Target != null ? Expression.Constant(onChange.Target) : null, onChange.Method);
                    handler = Expression.Lambda(ev.EventHandlerType, body, pExps).Compile();
                    ev.AddEventHandler(null, handler);
                    return true;
                }
                catch (Exception) { handler = null; return false; }
            }

            public static void UnhookDeviceChange(Delegate handler)
            {
                if (handler == null) return;
                try { InputSystem?.GetEvent("onDeviceChange", BindingFlags.Public | BindingFlags.Static)?.RemoveEventHandler(null, handler); }
                catch (Exception) { }
            }

            public static PropertyInfo[] ActionRefProperties(Type t)
            {
                if (actionRefProps.TryGetValue(t, out var cached)) return cached;
                if (ActionReference == null) { actionRefProps[t] = new PropertyInfo[0]; return actionRefProps[t]; }
                var found = new List<PropertyInfo>();
                foreach (var p in t.GetProperties(BindingFlags.Public | BindingFlags.Instance))
                    if (ActionReference.IsAssignableFrom(p.PropertyType) && p.GetIndexParameters().Length == 0)
                        found.Add(p);
                cached = found.ToArray();
                actionRefProps[t] = cached;
                return cached;
            }

            public static object Get(object o, string name)
            {
                if (o == null) return null;
                try
                {
                    var key = (o.GetType(), name);
                    if (!propCache.TryGetValue(key, out var pi))
                    {
                        pi = key.Item1.GetProperty(name, BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                        propCache[key] = pi;
                    }
                    return pi?.GetValue(o);
                }
                catch (Exception) { return null; }
            }

            /// <summary>The asset an InputActionReference's action belongs to.</summary>
            public static UnityEngine.Object AssetOfReference(object reference)
            {
                try
                {
                    var action = reference != null ? RefAction?.GetValue(reference) : null;
                    var map = action != null ? ActionMapOf?.GetValue(action) : null;
                    return map != null ? MapAsset?.GetValue(map) as UnityEngine.Object : null;
                }
                catch (Exception) { return null; }
            }

            /// <summary>The devices of the controls an action is bound to now.</summary>
            public static List<object> ControlDevices(object reference)
            {
                var list = new List<object>();
                try
                {
                    var action = reference != null ? RefAction?.GetValue(reference) : null;
                    if (action != null && ActionControls?.GetValue(action) is IEnumerable controls)
                        foreach (var c in controls)
                        {
                            var d = Get(c, "device");
                            if (d != null && !list.Contains(d)) list.Add(d);
                        }
                }
                catch (Exception) { }
                return list;
            }
        }

        public static bool IsXr(object device) => device != null && R.TrackedDevice != null && R.TrackedDevice.IsInstanceOfType(device);

        static readonly Regex vendorRx = new Regex("\"vendorId\"\\s*:\\s*(\\d+)"), productRx = new Regex("\"productId\"\\s*:\\s*(\\d+)");

        /// <summary>One device for the log: name, layout, state, and where it comes from.</summary>
        public static string Describe(object d)
        {
            var sb = new StringBuilder();
            sb.Append('\'').Append(R.Get(d, "displayName") ?? R.Get(d, "name")).Append("' (").Append(R.Get(d, "layout"));
            if (R.Get(d, "enabled") is bool on && !on) sb.Append(", off");
            var desc = R.Get(d, "description");
            if (desc != null)
            {
                string iface = R.Get(desc, "interfaceName") as string, maker = R.Get(desc, "manufacturer") as string, product = R.Get(desc, "product") as string;
                string caps = R.Get(desc, "capabilities") as string;
                if (!string.IsNullOrEmpty(iface)) sb.Append(", ").Append(iface);
                if (!string.IsNullOrEmpty(maker)) sb.Append(", '").Append(maker).Append('\'');
                if (!string.IsNullOrEmpty(product) && product != (R.Get(d, "displayName") as string)) sb.Append(", product '").Append(product).Append('\'');
                if (!string.IsNullOrEmpty(caps))
                {
                    var v = vendorRx.Match(caps);
                    var p = productRx.Match(caps);
                    if (v.Success && p.Success && int.TryParse(v.Groups[1].Value, out int vid) && int.TryParse(p.Groups[1].Value, out int pid))
                        sb.Append($", USB {vid:X4}:{pid:X4}");
                }
            }
            sb.Append(')');
            return sb.ToString();
        }

        // ------------------------------------------------------------------ per frame

        sealed class Limit
        {
            public UnityEngine.Object asset;
            public string applied;       // the XR device ids it was limited to ("" none yet)
        }

        static readonly Dictionary<int, Limit> limits = new Dictionary<int, Limit>();
        static readonly Dictionary<int, bool[]> xrModuleInputs = new Dictionary<int, bool[]>();   // XRUIInputModule: its own settings
        static readonly HashSet<int> modulesSeen = new HashSet<int>();
        static readonly List<object> devices = new List<object>();
        static readonly List<object> xr = new List<object>();
        static readonly List<UnityEngine.Object> assets = new List<UnityEngine.Object>();
        static readonly List<BaseInputModule> modules = new List<BaseInputModule>();
        static readonly StringBuilder idsSb = new StringBuilder(64);
        static readonly StringBuilder allIdsSb = new StringBuilder(128);
        static readonly StringBuilder describeSb = new StringBuilder(256);
        static readonly List<string> turnedOnScratch = new List<string>(4);
        static readonly string[] XrModuleSwitches = { "enableMouseInput", "enableTouchInput", "enableGamepadInput", "enableJoystickInput" };
        bool devicesDirty = true, modulesDirty = true, deviceHooked, lastWant, lastWantInit;
        EventSystem lastEventSystem;
        string cachedXrIds = "";
        Delegate deviceChangeHandler;
        float fallbackPollAt;
        GameObject loggedSelection;
        BaseInputModule loggedModule;
        string loggedAll;

        void OnEnable()
        {
            SceneManager.sceneLoaded += OnSceneLoaded;
            deviceHooked = R.HookDeviceChange(OnDevicesChanged, out deviceChangeHandler);
            devicesDirty = true;
            modulesDirty = true;
        }

        void OnDisable()
        {
            SceneManager.sceneLoaded -= OnSceneLoaded;
            if (deviceHooked) { R.UnhookDeviceChange(deviceChangeHandler); deviceChangeHandler = null; deviceHooked = false; }
        }

        void OnSceneLoaded(Scene s, LoadSceneMode m) => modulesDirty = true;

        void OnDevicesChanged() => devicesDirty = true;

        static bool HasDestroyedModule()
        {
            for (int i = 0; i < modules.Count; i++)
                if (modules[i] == null) return true;
            return false;
        }

        void Update()
        {
            if (RecompDebugLog.Active) WatchSelection();
            bool want = TestOverride ?? (Enabled && HeadsetInUse);
            var curEs = EventSystem.current;
            if (!modulesDirty && modules.Count > 0 && HasDestroyedModule()) modulesDirty = true;
            bool fallbackDue = !deviceHooked && Time.unscaledTime >= fallbackPollAt;
            if (!devicesDirty && !modulesDirty && lastWantInit && want == lastWant && curEs == lastEventSystem && !fallbackDue) return;
            Poll(want, curEs);
        }

        /// <summary>Apply now (probe: no waiting for the next poll).</summary>
        public static void PollNow()
        {
            if (instance == null) return;
            instance.devicesDirty = true;
            instance.modulesDirty = true;
            instance.Poll(TestOverride ?? (Enabled && HeadsetInUse), EventSystem.current);
        }

        void Poll(bool want, EventSystem curEs)
        {
            try
            {
                bool refreshDevices = devicesDirty || !lastWantInit || !deviceHooked;
                bool refreshModules = modulesDirty || !lastWantInit || curEs != lastEventSystem || modules.Count == 0;
                if (refreshDevices)
                {
                    R.AllDevices(devices);
                    xr.Clear();
                    idsSb.Clear();
                    allIdsSb.Clear();
                    foreach (var d in devices)
                    {
                        object did = R.DeviceId != null ? R.DeviceId.GetValue(d) : R.Get(d, "deviceId");
                        object den = R.DeviceEnabled != null ? R.DeviceEnabled.GetValue(d) : R.Get(d, "enabled");
                        allIdsSb.Append(did).Append(den is bool en && en ? "+" : "-").Append(',');
                        if (!IsXr(d)) continue;
                        xr.Add(d);
                        idsSb.Append(did).Append(',');
                    }
                    cachedXrIds = idsSb.ToString();
                    string allStr = allIdsSb.ToString();
                    if (allStr != loggedAll)
                    {
                        loggedAll = allStr;
                        describeSb.Clear();
                        foreach (var d in devices)
                        {
                            if (describeSb.Length > 0) describeSb.Append(", ");
                            describeSb.Append(Describe(d)).Append(IsXr(d) ? " XR" : "");
                        }
                        DeviceList = describeSb.ToString();
                        Debug.Log($"[Recomp] ui input: {devices.Count} input devices: {DeviceList}");
                    }
                    devicesDirty = false;
                }

                if (refreshModules)
                {
                    CollectModules();
                    assets.Clear();
                    foreach (var m in modules) AssetsOf(m, assets);
                    modulesDirty = false;
                }

                string xrIds = cachedXrIds;
                foreach (var a in assets)
                {
                    int key = a.GetInstanceID();
                    limits.TryGetValue(key, out var lim);
                    if (want)
                    {
                        if (lim == null) limits[key] = lim = new Limit { asset = a, applied = null };
                        if (lim.applied == xrIds) continue;
                        R.AssetDevices.SetValue(a, R.DeviceArray(xr));
                        lim.applied = xrIds;
                        Applies++;
                        Debug.Log($"[Recomp] ui input: the menus' actions ('{a.name}') take {xr.Count} XR device(s) only: {(xr.Count > 0 ? string.Join(", ", xr.ConvertAll(Describe)) : "none yet")}");
                    }
                    else if (lim != null && lim.applied != null)
                    {
                        R.AssetDevices.SetValue(a, null);
                        lim.applied = null;
                        Debug.Log($"[Recomp] ui input: the menus' actions ('{a.name}') take every device again");
                    }
                }
                int xrModules = 0;
                foreach (var m in modules)
                    if (R.XrUiModule != null && R.XrUiModule.IsInstanceOfType(m)) { SetXrModuleInputs(m, want); xrModules++; }
                Limited = want && (assets.Count > 0 || xrModules > 0);
                lastWant = want;
                lastWantInit = true;
                lastEventSystem = curEs;
                fallbackPollAt = Time.unscaledTime + 5f;
            }
            catch (Exception ex)
            {
                Debug.Log("[Recomp] ui input: " + ex.GetType().Name + ": " + ex.Message);
            }
        }

        static void CollectModules()
        {
            modules.Clear();
            foreach (var es in FindObjectsByType<EventSystem>(FindObjectsInactive.Exclude, FindObjectsSortMode.None))
            {
                if (es == null) continue;
                foreach (var m in es.GetComponents<BaseInputModule>())
                {
                    if (m == null) continue;
                    modules.Add(m);
                    if (modulesSeen.Add(m.GetInstanceID())) LogModule(es, m);
                }
            }
        }

        static void LogModule(EventSystem es, BaseInputModule m)
        {
            var sb = new StringBuilder($"[Recomp] ui input: EventSystem '{es.name}' (scene '{es.gameObject.scene.name}'{(EventSystem.current == es ? ", current" : "")}, navigation events {es.sendNavigationEvents}): " +
                                       $"{m.GetType().Name}{(m.enabled ? "" : " (disabled)")}{(es.currentInputModule == m ? " (the current module)" : "")}");
            if (R.UiModule != null && R.UiModule.IsInstanceOfType(m))
            {
                var asset = R.Get(m, "actionsAsset") as UnityEngine.Object;
                sb.Append($", actions '{(asset != null ? asset.name : "none")}', pointer behavior {R.Get(m, "pointerBehavior")}, deselect on background click {R.Get(m, "deselectOnBackgroundClick")}");
            }
            else if (R.XrUiModule != null && R.XrUiModule.IsInstanceOfType(m))
            {
                foreach (var s in XrModuleSwitches) sb.Append($", {s} {R.Get(m, s)}");
                sb.Append($", built-in actions as fallback {R.Get(m, "enableBuiltinActionsAsFallback")}");
            }
            Debug.Log(sb.ToString());
        }

        // the actions assets a module reads: its asset, and those of every action reference it holds
        static void AssetsOf(BaseInputModule m, List<UnityEngine.Object> into)
        {
            void Add(UnityEngine.Object a)
            {
                if (a != null && R.ActionAsset.IsInstanceOfType(a) && !into.Contains(a)) into.Add(a);
            }
            bool ui = R.UiModule != null && R.UiModule.IsInstanceOfType(m), xrUi = R.XrUiModule != null && R.XrUiModule.IsInstanceOfType(m);
            if (!ui && !xrUi) return;
            if (ui) Add(R.Get(m, "actionsAsset") as UnityEngine.Object);
            if (R.ActionReference == null) return;
            foreach (var p in R.ActionRefProperties(m.GetType()))
            {
                object r;
                try { r = p.GetValue(m); } catch (Exception) { continue; }
                Add(R.AssetOfReference(r));
            }
        }

        // XRUIInputModule (the module the game's EventSystem runs with on PC): with no action references set it reads
        // Mouse.current, Touchscreen.current, Gamepad.current, and Joystick.current itself every frame ("built-in
        // actions as fallback"), each behind one of the four switches; XR interactors (ray, poke) go through
        // enableXRInput, which is left alone. The switches are put back to off at every poll should anything turn
        // one on again; a module made anew (a scene change) is a new instance and gets the same.
        static void SetXrModuleInputs(BaseInputModule m, bool limit)
        {
            int key = m.GetInstanceID();
            var type = m.GetType();
            var props = R.XrSwitchProps;
            if (limit)
            {
                bool first = !xrModuleInputs.TryGetValue(key, out var was);
                if (first)
                {
                    was = new bool[XrModuleSwitches.Length];
                    for (int i = 0; i < was.Length; i++)
                    {
                        var pi = i < props.Length && props[i] != null && props[i].DeclaringType.IsInstanceOfType(m) ? props[i] : type.GetProperty(XrModuleSwitches[i]);
                        was[i] = pi?.GetValue(m) is bool b && b;
                    }
                    xrModuleInputs[key] = was;
                }
                turnedOnScratch.Clear();
                for (int i = 0; i < XrModuleSwitches.Length; i++)
                {
                    var pi = i < props.Length && props[i] != null && props[i].DeclaringType.IsInstanceOfType(m) ? props[i] : type.GetProperty(XrModuleSwitches[i]);
                    if (pi != null && pi.GetValue(m) is bool b && b) { turnedOnScratch.Add(XrModuleSwitches[i]); pi.SetValue(m, false); }
                }
                if (first || turnedOnScratch.Count > 0)
                {
                    ReleaseXrModuleState(m);
                    Debug.Log(first
                        ? $"[Recomp] ui input: {type.Name} on '{m.name}': mouse, touch, gamepad, and joystick input off (were {string.Join("/", was)}; XR input {R.Get(m, "enableXRInput")})"
                        : $"[Recomp] ui input: {type.Name} on '{m.name}': {string.Join(", ", turnedOnScratch)} had been turned on again; off again");
                }
            }
            else if (xrModuleInputs.TryGetValue(key, out var was))
            {
                for (int i = 0; i < was.Length; i++)
                {
                    var pi = i < props.Length && props[i] != null && props[i].DeclaringType.IsInstanceOfType(m) ? props[i] : type.GetProperty(XrModuleSwitches[i]);
                    pi?.SetValue(m, was[i]);
                }
                xrModuleInputs.Remove(key);
                Debug.Log($"[Recomp] ui input: {type.Name} on '{m.name}': its own input settings back");
            }
        }

        // what the module last read from the desktop devices is let go: buttons up (a press in progress is released
        // the next frame, ending a drag) and no navigation move or submit / cancel held
        static void ReleaseXrModuleState(BaseInputModule m)
        {
            const BindingFlags F = BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public;
            try
            {
                for (var t = m.GetType(); t != null; t = t.BaseType)
                {
                    var fp = t.GetField("m_PointerState", F | BindingFlags.DeclaredOnly);
                    if (fp != null)
                    {
                        object p = fp.GetValue(m);
                        foreach (var n in new[] { "leftButtonPressed", "rightButtonPressed", "middleButtonPressed" })
                        {
                            var pi = p.GetType().GetProperty(n, F);
                            if (pi != null && pi.GetValue(p) is bool down && down) pi.SetValue(p, false);
                        }
                        fp.SetValue(m, p);
                    }
                    var fn = t.GetField("m_NavigationState", F | BindingFlags.DeclaredOnly);
                    if (fn != null)
                    {
                        object n = fn.GetValue(m);
                        n.GetType().GetProperty("move", F)?.SetValue(n, Vector2.zero);
                        n.GetType().GetProperty("submitButtonDown", F)?.SetValue(n, false);
                        n.GetType().GetProperty("cancelButtonDown", F)?.SetValue(n, false);
                        fn.SetValue(m, n);
                    }
                }
            }
            catch (Exception ex)
            {
                Debug.Log("[Recomp] ui input: the module's last desktop input could not be let go: " + ex.Message);
            }
        }

        /// <summary>The play-time condition for the limit: a headset is in use (XRSettings.isDeviceActive).</summary>
        public static bool HeadsetInUse => XRSettings.isDeviceActive;

        // debug mode: the menu's selected control and the current module (who drives the menus)
        void WatchSelection()
        {
            var es = EventSystem.current;
            if (es == null) return;
            var sel = es.currentSelectedGameObject;
            if (sel != loggedSelection)
            {
                loggedSelection = sel;
                Debug.Log("[Recomp] ui input: selected " + (sel != null ? Path(sel.transform) : "nothing"));
            }
            var cur = es.currentInputModule;
            if (cur != loggedModule)
            {
                loggedModule = cur;
                Debug.Log("[Recomp] ui input: current UI module " + (cur != null ? cur.GetType().Name + " on '" + cur.name + "'" : "none"));
            }
            // the Input System's mouse button as the game sees it (a press that never ends would drag a menu control)
            bool down = false;
            try
            {
                var mouse = MouseCurrent?.GetValue(null);
                down = mouse != null && R.Get(R.Get(mouse, "leftButton"), "isPressed") is bool p && p;
            }
            catch (Exception) { }
            if (down != loggedMouseDown)
            {
                loggedMouseDown = down;
                Debug.Log($"[Recomp] ui input: mouse left button {(down ? "down" : "up")} (window focused {Application.isFocused}{(Limited ? ", the menus ignore it" : "")})");
            }
        }

        static readonly PropertyInfo MouseCurrent = Type.GetType("UnityEngine.InputSystem.Mouse, Unity.InputSystem", false)?.GetProperty("current", BindingFlags.Public | BindingFlags.Static);
        bool loggedMouseDown;

        static string Path(Transform t)
        {
            var parts = new List<string>();
            for (int i = 0; t != null && i < 6; t = t.parent, i++) parts.Insert(0, t.name);
            return string.Join("/", parts);
        }
    }
}
