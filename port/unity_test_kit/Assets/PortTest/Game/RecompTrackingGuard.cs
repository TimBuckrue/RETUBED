using System;
using System.Collections.Generic;
using System.Globalization;
using System.Reflection;
using System.Text;
using Footlong;
using UnityEngine;
using UnityEngine.XR;

namespace PortTest
{
    // PORT - NOT recovered code: the world never shows upside down, whatever tracking space the runtime hands over.
    //
    // The report (2026-12-13, SteamVR 2.19.7 with a Quest 3): some starts showed the whole world upside down until the
    // player held the Meta button (a runtime recenter). The logs (debug_20261213_141027, player_20261213_140802 / 140839)
    // put the tracked head 1.3 m BELOW the play-space floor ("camera: Player (Cyberspace)/Playspace/Head at (0.00, -1.30,
    // 0.00)"), from the first frame of the scene, while a good start has it at +1.3 m: the head pose the OpenXR plug-in
    // delivers was already in an upside-down space. Nothing of ours or the game's turns the play space at the start: the
    // head's local pose is the device's pose as the plug-in reports it (TrackedPoseDriver), and the game's own start
    // (Player.AutoRecenter, REPAIRS #193: SetAllowRecentering, TryRecenter, origin Device then Floor) only asks the plug-in
    // to rebuild its floor space. That space (the Floor origin, no XR_EXT_local_floor: the plug-in approximates a floor
    // space from the runtime's STAGE / LOCAL) is computed at one moment and kept; a runtime recenter resets the runtime's
    // spaces and makes the plug-in compute its space again, most likely why holding the Meta button set it right (whether
    // the runtime's STAGE itself was upside down, or only the plug-in's space, the logs cannot tell: the "runtime spaces"
    // part of the state line below will). The Quest build never meets this: its runtime has a real floor space.
    //
    // What this does (no visible change while the runtime's space is upright):
    //   - every frame (LateUpdate and again just before rendering, from the device's own pose, so the order against the
    //     TrackedPoseDriver does not matter) it reads the head's pose in the tracking space; a pose counts only when the
    //     runtime says the head is tracked (isTracked, trackingState with Rotation) and the rotation is a sane unit
    //     quaternion. Nothing is latched from an invalid pose.
    //   - a tracked head whose up vector points more than 120 degrees away from the space's up, AND which is below the
    //     space's floor (BelowFloorY), is not a person's head: the space is upside down. The second half was added on
    //     2026-12-18 (a player's logs): a headset lying on its top or turned over in the hands gives the same up vector
    //     with its position above the floor, and the turn (about the play space's origin) then put that player's head
    //     3.18 m under the floor. The fault this was written for had the head 1.3 m below the floor. A headset that is
    //     only turned over is said once in the log and nothing is turned or rebuilt.
    //     Then, in the same frame, the play space (the head's and the controllers' parent, the
    //     game's Playspace) is turned 180 degrees about the horizontal line the player looks along: the world is upright,
    //     the player faces the same way, and the floor is the floor again. Head, controllers and hands stay together (they
    //     are all children of the play space), and the game's world-space code reads them through the play space.
    //   - then it asks the plug-in to rebuild its tracking space from the runtime, as a runtime recenter does
    //     (OpenXRSettings.RefreshRecenterSpace; at 0.25, 2, 5 and 10 s, and once more when the session gets the focus).
    //     The moment the runtime's space is upright again (that rebuild, a runtime recenter, a tracking origin change) the
    //     turn is taken off in the same frame (hysteresis: it goes on below -0.5 and comes off above +0.5 of up.y, so
    //     looking down or up never switches it).
    //   - a space tilted less than that is only logged (an EV line in Play (Debug)'s log after one second over 60 degrees):
    //     a person looking down at the floor looks the same.
    // Log (the game's log and Play (Debug)'s): "[Recomp] tracking: <why>: ..." at XR start, at the first valid head pose,
    // on every tracking origin event (XRInputSubsystem.trackingOriginUpdated / boundaryChanged), on every change of the
    // plug-in's app space, and when the turn goes on or off: origin mode, the reference space in use, recentering, the
    // head's pose with its flags and up vector, the play space's transform, and (base players with
    // PortHandTracking.Spaces.cs) the runtime's own VIEW / LOCAL / STAGE locations with their flags.
    //   - menu scenes (the save slot screen and the other scenes with the game's KeepPlayerCentered, where the player
    //     has no character controller): the game centers the scene on the player once, at the first tracked frame, and
    //     again only when the head is more than 0.5 m off. On PC the tracking space can change after that first frame
    //     (the game's own recenter swaps the reference space; a runtime recenter; this guard's turn), and a player
    //     often starts the game before the headset is on. So the game's own centering (KeepPlayerCentered.Recenter) is
    //     called once more, two frames after: a tracking origin update, a new app space, this guard's turn going on or
    //     off, and the session getting the focus. It moves and turns the player's rig exactly as the game does.
    // Self-test: -porttest-trackingguard (RecompTrackingGuardProbe; selftest.py's "trackingguard" probe).
    [DefaultExecutionOrder(31000)]
    public sealed class RecompTrackingGuard : MonoBehaviour
    {
        public struct HeadSample
        {
            public bool Valid;                 // the device is there and gave a rotation
            public bool Tracked;               // isTracked
            public InputTrackingState State;   // trackingState
            public Vector3 Position;           // in the tracking space (the play space's local axes)
            public Quaternion Rotation;
        }

