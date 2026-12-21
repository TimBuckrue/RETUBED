using System;
using System.Collections;
using Footlong;
using UnityEngine;
using UnityEngine.XR;

namespace PortTest
{
    // -porttest-trackingguard (desktop): RecompTrackingGuard with a made-up head pose and a made-up runtime, on the real
    // player's play space. Every frame the probe checks what the player would see: the head's up vector in the world
    // (play space rotation x the head pose) must point up whenever the runtime vouches for the pose.
    //   invalid start     no device pose / a zero quaternion / an untracked upside-down pose: nothing is latched, no turn
    //   upside down       a tracked head in an upside-down space (1.3 m below the floor): turned upright in the same frame,
    //                     the head 1.3 m above the floor, the player facing the same way
    //   looking around    the player looks up, down, and around in the corrected space: the turn stays, the world stays up
    //   rebuilds          the runtime keeps answering upside down: the guard asks for rebuilds, a bounded number
    //   recenter          the runtime's space turns upright (a recenter): the turn comes off in the same frame, the play
    //                     space's rotation is as it was
    //   rebuild fixes it  upside down again, and the next rebuild gives an upright space: the turn comes off
    //   looking down      an upright space, the head pitched 80 degrees down: no turn; after a second a tilt EV
    //   tracking lost     an untracked, garbage pose mid-play: no change
    //   origin event      a tracking origin event writes the state line
    // Logs "[PortTest] trackingguard: <check>: PASS|FAIL ..." and "[PortTest] trackingguard: N passed, M failed".
    [DefaultExecutionOrder(31500)]   // after RecompTrackingGuard (31000): checks the frame as it will be drawn
    public sealed class RecompTrackingGuardProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-trackingguard") < 0) return;
            var go = new GameObject("PortTest.RecompTrackingGuardProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<RecompTrackingGuardProbe>();
        }

        int passed, failed;

        // the made-up runtime: a head pose in the runtime's real (upright) world, and whether the runtime's space is
        // upside down (then the pose it reports is turned 180 degrees about the world's X axis, as the logs showed)
        bool valid = true, tracked = true, spaceInverted, fixOnRebuild, zeroQuaternion;
        Vector3 realPosition = new Vector3(0.1f, 1.3f, 0.2f);
        Quaternion realRotation = Quaternion.Euler(0f, 30f, 0f);
        int rebuildCalls, uprightFromFrame = -1;
        bool alternate;          // every second reading is a headset turned over on a desk
        int alternateCalls;
        bool watching;
        int badFrames, watchedFrames;
        float worstUpY = 1f;

        static readonly Quaternion Flip = Quaternion.AngleAxis(180f, Vector3.right);

        RecompTrackingGuard.HeadSample Sample()
        {
            // a rebuild takes effect from the next frame, as the plug-in's does
            if (uprightFromFrame >= 0 && Time.frameCount >= uprightFromFrame) { spaceInverted = false; uprightFromFrame = -1; }
            var s = new RecompTrackingGuard.HeadSample
            {
                Valid = valid,
                Tracked = tracked,
                State = tracked ? InputTrackingState.Position | InputTrackingState.Rotation : InputTrackingState.None,
                Position = spaceInverted ? Flip * realPosition : realPosition,
                Rotation = spaceInverted ? Flip * realRotation : realRotation,
            };
            if (zeroQuaternion) s.Rotation = new Quaternion(0f, 0f, 0f, 0f);
            if (alternate && (alternateCalls++ & 1) == 1)
            {
                s.Rotation = Quaternion.Euler(10f, 30f, 170f);
                s.Position = new Vector3(0.3f, 0.75f, 0.2f);
            }
            return s;
        }

        string Rebuild()
        {
            rebuildCalls++;
            if (fixOnRebuild) uprightFromFrame = Time.frameCount + 1;
            return "probe runtime" + (fixOnRebuild ? " (now upright)" : " (still upside down)");
        }

        void Check(string name, bool ok, string detail)
        {
            if (ok) passed++; else failed++;
            Debug.Log($"[PortTest] trackingguard: {name}: {(ok ? "PASS" : "FAIL")} ({detail})");
        }

        static IEnumerator Frames(int n)
        {
            for (int i = 0; i < n; i++) yield return null;
        }

