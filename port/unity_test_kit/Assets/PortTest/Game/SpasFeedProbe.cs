using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using Footlong;
using Footlong.Content;
using Footlong.FirearmModules;
using UnityEngine;

namespace PortTest
{
    // -porttest-spasfeed (desktop, Hub; on request): a measurement of the SPAS-12's feeding in semi-automatic, for a
    // player's report of frequent failures to feed (buckshot, a 120 Hz headset, the left hand on the pump).
    //
    // What decides a feed (read from the v200609 machine code): the bolt moves per rendered frame by Time.deltaTime, in one
    // step up to 10 ms, two halves from 10 to 20 ms, then 10 ms steps (so 72 and 90 Hz step finer than 100 to 120 Hz).
    // On the closing stroke each breech loads from the carrier only in the ONE step where the bolt crosses the breech's
    // ConnectedLoadThreshold (prev >= threshold >= cur, empty chamber, connected round holder), and only if the carrier's
    // animPosNrm at that update's end lies in the round carrier's chamberableAnimationRange. No second try in the stroke.
    // Time.deltaTime is capped at Time.maximumDeltaTime, which the game sets to twice the physics step (1 / refresh).
    // On the rearward stroke the hold-open snaps the bolt while the carrier is empty (the earlier lead, still logged).
    //
    // Rates. A rate is a display rate and a frame rate ("120Hz/60fps"): the physics step 1/display
    // (TimeManager.FixedUnscaledDeltaTime, Time.fixedDeltaTime), the deltaTime cap twice that, and the frame rate as
    // Application.targetFrameRate (VSync off). A frame rate below the display's is a game under the runtime's reprojection
    // (half rate): during each shot every frame is given exactly 1/fps. Something on the desktop rig puts the monitor's
    // step back every frame (the first run logged 6.06 ms and 12.1 ms at every rate), so a helper (SpasFeedRateHold) applies the rate again
    // in every LateUpdate (after every Update, before the next frame's deltaTime is computed) and counts how often it found
    // it changed. Each rate logs the measured fps, physics steps per second, step, cap, and that count; a rate the desktop
    // does not reach is said so.
    //
    // Uneven frames. A frame's length is set with Time.captureDeltaTime, written after that frame's Updates for the next
    // frame (the bolt's Time.deltaTime is then exactly that value), and put back to 0 after it. Every logged frame shows the
    // deltaTime the bolt really got, so a long frame's real place in the cycle is in the log. Lengths are kept within the
    // game's cap (twice the step), since a headset's longer frame is cut to the cap by the game too.
    //   sweep      one long frame per shot, 1.5 times the step and the cap (2 times), placed on frame j of the cycle
    //              (j 0: the shot's own frame, with the trigger-pull frames before it; j 1, 2, ...: the frames after) for
    //              every j up to about 0.2 s; each j repeated -porttest-spasfeed-sweeprepeat times (default 2)
    //   jitter     every frame's length drawn from a seeded range of plus or minus 10, 20, and 40 percent
    //   drop       one frame in every 5 twice as long (a dropped frame)
    //   halfrate   even half rate under reprojection: 72Hz/36fps, 90Hz/45fps, 120Hz/60fps
    //   alternate  single and double frames alternating (a game falling in and out of reprojection)
    // Hands (buckshot, every hand rate): free; pump still; pump moving (3 mm sway and a 10 mm pull back under recoil);
    // pump press (the Secondary button held 0.15 s from the third shot of each tube); other grip.
    // Table: every 12 gauge round the SPAS-12's chamber accepts (from the content), free, at the desktop rate and every
    // table rate (half rates included), -porttest-spasfeed-tabletubes tubes each (default 2), printed as a round by rate
    // table at the end. Controls: the USAS12 (box-fed 12 gauge self-loader) and the M4A1, one magazine per rate.
    //
    // Readying as a player readies it. The SPAS-12's Quick-Safety is its action lock (SPASActionLock): at its fire
    // position the bolt handle cannot move the bolt from closed; a falling hammer puts it to safe, the carrier rising puts
    // it to fire. So: the tube filled (Magazine.LoadWithRound, each shell its own RoundData); if the lock is at fire, A/X
    // with the right hand sets it to safe; the crossbolt safety off with B/Y; the left hand takes the pump into pump mode
    // with its button (each step waiting on the pump's own state), racks it, and takes it back to semi; the safeties off
    // by hand. A readying that does not chamber by hand is logged (NOT BY HAND) and the gun loaded as the spawner loads
    // one; it is not counted as a failure, since the measurement goes on, and the READYING line counts them. Later tubes chamber by the carrier's hold-open release with the bolt
    // locked open. After a failure to feed the gun is cleared the same way and the tube goes on, so each case has a real
    // count. One CYCLE line per shot: the load crossing (prev and cur bolt position, the carrier's animPosNrm there, its
    // deltaTime, whether the shell was taken) and the long frames. Failures (the first 6 per case) and a sample of good
    // cycles: every frame. Once per gun: the breeches' ConnectedLoadThreshold, chamberableAnimationRange, the hold-open
    // positions; once per gun from a fed cycle: the carrier's animation against bolt position on the closing stroke.
    // Plan: -porttest-spasfeed-plan, a comma list run in its order (default
    // floor,hands,sweep,jitter,drop,halfrate,alternate,table,controls). Rates ("D" or "D/F"): -porttest-spasfeed-handrates
    // (default 72,90,120,144), -porttest-spasfeed-unevenrates (sweep, jitter, drop, alternate; default 72,90,120),
    // -porttest-spasfeed-halfrates (default 72/36,90/45,120/60), -porttest-spasfeed-rates (table and controls; default
    // 72,90,120,144,72/36,90/45,120/60). Sizes: -porttest-spasfeed-tubes (hands, 20), -porttest-spasfeed-jittertubes (per
    // jitter width, half rate, and alternate case, 20), -porttest-spasfeed-droptubes (10), -porttest-spasfeed-sweeprepeat
    // (2), -porttest-spasfeed-tabletubes (2).
    // Repair #586 (on by default since RETUBED 0.3.1; -carrier-feed-at-crossing off turns it off): -porttest-spasfeed-crossing
    // off|on|both sets PortCarrierCrossing.On for each case (both: every case twice, off then on, named "[586 off]" and
    // "[586 on]"; a sweep's schedule is used up by its first run); without it the repair stays as the command line left it. Every
    // case logs the repair's state and how many loads it allowed (RescueCount), every CYCLE line its loads in that shot.
    // Read by reflection, so the probe runs on a Footlong without the repair too (it says so).
    // One check only: buckshot feeds every shot, free, at the desktop's own rate. Logs "[PortTest] spasfeed: N passed, M failed".
    public sealed class SpasFeedProbe : NewBuildProbe
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void InstallMe() => Install<SpasFeedProbe>("-porttest-spasfeed");