        /// <summary>Test seam: the head's pose instead of the runtime's (null = the runtime's).</summary>
        public static Func<HeadSample> TestSource;

        /// <summary>Test seam: what rebuilding the tracking space does (null = the OpenXR plug-in's); returns a description.</summary>
        public static Func<string> TestRebuild;

        public const float InvertedUpY = -0.5f, UprightUpY = 0.5f, TiltDegrees = 60f, TiltSeconds = 1f;
        public const float BelowFloorY = -0.25f;      // an upside-down space has the head under its floor; a turned-over headset has not
        static readonly float[] RebuildAt = { 0.25f, 2f, 5f, 10f };   // seconds into an upside-down episode
        const int RebuildCap = 8;

        public static bool Correcting => live != null && live.correcting;
        public static Transform Rig => live != null ? live.rig : null;
        public static int Corrections { get; private set; }
        public static int Removals { get; private set; }
        public static int Rebuilds { get; private set; }
        public static int TiltEvents { get; private set; }
        public static int OriginEvents { get; private set; }
        public static int StateLines { get; private set; }
        public static int TurnedOverNotes { get; private set; }      // a headset turned over above the floor, said and left alone
        public static int MenuRecenters { get; private set; }        // the game's menu centering called once more
        public static string LastMenuRecenter { get; private set; } = "";

        /// <summary>For Play (Debug)'s heartbeat.</summary>
        public static string HeartbeatText
        {
            get
            {
                var g = live;
                if (g == null) return "tracking guard off";
                if (!g.haveSample) return "head no valid pose yet" + (g.correcting ? ", turned 180" : "");
                return string.Format(CultureInfo.InvariantCulture, "head up.y {0:0.00} in the tracking space ({1}), {2}",
                    g.lastUp.y, g.lastTracked ? "tracked" : "not tracked", g.correcting ? "turned 180 (upside-down space)" : "no correction");
            }
        }

        static RecompTrackingGuard live;
        static Func<int> sessionState, appSpaceChanges;
        static Func<string> describeSpaces;
        static Type settingsType, runtimeType;
        static readonly FieldInfo playerField = typeof(Singleton<Player>).GetField("_instance", BindingFlags.NonPublic | BindingFlags.Public | BindingFlags.Static);

        // the rig and its correction
        Transform rig, head;
        bool correcting;
        Transform correctedRig;
        Quaternion baseRotation, appliedRotation;
        Vector3 correctionAxis;
        float correctedAt;
        bool externalChangeLogged;

        // the head
        bool haveSample, lastTracked;
        Vector3 lastUp = Vector3.up;
        bool firstValidLogged;

        // an upside-down episode: rebuilds
        float episodeStart = -1f;
        int rebuildStep, rebuildsInEpisode;
        bool extraRebuild, gaveUpLogged, pendingFloor;

        // a headset turned over above the floor: said once until it has been upright again for a second. Without focus
        // (the headset is off) two readings can alternate in one frame, a live one and one stopped at the last focused
        // pose, so one upright reading is not "upright again" (a player's log had the line 815 times in 9 s)
        bool turnedOverSaid;
        float uprightSince = -1f;
        public const float UprightAgainSeconds = 1f;