        static IEnumerator Seconds(float s)
        {
            float t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < s) yield return null;
        }

        // what the player sees this frame (after the guard ran)
        Vector3 SeenUp()
        {
            var rig = RecompTrackingGuard.Rig;
            var s = Sample();
            return rig != null ? rig.rotation * s.Rotation * Vector3.up : s.Rotation * Vector3.up;
        }

        void LateUpdate()
        {
            if (!watching || !valid || !tracked || zeroQuaternion) return;
            watchedFrames++;
            float y = SeenUp().y;
            if (y < worstUpY) worstUpY = y;
            if (y < 0f) badFrames++;
        }

        void Watch() { watching = true; badFrames = 0; watchedFrames = 0; worstUpY = 1f; }

        string Seen() => $"{watchedFrames} frames watched, {badFrames} with the world upside down, worst seen up.y {worstUpY:0.00}";

        IEnumerator Start()
        {
            float t0 = Time.realtimeSinceStartup;
            while (Singleton<Player>.I == null && Time.realtimeSinceStartup - t0 < 90f) yield return null;
            yield return Seconds(5f);
            var rig = RecompTrackingGuard.Rig;
            if (rig == null)
            {
                Check("set-up: the guard found the play space", false, "no play space");
                Debug.Log($"[PortTest] trackingguard: {passed} passed, {failed} failed");
                yield break;
            }
            Quaternion original = rig.localRotation;
            int corr0 = RecompTrackingGuard.Corrections, reb0 = RecompTrackingGuard.Rebuilds;
            RecompTrackingGuard.TestRebuild = Rebuild;
            RecompTrackingGuard.TestSource = Sample;

            // invalid start
            valid = false; spaceInverted = true;
            yield return Frames(10);
            valid = true; zeroQuaternion = true;
            yield return Frames(10);
            zeroQuaternion = false; tracked = false;
            yield return Frames(10);
            Check("invalid start: nothing latched from a pose the runtime does not vouch for",
                !RecompTrackingGuard.Correcting && RecompTrackingGuard.Corrections == corr0 && RecompTrackingGuard.Rebuilds == reb0 && Quaternion.Angle(rig.localRotation, original) < 0.01f,
                $"correcting {RecompTrackingGuard.Correcting}, turns {RecompTrackingGuard.Corrections - corr0}, rebuilds {RecompTrackingGuard.Rebuilds - reb0}");

            // upside down at start: the first tracked pose
            Watch();
            tracked = true;
            yield return Frames(3);
            // the player keeps facing where the runtime's space says they face (the rig's own yaw is the game's)
            Quaternion rigParent = rig.parent != null ? rig.parent.rotation : Quaternion.identity;
            Vector3 head = rig.rotation * Sample().Position;
            Vector3 fwd = rig.rotation * Sample().Rotation * Vector3.forward;
            Vector3 rawFwd = rigParent * original * Sample().Rotation * Vector3.forward;
            float facing = Vector3.Angle(new Vector3(fwd.x, 0f, fwd.z), new Vector3(rawFwd.x, 0f, rawFwd.z));
            Check("upside down: turned upright in the same frame, head above the floor, facing kept",
                RecompTrackingGuard.Correcting && badFrames == 0 && head.y > 1.2f && facing < 1f,
                $"{Seen()}; head {head.y:0.00} m above the play space origin, facing off by {facing:0.0} degrees");

            // looking around in the corrected space
            Watch();
            for (int i = 0; i < 60; i++)
            {
                realRotation = Quaternion.Euler(Mathf.Sin(i * 0.2f) * 75f, 30f + i * 4f, Mathf.Cos(i * 0.3f) * 20f);
                yield return null;
            }
            realRotation = Quaternion.Euler(0f, 30f, 0f);
            yield return null;
            Check("looking around: the turn stays and the world stays up", RecompTrackingGuard.Correcting && badFrames == 0, Seen());

            // the runtime keeps answering upside down: bounded rebuilds
            yield return Seconds(2.5f);
            int calls = rebuildCalls;
            Check("rebuilds: asked again while it stays upside down, a bounded number", calls >= 2 && calls <= 4 && RecompTrackingGuard.Correcting && badFrames == 0,
                $"{calls} rebuild calls in about 3 s; {Seen()}");

            // a runtime recenter: its space turns upright
            spaceInverted = false;
            yield return Frames(2);
            Check("recenter: the turn comes off in the same frame, the play space as it was",
                !RecompTrackingGuard.Correcting && Quaternion.Angle(rig.localRotation, original) < 0.01f && badFrames == 0,
                $"correcting {RecompTrackingGuard.Correcting}, play space off by {Quaternion.Angle(rig.localRotation, original):0.00} degrees; {Seen()}");

            // upside down again; the next rebuild gives an upright space
            yield return Frames(5);
            rebuildCalls = 0;
            fixOnRebuild = true;
            spaceInverted = true;
            yield return Frames(2);
            bool onAgain = RecompTrackingGuard.Correcting;
            yield return Seconds(0.6f);
            Check("rebuild fixes it: turned while upside down, off once the rebuild answers upright",
                onAgain && rebuildCalls >= 1 && !spaceInverted && !RecompTrackingGuard.Correcting && Quaternion.Angle(rig.localRotation, original) < 0.01f && badFrames == 0,
                $"turned {onAgain}, rebuild calls {rebuildCalls}, correcting now {RecompTrackingGuard.Correcting}; {Seen()}");
            fixOnRebuild = false;

            // an upright space, the player looks down at the floor
            int tilt0 = RecompTrackingGuard.TiltEvents, corr1 = RecompTrackingGuard.Corrections;
            realRotation = Quaternion.Euler(80f, 30f, 0f);
            yield return Seconds(1.4f);
            Check("looking down: no turn; a tilt EV after a second over 60 degrees",
                !RecompTrackingGuard.Correcting && RecompTrackingGuard.Corrections == corr1 && RecompTrackingGuard.TiltEvents == tilt0 + 1,
                $"turns {RecompTrackingGuard.Corrections - corr1}, tilt events {RecompTrackingGuard.TiltEvents - tilt0}");
            realRotation = Quaternion.Euler(0f, 30f, 0f);
            yield return Frames(3);

            // a headset turned over above the floor (set down on its top, turned in the hands): its up vector points down
            // as in an upside-down space, but it is above the floor. Nothing is turned and nothing is rebuilt.
            int corr2 = RecompTrackingGuard.Corrections, notes0 = RecompTrackingGuard.TurnedOverNotes;
            rebuildCalls = 0;
            Watch();
            watching = false;                                   // the world is not what is checked here
            realRotation = Quaternion.Euler(10f, 30f, 170f);
            realPosition = new Vector3(0.3f, 0.75f, 0.2f);      // on a desk
            yield return Seconds(0.6f);
            bool heldOff = !RecompTrackingGuard.Correcting && RecompTrackingGuard.Corrections == corr2 && rebuildCalls == 0 && Quaternion.Angle(rig.localRotation, original) < 0.01f;
            int notes = RecompTrackingGuard.TurnedOverNotes - notes0;
            realRotation = Quaternion.Euler(0f, 30f, 0f);       // picked up and put on
            realPosition = new Vector3(0.1f, 1.3f, 0.2f);
            yield return Frames(3);
            Check("turned-over headset above the floor: no turn, no rebuild, said once",
                heldOff && notes == 1 && !RecompTrackingGuard.Correcting,
                $"turns {RecompTrackingGuard.Corrections - corr2}, rebuild calls {rebuildCalls}, notes {notes}, play space off by {Quaternion.Angle(rig.localRotation, original):0.00} degrees");

            // the headset is off and the session has no focus: every other reading is the live pose (upright), the ones
            // between are the pose it had when the focus went (turned over). Seen in a player's log; said once, not every frame.
            yield return Seconds(RecompTrackingGuard.UprightAgainSeconds + 0.2f);   // upright long enough: a new turn-over is said again
            int notes1 = RecompTrackingGuard.TurnedOverNotes, corr3 = RecompTrackingGuard.Corrections;
            alternate = true;
            yield return Seconds(0.8f);
            alternate = false;
            int alternating = RecompTrackingGuard.TurnedOverNotes - notes1;
            yield return Frames(3);
            Check("two readings alternating (upright, turned over): said once, no turn",
                alternating == 1 && RecompTrackingGuard.Corrections == corr3 && !RecompTrackingGuard.Correcting,
                $"notes {alternating}, turns {RecompTrackingGuard.Corrections - corr3}");
            watching = true;

            // a level: the game's menu centering is never called there (it would teleport the player)
            int menu0 = RecompTrackingGuard.MenuRecenters;
            RecompTrackingGuard.SimulateMenuRecenter("probe: in a level");
            yield return Frames(5);
            Check("menu centering: not called in a level", RecompTrackingGuard.MenuRecenters == menu0, $"calls {RecompTrackingGuard.MenuRecenters - menu0}");

            // tracking lost mid-play, with a garbage upside-down pose
            tracked = false; spaceInverted = true;
            yield return Frames(20);
            Check("tracking lost: an untracked pose changes nothing", !RecompTrackingGuard.Correcting && RecompTrackingGuard.Corrections == corr1,
                $"correcting {RecompTrackingGuard.Correcting}");
            tracked = true; spaceInverted = false;
            yield return Frames(3);

            // a tracking origin event
            int lines0 = RecompTrackingGuard.StateLines;
            RecompTrackingGuard.SimulateOriginEvent("probe: tracking origin updated");
            yield return Seconds(0.3f);
            Check("origin event: the state line is written", RecompTrackingGuard.StateLines == lines0 + 1, $"state lines {RecompTrackingGuard.StateLines - lines0}");

            watching = false;
            RecompTrackingGuard.TestSource = null;
            RecompTrackingGuard.TestRebuild = null;
            RecompTrackingGuard.ResetForTest();
            Check("clean-up: the play space as it was", Quaternion.Angle(rig.localRotation, original) < 0.01f, $"off by {Quaternion.Angle(rig.localRotation, original):0.00} degrees");
            Debug.Log($"[PortTest] trackingguard: {passed} passed, {failed} failed");
        }
    }
}