        protected override string Tag => "spasfeed";
        Gun g;
        SpasFeedRateHold hold;
        float origFixed, origMaxDelta, origFixedUnscaled;
        int origTarget, origVsync;

        protected override void Cleanup()
        {
            Time.captureDeltaTime = 0f;
            if (hold != null) hold.display = 0;
            DropAll();
            StopShots();
            DestroyGun(g);
            RestoreRate();
        }

        static string Arg(string name, string def)
        {
            var a = Environment.GetCommandLineArgs();
            int i = Array.IndexOf(a, name);
            return i >= 0 && i + 1 < a.Length ? a[i + 1] : def;
        }
        static int ArgInt(string name, int def) => int.TryParse(Arg(name, def.ToString()), out var v) ? v : def;

        // a rate: display Hz and frame rate; 0/0 is the desktop's own
        struct RateSpec
        {
            public int display, fps;
            public string Label => display <= 0 ? "desktop" : $"{display}Hz/{fps}fps";
        }
        static List<RateSpec> ArgRates(string name, string def)
        {
            var list = new List<RateSpec>();
            foreach (var x in Arg(name, def).Split(','))
            {
                var p = x.Trim().Split('/');
                if (!int.TryParse(p[0], out var d) || d <= 0) continue;
                int f = p.Length > 1 && int.TryParse(p[1], out var ff) && ff > 0 ? ff : d;
                list.Add(new RateSpec { display = d, fps = f });
            }
            return list;
        }

        // ---------------------------------------------------------------- frame rate and physics step

        void SaveRate()
        {
            origFixed = Time.fixedDeltaTime; origMaxDelta = Time.maximumDeltaTime; origFixedUnscaled = TimeManager.FixedUnscaledDeltaTime;
            origTarget = Application.targetFrameRate; origVsync = QualitySettings.vSyncCount;
        }

        void RestoreRate()
        {
            if (hold != null) hold.display = 0;
            try
            {
                Time.captureDeltaTime = 0f;
                Application.targetFrameRate = origTarget; QualitySettings.vSyncCount = origVsync;
                SetFixedUnscaled(origFixedUnscaled); Time.fixedDeltaTime = origFixed; Time.maximumDeltaTime = origMaxDelta;
            }
            catch (Exception) { }
        }

        static void SetFixedUnscaled(float v) => SpasFeedRateHold.SetFixedUnscaled(v);

        RateSpec cur;
        float curStep;   // the display's step (the physics step); 0 at the desktop's own rate
        float curFrame;  // the frame's length at this frame rate