        // menu scenes: the game's own centering, once more
        int recenterAtFrame = -1;
        string recenterWhy;
        static readonly MethodInfo keepCenteredRecenter = typeof(KeepPlayerCentered).GetMethod("Recenter", BindingFlags.NonPublic | BindingFlags.Instance);

        // the tilt line
        float tiltSince = -1f;
        bool tiltLogged;

        // polled state
        float nextPoll;
        bool displayRunning;
        int lastSession = -1, lastAppSpaces = -1;
        string pendingReason;
        int tickFrame = -1;
        readonly List<XRInputSubsystem> inputs = new List<XRInputSubsystem>();
        readonly HashSet<XRInputSubsystem> hooked = new HashSet<XRInputSubsystem>();
        readonly List<XRDisplaySubsystem> displays = new List<XRDisplaySubsystem>();

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (live != null) return;
            try
            {
                var t = Type.GetType("PortTest.OpenXR.PortHandTracking, PortTest.OpenXR");
                sessionState = Getter<int>(t, "SessionState");
                appSpaceChanges = Getter<int>(t, "AppSpaceChanges");          // base players with PortHandTracking.Spaces.cs
                var m = t?.GetMethod("DescribeSpaces", BindingFlags.Public | BindingFlags.Static);
                if (m != null && m.ReturnType == typeof(string)) describeSpaces = (Func<string>)Delegate.CreateDelegate(typeof(Func<string>), m);
                settingsType = Type.GetType("UnityEngine.XR.OpenXR.OpenXRSettings, Unity.XR.OpenXR");
                runtimeType = Type.GetType("UnityEngine.XR.OpenXR.OpenXRRuntime, Unity.XR.OpenXR");
            }
            catch (Exception ex)
            {
                Debug.Log("[Recomp] tracking: no OpenXR details in this player: " + ex.Message);
            }
            var go = new GameObject("Recomp.TrackingGuard");
            DontDestroyOnLoad(go);
            live = go.AddComponent<RecompTrackingGuard>();
        }

        static Func<T> Getter<T>(Type t, string name)
        {
            var p = t?.GetProperty(name, BindingFlags.Public | BindingFlags.Static);
            if (p == null || p.PropertyType != typeof(T)) return null;
            return (Func<T>)Delegate.CreateDelegate(typeof(Func<T>), p.GetGetMethod());
        }

        void OnEnable() => Application.onBeforeRender += BeforeRender;

        void OnDisable() => Application.onBeforeRender -= BeforeRender;

        void LateUpdate()
        {
            try { Poll(); } catch (Exception) { }
            Tick();
            if (recenterAtFrame >= 0 && Time.frameCount >= recenterAtFrame)
            {
                string why = recenterWhy;
                recenterAtFrame = -1;
                try { MenuRecenter(why); } catch (Exception e) { Debug.Log("[Recomp] tracking: menu centering not done: " + (e.InnerException ?? e).Message); }
            }
        }

        void AskMenuRecenter(string why)
        {
            recenterAtFrame = Time.frameCount + 2;
            recenterWhy = why;
        }

        /// <summary>Self-test: the game's menu centering, as after a tracking space change.</summary>
        public static void SimulateMenuRecenter(string why)
        {
            live?.AskMenuRecenter(why);
        }

        static float Facing(Transform a, Transform b)
        {
            Vector3 f = a.forward, t = b.forward;
            f.y = 0f; t.y = 0f;
            return f.sqrMagnitude < 1e-6f || t.sqrMagnitude < 1e-6f ? 0f : Vector3.Angle(f, t);
        }

        // the game's own KeepPlayerCentered.Recenter, once more (see the top of this file)
        void MenuRecenter(string why)
        {
            if (keepCenteredRecenter == null) return;
            var keep = FindFirstObjectByType<KeepPlayerCentered>();
            if (keep == null || !keep.isActiveAndEnabled) return;
            var p = playerField != null ? playerField.GetValue(null) as Player : null;
            if (p == null || p.Head == null) return;
            // a level: there the game's method would teleport the player to the anchor
            if (p.CharacterController != null && p.CharacterController.enabled) return;
            Vector3 d = p.Head.position - keep.transform.position;
            d.y = 0f;
            float off = Facing(p.Head, keep.transform), dist = d.magnitude;
            keepCenteredRecenter.Invoke(keep, null);
            d = p.Head.position - keep.transform.position;
            d.y = 0f;
            MenuRecenters++;
            LastMenuRecenter = string.Format(CultureInfo.InvariantCulture,
                "the menu scene is centered on the player again ({0}): before it the player faced {1:0} degrees away from it and stood {2:0.00} m from its center, now {3:0} degrees and {4:0.00} m",
                why, off, dist, Facing(p.Head, keep.transform), d.magnitude);
            Debug.Log("[Recomp] tracking: " + LastMenuRecenter);
            RecompDebugLog.Event("tracking: " + LastMenuRecenter);
        }

        void BeforeRender() => Tick();

        // ============================================================================================ every frame
        void Tick()
        {
            try { TickCore(); }
            catch (Exception ex)
            {
                if (tickFrame != -2) Debug.LogWarning("[Recomp] tracking: guard stopped by an error: " + ex);
                tickFrame = -2;
                try { if (correcting) Remove("the guard stopped", silent: true); } catch (Exception) { }   // never leave a turn nobody watches
            }
        }

        void TickCore()
        {
            if (tickFrame == -2) return;
            var (ps, hd) = FindRig();
            if (ps != rig)
            {
                // a new scene's player: a turn on the old play space goes with it (restored if it lives on)
                if (correcting) Remove("the player's play space changed", silent: rig == null);
                rig = ps;
                head = hd;
                externalChangeLogged = false;
            }
            head = hd;
            if (pendingFloor && Time.frameCount != tickFrame)
            {
                pendingFloor = false;
                var sub = FirstInput();
                if (sub != null) sub.TrySetTrackingOriginMode(TrackingOriginModeFlags.Floor);
            }
            tickFrame = Time.frameCount;

            var s = TestSource != null ? TestSource() : RuntimeSample();
            bool valid = s.Valid && Sane(ref s.Rotation);
            bool tracked = valid && s.Tracked && (s.State & InputTrackingState.Rotation) != 0;
            lastTracked = tracked;
            if (!tracked) { tiltSince = -1f; return; }   // nothing is decided from a pose the runtime does not vouch for
            haveSample = true;
            Vector3 up = s.Rotation * Vector3.up;
            lastUp = up;

            if (!firstValidLogged)
            {
                firstValidLogged = true;
                State("first valid head pose");
            }

            if (rig != null)
            {
                bool below = (s.State & InputTrackingState.Position) != 0 && s.Position.y < BelowFloorY;
                if (!correcting && up.y < InvertedUpY && below) Apply(s);
                else if (!correcting && up.y < InvertedUpY && !turnedOverSaid)
                {
                    turnedOverSaid = true;
                    TurnedOverNotes++;
                    Debug.Log(string.Format(CultureInfo.InvariantCulture,
                        "[Recomp] tracking: the headset is upside down (up.y {0:0.00}) and {1}: a headset turned over, not an upside-down tracking space. Nothing is turned.",
                        up.y, (s.State & InputTrackingState.Position) != 0 ? string.Format(CultureInfo.InvariantCulture, "{0:0.00} m above the floor", s.Position.y) : "its position is not tracked"));
                    RecompDebugLog.Event("tracking: headset turned over (up.y " + up.y.ToString("0.00", CultureInfo.InvariantCulture) + ", above the floor): nothing is turned");
                }
                else if (correcting && up.y > UprightUpY) Remove("the runtime's tracking space is upright again", silent: false);
                else if (correcting && correctedRig == rig && Quaternion.Angle(rig.localRotation, appliedRotation) > 0.5f)
                {
                    // something else set the play space's rotation: keep the world upright on top of it
                    baseRotation = rig.localRotation;
                    appliedRotation = baseRotation * Quaternion.AngleAxis(180f, correctionAxis);
                    rig.localRotation = appliedRotation;
                    if (!externalChangeLogged) { externalChangeLogged = true; Debug.Log("[Recomp] tracking: the play space was turned by something else; the 180-degree turn is kept on top of it"); }
                }
            }

            // the upside-down episode: rebuild the space from the runtime, a few times, then leave the turn on
            if (correcting)
            {
                if (episodeStart < 0f) { episodeStart = Time.realtimeSinceStartup; rebuildStep = 0; rebuildsInEpisode = 0; gaveUpLogged = false; }
                float t = Time.realtimeSinceStartup - episodeStart;
                bool due = (rebuildStep < RebuildAt.Length && t >= RebuildAt[rebuildStep]) || (extraRebuild && t >= RebuildAt[0]);
                if (due && rebuildsInEpisode < RebuildCap && Time.frameCount != lastRebuildFrame)
                {
                    if (rebuildStep < RebuildAt.Length && t >= RebuildAt[rebuildStep]) rebuildStep++;
                    else extraRebuild = false;
                    Rebuild();
                }
                else if (!gaveUpLogged && rebuildStep >= RebuildAt.Length && t >= RebuildAt[RebuildAt.Length - 1] + 2f)
                {
                    gaveUpLogged = true;
                    Debug.LogWarning("[Recomp] tracking: the runtime still reports an upside-down tracking space after " + rebuildsInEpisode +
                                     " rebuilds; the world is kept upright by the 180-degree turn. A recenter from the headset's system menu (hold the Meta / system button) rebuilds the runtime's space.");
                }
            }
            else if (up.y > UprightUpY)
            {
                episodeStart = -1f;
                extraRebuild = false;
                if (uprightSince < 0f) uprightSince = Time.realtimeSinceStartup;
                else if (Time.realtimeSinceStartup - uprightSince >= UprightAgainSeconds) turnedOverSaid = false;
            }
            if (up.y < InvertedUpY) uprightSince = -1f;

            // the tilt line (Play (Debug) only): the head's up more than 60 degrees from the tracking space's up for over a second
            float angle = Vector3.Angle(up, Vector3.up);
            if (angle > TiltDegrees)
            {
                if (tiltSince < 0f) tiltSince = Time.realtimeSinceStartup;
                else if (!tiltLogged && Time.realtimeSinceStartup - tiltSince >= TiltSeconds)
                {
                    tiltLogged = true;
                    TiltEvents++;
                    Vector3 seen = rig != null ? rig.rotation * s.Rotation * Vector3.up : up;
                    RecompDebugLog.Event(string.Format(CultureInfo.InvariantCulture,
                        "tracking: head tilted {0:0} degrees from the tracking space's up for {1:0.0} s (up.y {2:0.00} in the tracking space, {3:0.00} in the world; {4}; head at {5} in the tracking space)",
                        angle, Time.realtimeSinceStartup - tiltSince, up.y, seen.y, correcting ? "the 180-degree turn is on" : "no correction", V(s.Position)));
                }
            }
            else
            {
                if (tiltLogged) RecompDebugLog.Event(string.Format(CultureInfo.InvariantCulture, "tracking: head tilt over after {0:0.0} s", Time.realtimeSinceStartup - tiltSince));
                tiltSince = -1f;
                tiltLogged = false;
            }
        }