        IEnumerator SetRate(RateSpec rate, Action<string> result)
        {
            if (rate.display <= 0) RestoreRate();
            else
            {
                QualitySettings.vSyncCount = 0;
                Application.targetFrameRate = rate.fps;
                hold.display = rate.display;
                hold.Apply();
            }
            cur = rate;
            yield return Wait(0.5f);
            hold.resets = 0;
            int f0 = Time.frameCount, s0 = hold.fixedSteps; float t0 = Time.realtimeSinceStartup;
            float dtSum = 0f, dtMax = 0f; int n = 0;
            while (Time.realtimeSinceStartup - t0 < 2f) { yield return null; dtSum += Time.deltaTime; dtMax = Mathf.Max(dtMax, Time.deltaTime); n++; }
            float dt = Time.realtimeSinceStartup - t0;
            float fps = (Time.frameCount - f0) / dt, steps = (hold.fixedSteps - s0) / dt;
            curStep = rate.display > 0 ? 1f / rate.display : 0f;
            curFrame = rate.display > 0 ? 1f / rate.fps : (n > 0 ? dtSum / n : 0f);
            string reached = rate.display <= 0 ? "" : fps < rate.fps * 0.9f ? $"; the desktop does NOT reach {rate.fps} fps (measured {fps:F0}; frames in shots are given 1/{rate.fps} s regardless)" : "";
            result($"asked {(rate.display <= 0 ? "the desktop's own rate" : $"a {rate.display} Hz display at {rate.fps} fps")}; measured {fps:F1} fps, {steps:F1} physics steps/s, Time.deltaTime mean {(n > 0 ? dtSum / n * 1000f : 0f):F2} ms max {dtMax * 1000f:F2} ms; fixedDeltaTime {Time.fixedDeltaTime * 1000f:F2} ms, TimeManager.FixedUnscaledDeltaTime {TimeManager.FixedUnscaledDeltaTime * 1000f:F2} ms, deltaTime cap (maximumDeltaTime) {Time.maximumDeltaTime * 1000f:F2} ms, VSync {QualitySettings.vSyncCount}, target {Application.targetFrameRate}; found put back by something else {hold.resets} times in {n} frames (applied again each frame){reached}");
        }

        // ---------------------------------------------------------------- the SPAS-12's parts

        SPASPumpHandle pump; MagazineCarrierLifter carrier; Magazine tube; CyclicBoltHandle pumpBoltHandle; GrabPoint pumpGrip;
        SPASActionLock actionLock;
        float unlock;

        static float PumpPos(SPASPumpHandle p) => p == null ? -1f : Get<float>(p, "_posNrm");
        float AnimPos() => carrier != null ? Get<float>(carrier, "animPosNrm") : -1f;

        void FindParts()
        {
            pump = g.go.GetComponentInChildren<SPASPumpHandle>(true);
            carrier = g.go.GetComponentsInChildren<MagazineCarrierLifter>(true).FirstOrDefault();
            tube = g.go.GetComponentsInChildren<Magazine>(true).FirstOrDefault(m => m.IsInternal);
            actionLock = g.go.GetComponentInChildren<SPASActionLock>(true);
            pumpBoltHandle = pump != null ? Get(pump, "_boltHandle") as CyclicBoltHandle : null;
            pumpGrip = pump != null ? Get(pump, "_grabPoint") as GrabPoint : null;
            unlock = pump != null ? Get<float>(pump, "_unlockMovement") : 0f;
        }

        string LockState()
        {
            if (actionLock == null) return "no action lock";
            try
            {
                var fs = TryGet(actionLock, "_forceSafeAnimation");
                return $"action lock '{actionLock.Selector.Name}' at {actionLock.Selector.PosNrm:F2} (locked {actionLock.IsLocked}; force-safe by {(fs != null ? TryGet(fs, "ComponentType") : "?")})";
            }
            catch (Exception e) { return "action lock unreadable: " + Ex(e); }
        }

        IEnumerator PressRight(bool primary)
        {
            if (primary) SetPrimary(Footlong.Input.XRHand.Right, true); else SetSecondary(Footlong.Input.XRHand.Right, true);
            yield return Wait(0.15f);
            if (primary) SetPrimary(Footlong.Input.XRHand.Right, false); else SetSecondary(Footlong.Input.XRHand.Right, false);
            yield return Wait(0.35f);
        }

        // the pump into pump mode (toPump) or back to semi by the left hand with its button
        string lastSlide = "";
        IEnumerator PumpMode(bool toPump)
        {
            var dir = pumpBoltHandle.transform.parent.TransformDirection(pumpBoltHandle.CycleDirection).normalized;
            yield return SlidePump(pump, pumpGrip, toPump ? dir : -dir, toPump ? unlock * 1.3f + 0.005f : 1.5f * (unlock * 1.3f + 0.005f), toPump, x => lastSlide = x);
            Drop(Footlong.Input.XRHand.Left);
            yield return Wait(0.3f);
            if (!HeldRight(g)) yield return HoldRight(g);
        }

        // readied or cleared as a player does it: the action lock to safe with A/X if it is at fire, pump mode, one rack
        // of the pump by the left hand, back to semi, the safeties off by hand
        IEnumerator ChamberByPump(string label, bool firstReady, Action<bool> result)
        {
            if (!HeldRight(g)) yield return HoldRight(g);
            string lock0 = LockState();
            int unlockPresses = 0;
            while (actionLock != null && actionLock.IsLocked && unlockPresses < 3) { unlockPresses++; yield return PressRight(true); }
            string lock1 = LockState();
            // the crossbolt safety off before the rack, as in the spas probe's pump-mode rack (which works): the run of
            // 429b732 racked with it on and the bolt stopped at 0.10 every time
            int crossPresses = 0;
            foreach (var si in g.go.GetComponentsInChildren<FCGSelectorInteraction>(true))
            {
                if (Get<bool>(si, "_usesAlternativeInput")) continue;
                for (int i = 0; i < 3 && SelectorSafe(si.Selector); i++) { crossPresses++; yield return PressRight(false); }
            }
            yield return PumpMode(true);
            bool inPump = PumpPos(pump) >= 0.9f;
            string slideIn = lastSlide;
            string rack = "";
            yield return CycleBoltByHand(g.fa, s => rack = s);
            if (!HeldRight(g)) yield return HoldRight(g);
            bool live = LiveChambered(g.fa);
            yield return PumpMode(false);
            bool semi = PumpPos(pump) < 0.01f;
            bool ok = inPump && live && semi && LiveChambered(g.fa);
            string what = $"{label}: {(firstReady ? "readied" : "cleared")} by working the action (the action lock to safe, pump mode, a rack, back to semi)";
            string detail = $"before {lock0}; A/X x{unlockPresses} -> {lock1}; crossbolt B/Y x{crossPresses} ({Selectors(g.fa)}); pump mode {inPump} ({slideIn}), live after the rack {live}, back in semi {semi} ({lastSlide}); {rack}; after {LockState()}";
            readyTotal++;
            if (ok) { readyByHand++; Log($"INFO {what}: {detail}"); }
            else
            {
                if (!LiveChambered(g.fa) && g.roundDef != null) LoadEachChamber(g.fa, g.roundDef);
                if (!g.fa.IsCocked()) g.fa.SetHammerCocked(true);
                if (PumpPos(pump) >= 0.01f) yield return PumpMode(false);
                // not counted as a failure: this probe measures feeding, and the measurement goes on from a gun loaded
                // as the spawner loads one; the count is in the run's READYING line
                Log($"INFO {what}: NOT BY HAND ({detail}); FALLBACK, not counted: chamber loaded and cocked as the spawner does: {FireState(g.fa)}");
            }
            if (g.fa.IsSafetyEngaged()) yield return SafetyByHand(g, label, false);
            result(ok);
        }

        int readyTotal, readyByHand;

        static bool SelectorSafe(FireControlGroup.FCGSelector s)
        {
            try { return s.CurPosition.Type == FireControlGroup.SelectorPositionType.Safe; } catch (Exception) { return false; }
        }

        void FillTube(ItemDef round)
        {
            for (int i = 0; i < 64 && tube.RoundCount() > 0; i++) tube.RemoveRound(0);
            tube.LoadWithRound(round);
        }

        // ---------------------------------------------------------------- the carrier's geometry

        float grabAt = -1f, holdRear = -1f, holdFwd = -1f, loadThr = -1f;
        Vector2 chamberable = new Vector2(-1f, -1f);
        bool animTableLogged;

        string Geometry()
        {
            grabAt = holdRear = holdFwd = loadThr = -1f; chamberable = new Vector2(-1f, -1f);
            animTableLogged = false;
            float resetAt = -1f;
            var rc = carrier != null ? TryGet(carrier, "roundCarriers") as Array : null;
            var c0 = rc != null && rc.Length > 0 ? rc.GetValue(0) : null;
            if (c0 != null) { grabAt = Get<float>(c0, "grabsRoundAtBoltPos"); resetAt = Get<float>(c0, "roundGrabResetBoltPos"); chamberable = Get<Vector2>(c0, "chamberableAnimationRange"); }
            var rear = carrier != null ? TryGet(carrier, "_holdOpenCyclicEventRearward") : null;
            var fwd = carrier != null ? TryGet(carrier, "_holdOpenCyclicEventForward") : null;
            if (rear != null) holdRear = Get<float>(rear, "PosNrm");
            if (fwd != null) holdFwd = Get<float>(fwd, "PosNrm");
            var bolt = g.fa.GetCyclicBolt(0);
            var br = new List<string>();
            try
            {
                var bc = bolt.Breeches;
                for (int i = 0; i < bc.Count; i++)
                {
                    var b = bc[i];
                    float thr = b.HasConnectedRoundHolder ? b.ConnectedLoadThreshold : -1f;
                    if (i == 0) loadThr = thr;
                    br.Add($"breech {i}: connected round holder {b.HasConnectedRoundHolder}, ConnectedLoadThreshold {thr:F4}");
                }
            }
            catch (Exception e) { br.Add("breeches unreadable: " + Ex(e)); }
            string order = holdRear >= 0f && grabAt >= 0f ? (holdRear < grabAt ? "the rearward hold-open sits BEFORE the grab" : "the rearward hold-open sits at or past the grab") : "order unknown";
            return $"round carriers {(rc != null ? rc.Length : 0)}; roundCarriers[0].grabsRoundAtBoltPos {grabAt:F4}, roundGrabResetBoltPos {resetAt:F4}, chamberableAnimationRange {chamberable.x:F2} to {chamberable.y:F2}; hold-open rearward {holdRear:F4} ({(rear != null ? TryGet(rear, "Direction") : "none")}), forward {holdFwd:F4} ({(fwd != null ? TryGet(fwd, "Direction") : "none")}); {order}; {string.Join("; ", br)}; bolt cycle {bolt.CycleLengthMeters * 1000f:F1} mm; {LockState()}";
        }

        int CarrierShells()
        {
            var rc = carrier != null ? TryGet(carrier, "roundCarriers") as Array : null;
            return rc == null ? -1 : rc.Cast<object>().Count(x => x != null && x.GetType().GetMethod("HasRound")?.Invoke(x, null) is bool hr && hr);
        }

        string CarrierState()
        {
            if (carrier == null) return "no carrier";
            var rc = TryGet(carrier, "roundCarriers") as Array;
            string rcs = rc == null ? "?" : string.Join(",", rc.Cast<object>().Select(x => $"grab disconnected {TryGet(x, "magazineGrabDisconnected")} round {(x != null && x.GetType().GetMethod("HasRound")?.Invoke(x, null) is bool hr && hr)}"));
            return $"carrier {carrier.CarrierPosNrm:F2} anim {AnimPos():F3} highest {carrier.HighestCarrierPosNrm:F2} hold-open {carrier.HoldOpenMechanicallyEngaged()} at {carrier.GetHoldOpenPos():F2} ({rcs})";
        }

        // ---------------------------------------------------------------- uneven frames

        sealed class Pert
        {
            public string kind = "even"; public float mult, width; public int j = -1, every; public System.Random rng;
            public string Name => kind == "sweep" ? $"long {mult:F1}x at frame {j}" : kind == "jitter" ? $"jitter +-{width * 100f:F0}%" : kind == "drop" ? $"a {mult:F0}x frame every {every}" : kind == "alternate" ? "single and double frames alternating" : "even";
            // the next frame's length in display steps; 0: the frame rate's own length
            public float Next(bool shotSeen, int relNext)
            {
                switch (kind)
                {
                    case "sweep": return (j == 0 && !shotSeen) || (shotSeen && relNext == j) ? mult : 0f;
                    case "jitter": return 1f + width * (float)(rng.NextDouble() * 2.0 - 1.0);
                    case "drop": return (Time.frameCount + 1) % every == 0 ? mult : 0f;
                    case "alternate": return (Time.frameCount + 1) % 2 == 0 ? 2f : 1f;
                    default: return 0f;
                }
            }
        }

        // ---------------------------------------------------------------- one shot

        sealed class ShotRec
        {
            public bool fired, fed, carrierHadShell, snapBeforeGrab, snapRear, pressed, crossed, taken;
            public float boltMax, carrierHigh, toClosed = -1f, frameMax, frameMean, frameSum;
            public float crossPrev = -1f, crossCur = -1f, crossAnim = -1f, crossDt = -1f;
            public int frames, longFrames, shellsBefore, shellsAfter;
            public string trace, longAt = "", pert = "even";
            public int sweepJ = -1; public float sweepMult;
            public int rescued = -1;
        }

        Vector3 leftBase; Quaternion leftRot; bool leftMoving, pressThisShot; float lastShotAt = -10f;
        void MoveLeftHand()
        {
            if (!leftMoving || pumpBoltHandle == null) return;
            var dir = pumpBoltHandle.transform.parent.TransformDirection(pumpBoltHandle.CycleDirection).normalized;
            float t = Time.realtimeSinceStartup;
            float sway = 0.003f * Mathf.Sin(t * 2f * Mathf.PI * 1.5f);
            float recoil = 0.010f * Mathf.Exp(-(t - lastShotAt) / 0.2f);
            PutController(Footlong.Input.XRHand.Left, leftBase + dir * (sway + recoil), leftRot);
        }

        IEnumerator Shot(Pert p, Action<ShotRec> result)
        {
            p = p ?? new Pert();
            var r = new ShotRec { pressed = pressThisShot, pert = p.Name, sweepJ = p.kind == "sweep" ? p.j : -1, sweepMult = p.mult, shellsBefore = tube != null ? tube.RoundCount() : RoundsLoaded(g) };
            var bolt = g.fa.GetCyclicBolt(0);
            int rescuesBefore = RescueCount();
            var tr = new StringBuilder();
            int before = Shots(g.fa);
            float t0 = Time.realtimeSinceStartup, shotAt = -1f, closedAt = -1f, stillSince = -1f;
            var frames = new List<float>();
            bool opened = false;
            int frame = 0, fs = -1;
            float lastPos = bolt.PosNrm;
            var closing = new List<string>();
            try
            {
                while (true)
                {
                    float now = Time.realtimeSinceStartup;
                    if (shotAt < 0f)
                    {
                        input.rightTrigger_raw = Mathf.Clamp01((now - t0) / 0.1f);
                        if (now - t0 > 1.0f) break;
                    }
                    else input.rightTrigger_raw = 0f;
                    if (pressThisShot) input.leftSecondaryButton_raw = shotAt >= 0f && now - shotAt < 0.15f;
                    MoveLeftHand();
                    // the next frame's length: the perturbation's, else the frame rate's own (exact), within the cap
                    float len = 0f;
                    if (curStep > 0f)
                    {
                        float m = p.Next(fs >= 0, fs >= 0 ? frame + 1 - fs : 0);
                        len = Mathf.Min(2f * curStep, m > 0f ? m * curStep : curFrame);
                    }
                    Time.captureDeltaTime = len;
                    yield return null;
                    Time.captureDeltaTime = 0f;
                    frame++;
                    if (shotAt < 0f && Shots(g.fa) > before) { shotAt = Time.realtimeSinceStartup; lastShotAt = shotAt; r.fired = true; fs = frame; }
                    if (shotAt >= 0f)
                    {
                        float dt = Time.deltaTime;
                        frames.Add(dt);
                        r.frameSum += dt; r.frames++;
                        int rel = frame - fs;
                        float pos = bolt.PosNrm;
                        if (curFrame > 0f && dt > 1.25f * curFrame) { r.longFrames++; r.longAt += $"{(r.longAt.Length > 0 ? "," : "")}f{rel}={dt * 1000f:F1}ms@{lastPos:F3}->{pos:F3}"; }
                        r.boltMax = Mathf.Max(r.boltMax, pos);
                        if (pos > 0.1f) opened = true;
                        int shells = CarrierShells();
                        if (carrier != null) { r.carrierHigh = Mathf.Max(r.carrierHigh, carrier.HighestCarrierPosNrm); if (shells > 0) r.carrierHadShell = true; }
                        bool engaged = carrier != null && carrier.GetHoldOpenPos() > 0.5f;
                        bool snapR = engaged && holdRear >= 0f && Mathf.Abs(pos - holdRear) < 1e-4f && lastPos <= holdRear + 1e-4f;
                        bool snapF = engaged && holdFwd >= 0f && Mathf.Abs(pos - holdFwd) < 1e-4f && lastPos > holdFwd + 1e-4f;
                        if (snapR) { r.snapRear = true; if (shells <= 0 && (grabAt < 0f || holdRear < grabAt)) r.snapBeforeGrab = true; }
                        // the load crossing: the one closing update that passes the breech's threshold
                        float anim = AnimPos();
                        if (!r.crossed && opened && loadThr >= 0f && lastPos >= loadThr && pos <= loadThr && pos < lastPos)
                        {
                            r.crossed = true; r.crossPrev = lastPos; r.crossCur = pos; r.crossAnim = anim; r.crossDt = dt;
                            r.taken = LiveChambered(g.fa);
                        }
                        if (opened && pos < lastPos && !animTableLogged) closing.Add($"{pos:F3}:{anim:F2}");
                        if (tr.Length < 60000)
                            tr.Append($"\n    f{rel} deltaTime {dt * 1000f:F2} ms (unscaled {Time.unscaledDeltaTime * 1000f:F2}): bolt {bolt.PosNrmPrev:F4}->{pos:F4} (last seen {lastPos:F4}) vel {bolt.VelNrm:F2}/s{(snapR ? " SNAP at the rearward hold-open" : "")}{(snapF ? " SNAP at the forward hold-open" : "")}; carrier shells {shells}; anim {anim:F3}; hold-open pos {(carrier != null ? carrier.GetHoldOpenPos() : -1f):F2}; Secondary {input.leftSecondaryButton_raw}; {CarrierState()}; gas port {(g.fa.GetBarrels()?[0]?.gasPortFactor ?? -1f):F2}; pump {PumpPos(pump):F2}; {Selectors(g.fa)}; shells {(tube != null ? tube.RoundCount() : RoundsLoaded(g))}; chambers {Chambers(g.fa)}");
                        lastPos = pos;
                        bool closed = pos < 0.01f;
                        if (opened && closed && closedAt < 0f) closedAt = Time.realtimeSinceStartup;
                        if (closed) { if (stillSince < 0f) stillSince = Time.realtimeSinceStartup; } else stillSince = -1f;
                        if ((opened || Time.realtimeSinceStartup - shotAt > 0.3f) && stillSince > 0f && Time.realtimeSinceStartup - stillSince > 0.15f) break;
                        if (Time.realtimeSinceStartup - shotAt > 1.5f) break;
                    }
                }
            }
            finally { Time.captureDeltaTime = 0f; }
            input.rightTrigger_raw = 0f;
            if (pressThisShot) input.leftSecondaryButton_raw = false;
            yield return Wait(0.15f);
            r.fed = LiveChambered(g.fa);
            if (!animTableLogged && r.fed && closing.Count > 3 && carrier != null)
            {
                animTableLogged = true;
                Log($"INFO the carrier's animation on the closing stroke (bolt position:animPosNrm, one fed cycle at {cur.Label}): {string.Join(" ", closing)}");
            }
            r.toClosed = closedAt > 0f && shotAt > 0f ? closedAt - shotAt : -1f;
            r.frameMax = frames.Count > 0 ? frames.Max() : 0f;
            r.frameMean = frames.Count > 0 ? frames.Average() : 0f;
            r.shellsAfter = tube != null ? tube.RoundCount() : RoundsLoaded(g);
            r.trace = tr.ToString();
            r.rescued = rescuesBefore >= 0 ? RescueCount() - rescuesBefore : -1;
            result(r);
        }

        string CrossLine(ShotRec r) =>
            (r.crossed ? $"load crossing {r.crossPrev:F4}->{r.crossCur:F4} (threshold {loadThr:F4}), carrier anim {r.crossAnim:F3} (chamberable {chamberable.x:F2} to {chamberable.y:F2}: {(r.crossAnim >= chamberable.x && r.crossAnim <= chamberable.y ? "in" : "OUT")}), deltaTime {r.crossDt * 1000f:F2} ms, taken {r.taken}"
                      : $"no load crossing seen (threshold {loadThr:F4})") + (r.rescued > 0 ? $"; repair 586 allowed {r.rescued} load(s) at the crossing" : "");

        // ---------------------------------------------------------------- a case

        sealed class Tally
        {
            public int shots, fed, failures, misfires, tubes, expect, failSnap, goodSnap, frames, pressedShots, pressedFailures, longFrames, clears, failOutOfWindow, failNoCross;
            public float frameSum;
            public readonly List<ShotRec> recs = new List<ShotRec>();
        }

        static string Percent(int a, int b) => b == 0 ? "-" : (100.0 * a / b).ToString("F1") + "%";

        // fires the SPAS-12 with the left hand as `hand`; the perturbation per shot from `next` (null ends the case)
        // ---------------------------------------------------------------- repair #586, by reflection

        static Type crossingType; static bool crossingLooked;
        static Type CrossingType()
        {
            if (!crossingLooked) { crossingLooked = true; crossingType = typeof(MagazineCarrierLifter).Assembly.GetType("Footlong.PortCompat.PortCarrierCrossing"); }
            return crossingType;
        }
        static int RescueCount() => CrossingType()?.GetField("RescueCount")?.GetValue(null) is int n ? n : -1;
        static bool? CrossingOn() => CrossingType()?.GetField("On")?.GetValue(null) as bool?;
        static void SetCrossing(bool on) => CrossingType()?.GetField("On")?.SetValue(null, on);
        static string CrossingState() => CrossingType() == null ? "repair 586 not in this build" : $"repair 586 {(CrossingOn() == true ? "on" : "off")}";

        // each case in the modes -porttest-spasfeed-crossing asks for (null: as the command line set it)
        IEnumerator SpasCase(string hand, ItemDef round, int tubes, Func<Pert> next, string caseName, Action<Tally> done)
        {
            string mode = Arg("-porttest-spasfeed-crossing", "").Trim().ToLowerInvariant();
            var modes = new List<bool?>();
            if (CrossingType() == null || mode == "") modes.Add(null);
            if (CrossingType() != null && (mode == "off" || mode == "both")) modes.Add(false);
            if (CrossingType() != null && (mode == "on" || mode == "both")) modes.Add(true);
            if (modes.Count == 0) modes.Add(null);
            bool? was = CrossingOn();
            try
            {
                foreach (var m in modes)
                {
                    if (m.HasValue) SetCrossing(m.Value);
                    string name = m.HasValue ? $"{caseName} [586 {(m.Value ? "on" : "off")}]" : caseName;
                    int before = RescueCount();
                    yield return SpasCaseOnce(hand, round, tubes, next, name, done);
                    Log($"INFO {name} {round.name} @{cur.Label}: {CrossingState()}; loads it allowed at the crossing in this case {(before >= 0 ? (RescueCount() - before).ToString() : "-")}");
                }
            }
            finally
            {
                if (was.HasValue) SetCrossing(was.Value);
            }
        }

        IEnumerator SpasCaseOnce(string hand, ItemDef round, int tubes, Func<Pert> next, string caseName, Action<Tally> done)
        {
            var t = new Tally();
            string label = $"{caseName} {round.name} @{cur.Label}";
            DropAll(); yield return Wait(0.3f);
            g = SpawnLoaded("SPAS12", null, Front(), chamber: false, ready: false);
            if (!Check($"{label}: the SPAS-12 spawns", g.fa != null, g.loadNote)) { done(t); yield break; }
            g.roundDef = round;
            FindParts();
            if (!Check($"{label}: its parts (pump, carrier, tube, the pump's bolt handle and grip)", pump != null && carrier != null && tube != null && pumpBoltHandle != null && pumpGrip != null,
                       $"pump {pump != null}, carrier {carrier != null}, tube {tube != null}, bolt handle {pumpBoltHandle != null}, pump grip {pumpGrip != null}")) { yield return DestroyGunLeavesFirst(g); g = null; done(t); yield break; }
            // the carrier connects to the breech in MagazineCarrierLifter.Start (the frame after the spawn): read after it
            yield return null; yield return null;
            Log($"INFO {label}: geometry: {Geometry()}");
            yield return HoldRight(g);
            if (!Check($"{label}: held in the right hand", HeldRight(g), "")) { DropAll(); yield return DestroyGunLeavesFirst(g); g = null; done(t); yield break; }
            int fullTraces = 0;
            bool ended = false;
            GrabPoint lg = null;
            IEnumerator TakeLeft()
            {
                if (lg == null) yield break;
                yield return Grab(Footlong.Input.XRHand.Left, lg.transform);
                var c = Ctrl(Footlong.Input.XRHand.Left); leftBase = c.position; leftRot = c.rotation;
                leftMoving = hand == "pump moving";
            }
            for (int k = 0; k < tubes && !ended; k++)
            {
                leftMoving = false; Drop(Footlong.Input.XRHand.Left); yield return Wait(0.1f);
                if (!HeldRight(g)) yield return HoldRight(g);
                FillTube(round);
                yield return Wait(0.2f);
                if (k == 0) { bool ok = false; yield return ChamberByPump(label, true, v => ok = v); }
                else if (!LiveChambered(g.fa))
                {
                    carrier.PressHoldOpen();
                    yield return Wait(0.6f);
                    if (!LiveChambered(g.fa)) { Log($"INFO {label} tube {k + 1}: the hold-open release did not chamber ({CarrierState()}; chambers {Chambers(g.fa)}; {LockState()}): racking"); t.clears++; bool ok = false; yield return ChamberByPump(label, false, v => ok = v); }
                }
                if (g.fa.IsSafetyEngaged()) yield return SafetyByHand(g, label, false);
                if (PumpPos(pump) >= 0.01f) yield return PumpMode(false);
                lg = hand == "pump still" || hand == "pump moving" || hand == "pump press" ? pumpGrip : hand == "other grip" ? OtherGrip() : null;
                yield return TakeLeft();
                if (k == 0 && lg != null) Log($"INFO {label}: the left hand on '{lg.name}' holds {(lg.MainHoldingHand == Left)}");
                else if (k == 0 && hand == "other grip") Log($"INFO {label}: no other grab point on the gun");
                t.tubes++;
                int clearsThisTube = 0;
                for (int s = 0; s < 20; s++)
                {
                    if (!LiveChambered(g.fa)) break;
                    var p = next();
                    if (p == null) { ended = true; break; }
                    if (!HeldRight(g)) { yield return HoldRight(g); yield return TakeLeft(); }
                    if (g.fa.IsSafetyEngaged()) { Log($"INFO {label} tube {k + 1} shot {s + 1}: safety on before the pull ({Selectors(g.fa)}; {LockState()})"); yield return SafetyByHand(g, label, false); }
                    ShotRec r = null;
                    pressThisShot = hand == "pump press" && s == 2;
                    yield return Shot(p, v => r = v);
                    pressThisShot = false;
                    t.frames += r.frames; t.frameSum += r.frameSum; t.longFrames += r.longFrames;
                    if (!r.fired) { t.misfires++; Log($"INFO {label} tube {k + 1} shot {s + 1}: no shot: {FireState(g.fa)}; {LockState()}"); break; }
                    t.shots++;
                    t.recs.Add(r);
                    bool expectFeed = r.shellsBefore > 0;
                    if (expectFeed) t.expect++;
                    if (r.pressed && expectFeed) { t.pressedShots++; if (!r.fed) t.pressedFailures++; }
                    Log($"CYCLE {label} tube {k + 1} shot {s + 1} [{r.pert}]: fed {r.fed}; {CrossLine(r)}; bolt reached {r.boltMax:F3}, carrier took a shell {r.carrierHadShell}, highest {r.carrierHigh:F2}; long frames {r.longFrames}{(r.longAt.Length > 0 ? " (" + r.longAt + ")" : "")}");
                    if (r.fed) { t.fed++; if (r.snapRear) t.goodSnap++; }
                    else if (expectFeed)
                    {
                        t.failures++;
                        if (r.snapBeforeGrab) t.failSnap++;
                        if (!r.crossed) t.failNoCross++;
                        else if (!(r.crossAnim >= chamberable.x && r.crossAnim <= chamberable.y)) t.failOutOfWindow++;
                        string why = r.snapBeforeGrab ? " (snapped at the rearward hold-open with the carrier empty, before the grab)" : r.snapRear ? " (snapped at the rearward hold-open)" : "";
                        if (fullTraces++ < 6)
                            Log($"INFO {label} tube {k + 1} shot {s + 1}: FAILURE TO FEED{why}{(r.pressed ? " during the Secondary press" : "")}: closed after {(r.toClosed >= 0 ? (r.toClosed * 1000f).ToString("F0") + " ms" : "never")}, frames mean {r.frameMean * 1000f:F2} ms max {r.frameMax * 1000f:F2} ms, shells {r.shellsBefore} -> {r.shellsAfter}; now {FireState(g.fa)}; {LockState()}; cycle:{r.trace}");
                        else Log($"INFO {label} tube {k + 1} shot {s + 1}: FAILURE TO FEED{why} (frames not logged: more than 6 in this case)");
                    }
                    if (r.fed && (k % 5 == 0 && s == 0 || r.pressed))
                        Log($"INFO {label} tube {k + 1} shot {s + 1}: a good cycle{(r.pressed ? " with the Secondary press" : "")} (sample): cycle:{r.trace}");
                    if (!r.fed && (tube.RoundCount() > 0 || CarrierShells() > 0))
                    {
                        if (clearsThisTube++ >= 6) { Log($"INFO {label} tube {k + 1}: six clears in one tube, the tube ends"); break; }
                        t.clears++;
                        leftMoving = false;
                        bool ok = false;
                        yield return ChamberByPump(label, false, v => ok = v);
                        if (PumpPos(pump) >= 0.01f) yield return PumpMode(false);
                        yield return TakeLeft();
                    }
                }
                leftMoving = false;
            }
            Log($"RESULT {caseName} {round.name} @{cur.Label}: tubes {t.tubes}, shots {t.shots}, fed {t.fed}, failures to feed {t.failures} of {t.expect} shots with shells left ({Percent(t.failures, t.expect)}); of the failures: crossing outside the chamberable range {t.failOutOfWindow}, no crossing seen {t.failNoCross}, snap at the hold-open before the grab {t.failSnap}; good cycles with a rearward snap {t.goodSnap}{(hand == "pump press" ? $"; shots with the Secondary press {t.pressedShots}, their failures {t.pressedFailures}" : "")}; long frames in the cycles {t.longFrames}; bolt step (Time.deltaTime through the cycles) mean {(t.frames > 0 ? t.frameSum / t.frames * 1000f : 0f):F2} ms; clears by hand {t.clears}; no-shot pulls {t.misfires}");
            DropAll(); yield return Wait(0.2f);
            yield return DestroyGunLeavesFirst(g); g = null;
            done(t);
        }

        GrabPoint OtherGrip()
        {
            var main = g.fa.mainGrip;
            var bolts = new HashSet<GrabPoint>();
            foreach (var h in g.go.GetComponentsInChildren<CyclicBoltHandle>(true))
                foreach (var bgp in (Array)Get(h, "grabPoints"))
                    if (bgp != null && Get(bgp, "grabPoint") is GrabPoint gp) bolts.Add(gp);
            return g.go.GetComponentsInChildren<GrabPoint>(true).FirstOrDefault(p => p != null && p != main && p != pumpGrip && !bolts.Contains(p) && p.isActiveAndEnabled);
        }

        // a box-fed control: one magazine fired dry
        IEnumerator ControlCase(string name)
        {
            string label = $"control {name} @{cur.Label}";
            DropAll(); yield return Wait(0.3f);
            g = SpawnLoaded(name, AnyMagazine, Front());
            if (g.fa == null) { Log($"INFO {label}: not in the content ({g.loadNote})"); yield break; }
            carrier = null; tube = null; pump = null; actionLock = null; loadThr = -1f; holdRear = holdFwd = grabAt = -1f;
            yield return HoldRight(g);
            var t = new Tally();
            for (int s = 0; s < 40 && LiveChambered(g.fa); s++)
            {
                if (!HeldRight(g)) yield return HoldRight(g);
                int left = RoundsLoaded(g);
                ShotRec r = null;
                yield return Shot(null, v => r = v);
                if (!r.fired) { t.misfires++; break; }
                t.shots++;
                if (left > 0) t.expect++;
                if (r.fed) t.fed++;
                else if (left > 0) { t.failures++; Log($"INFO {label} shot {s + 1}: FAILURE TO FEED: bolt reached {r.boltMax:F2}; now {FireState(g.fa)}; cycle:{r.trace}"); break; }
            }
            Log($"RESULT control {name} @{cur.Label}: shots {t.shots}, fed {t.fed}, failures to feed {t.failures} of {t.expect} ({Percent(t.failures, t.expect)}), no-shot pulls {t.misfires} ({g.loadNote})");
            DropAll(); yield return Wait(0.2f);
            yield return DestroyGunLeavesFirst(g); g = null;
        }

        // ---------------------------------------------------------------- the run

        IEnumerator Rate(RateSpec rate)
        {
            string rs = "";
            yield return SetRate(rate, s => rs = s);
            Log($"INFO rate {rate.Label}: {rs}");
        }

        static Func<Pert> Repeat(Pert p) => () => p;

        protected override IEnumerator Run()
        {
            yield return WaitForGame();
            if (!Check("set-up: both hands on the desktop rig", player != null && PrepareHands(), "player and HandTrackingDriver's controllers")) yield break;
            ListenShots();
            SaveRate();
            hold = gameObject.AddComponent<SpasFeedRateHold>();
            var spasDef = FindItem("SPAS12");
            if (!Check("set-up: the SPAS12 item", spasDef != null, "")) yield break;
            var probeGun = SpawnLoaded("SPAS12", null, Front(), chamber: false, ready: false);
            var buck = probeGun.fa != null ? DefaultRoundFor(spasDef, probeGun.fa) : null;
            var rounds = new List<ItemDef>();
            var chamber = probeGun.fa != null ? probeGun.fa.GetBarrels()?[0]?.chamber : null;
            if (chamber != null)
                foreach (var d in ContentLoadManager.GetAssetsOfType<ItemDef>())
                {
                    if (d == null || !d.TryGetProperty<ItemRoundDef>(out var rp)) continue;
                    bool ok; try { ok = chamber.CanLoadRound(new RoundData(d)); } catch (Exception) { ok = false; }
                    if (ok) rounds.Add(d);
                }
            yield return DestroyGunLeavesFirst(probeGun);
            rounds = rounds.OrderBy(d => d.name, StringComparer.Ordinal).ToList();
            Check("set-up: the default round and the 12 gauge rounds the chamber accepts", buck != null && rounds.Contains(buck),
                  $"default {(buck != null ? buck.name : "none")}; {rounds.Count} rounds: {string.Join(", ", rounds.Select(d => d.name))}");
            if (buck == null) yield break;
            foreach (var d in rounds)
                if (d.TryGetProperty<ItemRoundDef>(out var rp)) Log($"INFO round {d.name}: {JsonUtility.ToJson(rp)}");

            int tubes = ArgInt("-porttest-spasfeed-tubes", 20), jitterTubes = ArgInt("-porttest-spasfeed-jittertubes", 20), dropTubes = ArgInt("-porttest-spasfeed-droptubes", 10);
            int sweepRepeat = ArgInt("-porttest-spasfeed-sweeprepeat", 2), tableTubes = ArgInt("-porttest-spasfeed-tabletubes", 2);
            var handRates = ArgRates("-porttest-spasfeed-handrates", "72,90,120,144");
            var unevenRates = ArgRates("-porttest-spasfeed-unevenrates", "72,90,120");
            var halfRates = ArgRates("-porttest-spasfeed-halfrates", "72/36,90/45,120/60");
            var tableRates = ArgRates("-porttest-spasfeed-rates", "72,90,120,144,72/36,90/45,120/60");
            var plan = Arg("-porttest-spasfeed-plan", "floor,hands,sweep,jitter,drop,halfrate,alternate,table,controls").Split(',').Select(x => x.Trim()).Where(x => x.Length > 0).ToList();
            Log($"INFO plan {string.Join(",", plan)}; hand rates {string.Join(",", handRates.Select(x => x.Label))}; uneven rates {string.Join(",", unevenRates.Select(x => x.Label))}; half rates {string.Join(",", halfRates.Select(x => x.Label))}; table rates {string.Join(",", tableRates.Select(x => x.Label))}; tubes {tubes}, jitter tubes {jitterTubes}, drop tubes {dropTubes}, sweep repeat {sweepRepeat}, table tubes {tableTubes}");
            var desktop = new RateSpec();
            var table = new Dictionary<string, Tally>();

            foreach (var part in plan)
            {
                if (part == "floor")
                {
                    yield return Rate(desktop);
                    Tally floor = null;
                    yield return Guarded("floor", SpasCase("free", buck, 5, Repeat(new Pert()), "free", v => floor = v));
                    if (floor != null)
                        Check("floor: the default buckshot feeds every shot, free, at the desktop's own rate", floor.shots > 0 && floor.failures == 0,
                              $"shots {floor.shots}, fed {floor.fed}, failures to feed {floor.failures}");
                }
                else if (part == "hands")
                    foreach (var rate in handRates)
                    {
                        yield return Rate(rate);
                        foreach (var hand in new[] { "free", "pump still", "pump moving", "pump press", "other grip" })
                            yield return Guarded($"{hand} @{rate.Label}", SpasCase(hand, buck, tubes, Repeat(new Pert()), hand, v => { }));
                    }
                else if (part == "sweep")
                    foreach (var rate in unevenRates)
                    {
                        yield return Rate(rate);
                        int J = Mathf.CeilToInt(0.2f * rate.fps);
                        var sched = new Queue<Pert>();
                        for (int rep = 0; rep < sweepRepeat; rep++)
                            foreach (var mult in new[] { 1.5f, 2f })
                                for (int j = 0; j <= J; j++) sched.Enqueue(new Pert { kind = "sweep", mult = mult, j = j });
                        Tally st = null;
                        yield return Guarded($"sweep @{rate.Label}", SpasCase("free", buck, 999, () => sched.Count > 0 ? sched.Dequeue() : null, "sweep", v => st = v));
                        if (st == null) continue;
                        foreach (var mult in new[] { 1.5f, 2f })
                        {
                            var parts = new List<string>();
                            for (int j = 0; j <= J; j++)
                            {
                                var rs = st.recs.Where(x => x.sweepJ == j && Mathf.Approximately(x.sweepMult, mult) && x.shellsBefore > 0).ToList();
                                if (rs.Count == 0) continue;
                                int fails = rs.Count(x => !x.fed);
                                var f = rs.FirstOrDefault(x => !x.fed) ?? rs[0];
                                parts.Add($"f{j}: {rs.Count - fails}/{rs.Count} fed{(fails > 0 ? $" FAIL (long frame {f.longAt}; crossing {f.crossPrev:F3}->{f.crossCur:F3} anim {f.crossAnim:F2})" : "")}");
                            }
                            Log($"SWEEP buckshot @{rate.Label} one {mult:F1}x frame ({mult * curStep * 1000f:F1} ms; step {curStep * 1000f:F2} ms, cap {Time.maximumDeltaTime * 1000f:F2} ms): {string.Join("; ", parts)}");
                        }
                    }
                else if (part == "jitter")
                    foreach (var rate in unevenRates)
                    {
                        yield return Rate(rate);
                        foreach (var w in new[] { 0.1f, 0.2f, 0.4f })
                        {
                            var p = new Pert { kind = "jitter", width = w, rng = new System.Random(1234 + rate.display + (int)(w * 100)) };
                            yield return Guarded($"jitter {w} @{rate.Label}", SpasCase("free", buck, jitterTubes, Repeat(p), $"jitter+-{w * 100f:F0}%", v => { }));
                        }
                    }
                else if (part == "drop")
                    foreach (var rate in unevenRates)
                    {
                        yield return Rate(rate);
                        yield return Guarded($"drop @{rate.Label}", SpasCase("free", buck, dropTubes, Repeat(new Pert { kind = "drop", mult = 2f, every = 5 }), "drop1in5", v => { }));
                    }
                else if (part == "halfrate")
                    foreach (var rate in halfRates)
                    {
                        yield return Rate(rate);
                        yield return Guarded($"half rate @{rate.Label}", SpasCase("free", buck, jitterTubes, Repeat(new Pert()), "halfrate", v => { }));
                    }
                else if (part == "alternate")
                    foreach (var rate in unevenRates)
                    {
                        yield return Rate(rate);
                        yield return Guarded($"alternate @{rate.Label}", SpasCase("free", buck, jitterTubes, Repeat(new Pert { kind = "alternate" }), "alternate1-2", v => { }));
                    }
                else if (part == "table")
                {
                    var cols = new List<RateSpec> { desktop }.Concat(tableRates).ToList();
                    foreach (var rate in cols)
                    {
                        yield return Rate(rate);
                        foreach (var d in rounds)
                            yield return Guarded($"table {d.name} @{rate.Label}", SpasCase("free", d, tableTubes, Repeat(new Pert()), "table", v => table[d.name + "|" + rate.Label] = v));
                    }
                    Log($"TABLE failures to feed / shots with shells left, free, by round and rate: {string.Join(" | ", cols.Select(c => c.Label))}");
                    foreach (var d in rounds)
                        Log($"TABLE {d.name}: {string.Join(" | ", cols.Select(c => table.TryGetValue(d.name + "|" + c.Label, out var tt) ? $"{tt.failures}/{tt.expect}" : "-"))}");
                }
                else if (part == "controls")
                    foreach (var rate in new List<RateSpec> { desktop }.Concat(tableRates))
                    {
                        yield return Rate(rate);
                        yield return Guarded($"control USAS12 @{rate.Label}", ControlCase("USAS12"));
                        yield return Guarded($"control M4A1 @{rate.Label}", ControlCase("M4A1"));
                    }
                else Log($"INFO unknown plan part '{part}'");
            }
            Log($"INFO READYING by working the action by hand: {readyByHand} of {readyTotal} (the rest loaded as the spawner loads one; not counted as failures)");
            RestoreRate();
        }
    }
}