        int lastRebuildFrame = -1;

        void Apply(HeadSample s)
        {
            // 180 degrees about the horizontal line the player looks along (in the tracking space's axes): the space's down
            // becomes up, the player keeps facing the same way
            Vector3 axis = s.Rotation * Vector3.forward;
            axis.y = 0f;
            if (axis.sqrMagnitude < 1e-4f) { axis = s.Rotation * Vector3.right; axis.y = 0f; }
            if (axis.sqrMagnitude < 1e-4f) axis = Vector3.forward;
            correctionAxis = axis.normalized;
            baseRotation = rig.localRotation;
            appliedRotation = baseRotation * Quaternion.AngleAxis(180f, correctionAxis);
            rig.localRotation = appliedRotation;
            correctedRig = rig;
            correcting = true;
            correctedAt = Time.realtimeSinceStartup;
            externalChangeLogged = false;
            Corrections++;
            Debug.LogWarning("[Recomp] tracking: the runtime's tracking space is upside down (the tracked head's up.y " +
                             (s.Rotation * Vector3.up).y.ToString("0.00", CultureInfo.InvariantCulture) +
                             "): the play space is turned 180 degrees so the world is upright; " + Describe());
            RecompDebugLog.Event("tracking: upside-down tracking space, play space turned 180 degrees about " + F(correctionAxis));
            AskMenuRecenter("the play space was turned upright");
        }

        void Remove(string why, bool silent)
        {
            if (!correcting) return;
            correcting = false;
            var r = correctedRig;
            correctedRig = null;
            Removals++;
            if (r != null)
            {
                if (Quaternion.Angle(r.localRotation, appliedRotation) <= 0.5f) r.localRotation = baseRotation;
                else Debug.Log("[Recomp] tracking: the play space's rotation was changed by something else; left as it is");
            }
            if (silent) return;
            Debug.Log(string.Format(CultureInfo.InvariantCulture, "[Recomp] tracking: the 180-degree turn is off after {0:0.0} s ({1}); {2}",
                Time.realtimeSinceStartup - correctedAt, why, Describe()));
            RecompDebugLog.Event("tracking: the 180-degree turn is off (" + why + ")");
            AskMenuRecenter("the 180-degree turn came off");
        }

        void Rebuild()
        {
            lastRebuildFrame = Time.frameCount;
            rebuildsInEpisode++;
            Rebuilds++;
            string how;
            try
            {
                if (TestRebuild != null) how = TestRebuild();
                else
                {
                    var m = settingsType?.GetMethod("RefreshRecenterSpace", BindingFlags.Public | BindingFlags.Static, null, Type.EmptyTypes, null);
                    if (m != null) { m.Invoke(null, null); how = "OpenXRSettings.RefreshRecenterSpace()"; }
                    else
                    {
                        var sub = FirstInput();
                        if (sub != null && sub.GetTrackingOriginMode() == TrackingOriginModeFlags.Floor && sub.TrySetTrackingOriginMode(TrackingOriginModeFlags.Device))
                        {
                            pendingFloor = true;   // back to Floor next frame, as Player.AutoRecenter does
                            how = "origin Device, then Floor next frame";
                        }
                        else how = "nothing to call (no OpenXR plug-in API, origin not Floor)";
                    }
                }
            }
            catch (Exception ex) { how = "failed: " + (ex.InnerException ?? ex).Message; }
            Debug.Log("[Recomp] tracking: rebuilding the tracking space from the runtime (" + rebuildsInEpisode + " in this episode): " + how);
        }

        /// <summary>Called for every tracking origin event (and by the self-test).</summary>
        internal void OnOriginEvent(string what)
        {
            OriginEvents++;
            pendingReason = what;
        }

        /// <summary>Self-test: takes any turn off and forgets the episode.</summary>
        public static void ResetForTest()
        {
            var g = live;
            if (g == null) return;
            if (g.correcting) g.Remove("self-test reset", silent: true);
            g.episodeStart = -1f;
            g.extraRebuild = false;
            g.tiltSince = -1f;
            g.tiltLogged = false;
            g.turnedOverSaid = false;
            g.uprightSince = -1f;
        }

        /// <summary>Self-test: as if the runtime had sent a tracking origin event.</summary>
        public static void SimulateOriginEvent(string what)
        {
            live?.OnOriginEvent(what);
        }

        // ============================================================================================ state, every 100 ms
        void Poll()
        {
            if (Time.unscaledTime < nextPoll) return;
            nextPoll = Time.unscaledTime + 0.1f;

            SubsystemManager.GetSubsystems(inputs);
            foreach (var sub in inputs)
            {
                if (sub == null || !hooked.Add(sub)) continue;
                sub.trackingOriginUpdated += x => OnOriginEvent("tracking origin updated (a runtime recenter or a new reference space)");
                sub.boundaryChanged += x => OnOriginEvent("boundary changed");
            }

            displays.Clear();
            SubsystemManager.GetSubsystems(displays);
            bool running = false;
            foreach (var d in displays) if (d != null && d.running) running = true;
            if (running != displayRunning)
            {
                displayRunning = running;
                if (running) { firstValidLogged = false; State("XR start"); }
                else { firstValidLogged = false; haveSample = false; }
            }

            int session = sessionState != null ? Try(sessionState, -1) : -1;
            if (session != lastSession)
            {
                if (session == 5 && lastSession != -1 && correcting) extraRebuild = true;   // focus came: the runtime may answer better now
                if (session == 5) AskMenuRecenter("the game got the focus");            // the headset went on, or a headset menu closed
                lastSession = session;
            }

            int spaces = appSpaceChanges != null ? Try(appSpaceChanges, -1) : -1;
            if (spaces != lastAppSpaces)
            {
                bool first = lastAppSpaces < 0;
                lastAppSpaces = spaces;
                if (!first && spaces >= 0) pendingReason = pendingReason ?? "the plug-in's app space changed (new tracking origin space)";
            }

            if (pendingReason != null)
            {
                string why = pendingReason;
                pendingReason = null;
                State(why);
                if (!why.StartsWith("boundary", StringComparison.Ordinal)) AskMenuRecenter(why.StartsWith("tracking origin", StringComparison.Ordinal) ? "the tracking origin was updated" : "the tracking space changed");
            }
        }

        // ============================================================================================ reading
        static HeadSample RuntimeSample()
        {
            var s = new HeadSample();
            var d = InputDevices.GetDeviceAtXRNode(XRNode.Head);
            if (!d.isValid) return s;
            d.TryGetFeatureValue(CommonUsages.isTracked, out s.Tracked);
            d.TryGetFeatureValue(CommonUsages.trackingState, out s.State);
            s.Valid = d.TryGetFeatureValue(CommonUsages.centerEyeRotation, out s.Rotation) || d.TryGetFeatureValue(CommonUsages.deviceRotation, out s.Rotation);
            if (!d.TryGetFeatureValue(CommonUsages.centerEyePosition, out s.Position)) d.TryGetFeatureValue(CommonUsages.devicePosition, out s.Position);
            return s;
        }

        /// <summary>A unit quaternion (within 10%), normalized in place; zero or NaN is not.</summary>
        static bool Sane(ref Quaternion q)
        {
            float m = q.x * q.x + q.y * q.y + q.z * q.z + q.w * q.w;
            if (float.IsNaN(m) || float.IsInfinity(m) || m < 0.81f || m > 1.21f) return false;
            float k = 1f / Mathf.Sqrt(m);
            q = new Quaternion(q.x * k, q.y * k, q.z * k, q.w * k);
            return true;
        }

        static (Transform playspace, Transform head) FindRig()
        {
            Player p = null;
            try { p = playerField?.GetValue(null) as Player; } catch (Exception) { }
            if (p != null)
            {
                Transform ps = p.Playspace, hd = p.Head;
                if (ps != null && hd != null && hd.IsChildOf(ps)) return (ps, hd);
            }
            var cam = Camera.main;   // the boot scene's rig: CoreSystems/Player/Playspace/Head
            if (cam != null && cam.transform.parent != null) return (cam.transform.parent, cam.transform);
            return (null, null);
        }

        XRInputSubsystem FirstInput()
        {
            SubsystemManager.GetSubsystems(inputs);
            return inputs.Count > 0 ? inputs[0] : null;
        }

        // ============================================================================================ the log line
        void State(string why)
        {
            StateLines++;
            Debug.Log("[Recomp] tracking: " + why + ": " + Describe());
            RecompDebugLog.Event("tracking: " + why);
        }

        string Describe()
        {
            var sb = new StringBuilder(512);
            var sub = FirstInput();
            TrackingOriginModeFlags mode = TrackingOriginModeFlags.Unknown;
            if (sub != null)
            {
                mode = Try(() => sub.GetTrackingOriginMode(), TrackingOriginModeFlags.Unknown);
                sb.Append("origin ").Append(mode).Append(" (supported ").Append(Try(() => sub.GetSupportedTrackingOriginModes().ToString(), "?")).Append(")");
            }
            else sb.Append("origin - (no XR input subsystem)");
            bool allow = StaticProp(settingsType, "AllowRecentering", false);
            float floorOffset = StaticProp(settingsType, "FloorOffset", float.NaN);
            bool localFloor = Try(() => (bool)runtimeType.GetMethod("IsExtensionEnabled", new[] { typeof(string) }).Invoke(null, new object[] { "XR_EXT_local_floor" }), false);
            string api = StaticProp<string>(runtimeType, "apiVersion", null) ?? "?";
            sb.Append(", reference space ").Append(SpaceText(mode, localFloor, api, allow));
            sb.Append(", recentering allowed ").Append(allow).Append(" (floor offset ").Append(float.IsNaN(floorOffset) ? "?" : floorOffset.ToString("0.##", CultureInfo.InvariantCulture)).Append(")");
            sb.Append(", OpenXR API ").Append(api);
            sb.Append(", session ").Append(SessionName(lastSession));

            var s = TestSource != null ? TestSource() : RuntimeSample();
            var q = s.Rotation;
            bool sane = s.Valid && Sane(ref q);
            sb.Append("; head device: ").Append(s.Valid ? "valid" : "no pose").Append(", tracked ").Append(s.Tracked).Append(" (").Append(s.State).Append(")");
            if (s.Valid)
            {
                sb.Append(" at ").Append(V(s.Position)).Append(" rot ").Append(V(q.eulerAngles))
                  .Append(sane ? " up.y " + (q * Vector3.up).y.ToString("0.00", CultureInfo.InvariantCulture) : " (not a unit quaternion: " + s.Rotation + ")");
            }
            if (head != null)
                sb.Append("; Head transform local ").Append(V(head.localPosition)).Append(" up.y ").Append((head.localRotation * Vector3.up).y.ToString("0.00", CultureInfo.InvariantCulture))
                  .Append(", world ").Append(V(head.position)).Append(" up.y ").Append(head.up.y.ToString("0.00", CultureInfo.InvariantCulture));
            if (rig != null)
            {
                sb.Append("; play space '").Append(rig.name).Append("' local ").Append(V(rig.localPosition)).Append(" rot ").Append(V(rig.localRotation.eulerAngles))
                  .Append(", world up.y ").Append(rig.up.y.ToString("0.00", CultureInfo.InvariantCulture));
                if (rig.parent != null) sb.Append("; rig '").Append(rig.parent.name).Append("' at ").Append(V(rig.parent.position)).Append(" up.y ").Append(rig.parent.up.y.ToString("0.00", CultureInfo.InvariantCulture));
            }
            else sb.Append("; no play space");
            sb.Append("; correction ").Append(correcting ? "180 degrees about " + F(correctionAxis) + " for " + (Time.realtimeSinceStartup - correctedAt).ToString("0.0", CultureInfo.InvariantCulture) + " s" : "none");
            sb.Append("; rebuilds ").Append(Rebuilds).Append(", origin events ").Append(OriginEvents).Append(", app space changes ").Append(appSpaceChanges != null ? lastAppSpaces.ToString(CultureInfo.InvariantCulture) : "? (older base player)");
            if (describeSpaces != null && TestSource == null) sb.Append("; ").Append(Try(describeSpaces, "runtime spaces: ?"));
            return sb.ToString();
        }

        static string SpaceText(TrackingOriginModeFlags mode, bool localFloorExt, string api, bool allow)
        {
            switch (mode)
            {
                case TrackingOriginModeFlags.Device: return "LOCAL";
                case TrackingOriginModeFlags.Unbounded: return "UNBOUNDED";
                case TrackingOriginModeFlags.Floor:
                    if (localFloorExt || (api != null && api.StartsWith("1.1", StringComparison.Ordinal))) return "LOCAL_FLOOR (the runtime's)";
                    return allow ? "the plug-in's floor space, approximated from STAGE or LOCAL (XR_EXT_local_floor not enabled)"
                                 : "STAGE or the plug-in's floor approximation (XR_EXT_local_floor not enabled, recentering off)";
                default: return mode.ToString();
            }
        }

        static string SessionName(int s)
        {
            switch (s)
            {
                case -1: return "-";
                case 0: return "none yet";
                case 1: return "IDLE";
                case 2: return "READY";
                case 3: return "SYNCHRONIZED";
                case 4: return "VISIBLE";
                case 5: return "FOCUSED";
                case 6: return "STOPPING";
                case 7: return "LOSS_PENDING";
                case 8: return "EXITING";
                default: return s.ToString(CultureInfo.InvariantCulture);
            }
        }

        static T StaticProp<T>(Type t, string name, T fallback)
        {
            return Try(() =>
            {
                var p = t?.GetProperty(name, BindingFlags.Public | BindingFlags.Static);
                return p != null && p.GetValue(null) is T v ? v : fallback;
            }, fallback);
        }

        static T Try<T>(Func<T> f, T fallback)
        {
            try { return f(); } catch (Exception) { return fallback; }
        }

        static string V(Vector3 v) => string.Format(CultureInfo.InvariantCulture, "({0:0.00}, {1:0.00}, {2:0.00})", v.x, v.y, v.z);

        static string F(Vector3 v) => V(v);
    }
}
