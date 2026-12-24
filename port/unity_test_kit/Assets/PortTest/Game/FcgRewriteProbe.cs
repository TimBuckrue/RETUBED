using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using Footlong;
using Footlong.FirearmModules;
using UnityEngine;

namespace PortTest
{
    // -porttest-fcgrewrite (desktop, Hub): the selector and bolt catch interactions game build v200609 rewrote
    // (FCGSelectorInteraction: a new alternative input and the target taken from the selector's own target;
    // BoltCatchInteraction: a second kind, the carrier hold-open, beside the bolt catch), on firearms that were in the
    // game before. What the update kept must behave as before: B/Y (Secondary) on the hand holding the firearm.
    //   selector   M4A1, AKM, M1911A1, SCARL held in the right hand, each one whose selector is an FCGSelectorInteraction
    //              (a firearm whose selector is a lever worked by the other hand, FCGLeverSelectorInteraction, a class
    //              v200609 did not change, is logged and left out; at least two firearms must be tested): every short
    //              B/Y press moves the selector exactly one valid step (to the selector's own NextValidPosition or
    //              PreviousValidPosition of where it was, so a three-position selector wrapping from its last position
    //              to its first is one step) and it settles; at the safe position a trigger pull does not fire, at a
    //              fire position it does
    //   bolt catch G17Gen3 and M4A1 with the last round chambered and the magazine empty: the shot locks the slide or
    //              bolt open (held back for 0.5 s), a short B/Y press on the hand that holds the catch's grab point (as
    //              FirearmInteractionManager reads it) releases it forward. A firearm whose catches take only the left
    //              hand (the M4A1) is pressed the way a left-handed player holds it: the left hand on the main grip; the
    //              magazine-well reach, which the desktop rig's left hand does not take, is logged as INFO
    // Firearms are loaded and readied as the game's ItemConfigSpawner readies one (as hapticclips does); the safety in
    // the selector check is set by hand through the selectors (NewBuildKit.SafetyByHand). Each firearm's part runs
    // guarded: an exception in it is that part's failed check and the next firearm still runs.
    // Logs "[PortTest] fcgrewrite: <check>: PASS|FAIL (...)" and "[PortTest] fcgrewrite: N passed, M failed".
    public sealed class FcgRewriteProbe : NewBuildProbe
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void InstallMe() => Install<FcgRewriteProbe>("-porttest-fcgrewrite");

        protected override string Tag => "fcgrewrite";
        Gun g;

        static readonly string[][] SelectorGuns =
        {
            new[] { "M4A1", "Magazine_USGI_30rd" },
            new[] { "AKM", "AKMagazine_762x39_Stamped30rd" },
            new[] { "M1911A1", "M1911A1_7rd_Magazine" },
            new[] { "SCARL", "Magazine_USGI_30rd" },
        };
        static readonly string[][] CatchGuns =
        {
            new[] { "G17Gen3", "GPistol_9mm_17rd_Magazine" },
            new[] { "M4A1", "Magazine_USGI_30rd" },
        };

        protected override void Cleanup()
        {
            DropAll();
            StopShots();
            DestroyGun(g);
        }

        IEnumerator Press(Action<bool> set, float hold = 0.15f)
        {
            set(true);
            yield return Wait(hold);
            set(false);
            yield return Wait(0.5f);
        }

        int selectorsTested;

        protected override IEnumerator Run()
        {
            yield return WaitForGame();
            if (!Check("set-up: both hands on the desktop rig", player != null && PrepareHands(), "player and HandTrackingDriver's controllers")) yield break;
            ListenShots();
            foreach (var spec in SelectorGuns) yield return Guarded(spec[0] + " (selector)", SelectorGun(spec[0], spec[1]));
            Check("selector: at least two old firearms with a B/Y selector tested", selectorsTested >= 2, $"{selectorsTested} of {SelectorGuns.Length}");
            foreach (var spec in CatchGuns) yield return Guarded(spec[0] + " (bolt catch)", CatchGun(spec[0], spec[1]));
        }

        IEnumerator SelectorGun(string n, string mag)
        {
            DropAll(); yield return Wait(0.3f);
            g = SpawnLoaded(n, mag, Front());
            if (!Check($"{n}: spawns loaded and readied as the game's spawner readies one", g.fa != null && RoundsLoaded(g) > 0 && LiveChambered(g.fa), g.loadNote)) { yield return DestroyGunLeavesFirst(g); g = null; yield break; }
            var slf = g.fa as SelfLoadingFirearm;
            if (g.go.GetComponentsInChildren<FCGSelectorInteraction>(true).Length == 0 && g.go.GetComponentsInChildren<FCGLeverSelectorInteraction>(true).Length > 0)
            {
                Log($"INFO {n}: its selector is a lever (FCGLeverSelectorInteraction x{g.go.GetComponentsInChildren<FCGLeverSelectorInteraction>(true).Length}), a class v200609 did not change: not this probe's subject");
                yield return DestroyGunLeavesFirst(g); g = null; yield break;
            }
            var inter = g.go.GetComponentsInChildren<FCGSelectorInteraction>(true)
                .FirstOrDefault(s => !Get<bool>(s, "_usesAlternativeInput") && s.CheckInput(Footlong.Input.XRHand.Right, false, true));
            if (!Check($"{n}: a selector interaction on B/Y for the right hand", slf != null && inter != null,
                       $"{g.fa.GetType().Name}, selector interactions {g.go.GetComponentsInChildren<FCGSelectorInteraction>(true).Length}")) { yield return DestroyGunLeavesFirst(g); g = null; yield break; }
            var sel = inter.Selector;
            yield return HoldRight(g);
            if (!Check($"{n}: held in the right hand", HeldRight(g), "")) { DropAll(); yield return DestroyGunLeavesFirst(g); g = null; yield break; }
            var seq = new List<int> { Mathf.RoundToInt(sel.PosNrm) };
            bool settled = true, oneStep = true, inRange = true;
            selectorsTested++;
            int count = sel.SelectorPositions.Length;
            for (int i = 0; i < System.Math.Max(2, count * 2 - 1); i++)
            {
                int before = Mathf.RoundToInt(sel.PosNrm);
                yield return Press(v => SetSecondary(Footlong.Input.XRHand.Right, v));
                if (sel.Moving) settled = false;
                int after = Mathf.RoundToInt(sel.PosNrm);
                // one valid step: the selector's own next valid position (it wraps from the last to the first), or an
                // adjacent valid position (a selector that steps back). PreviousValidPosition is not used: from position
                // 0 it indexes the positions at -1 (its modulo keeps the sign) and throws; the game never calls it
                // (its only caller, DecrementPosition, has no caller in v200609)
                int next = Mathf.RoundToInt(sel.NextValidPosition(before));
                bool valid = after >= 0 && after < count && sel.IsPositionValid(after);
                if (after == before || !(after == next || (System.Math.Abs(after - before) == 1 && valid))) oneStep = false;
                if (!valid) inRange = false;
                seq.Add(after);
            }
            bool moved = seq.Distinct().Count() > 1;
            Check($"{n}: selector: each short B/Y press moves one valid step and settles",
                  moved && settled && oneStep && inRange, $"positions {string.Join(" -> ", seq)} of {count}; moved {moved}, settled {settled}, every press one valid step {oneStep}, valid {inRange}");

            // safety on through the selector blocks the trigger; off through the selector, a pull fires
            yield return SafetyByHand(g, n, true);
            int shots = 0;
            bool safe = g.fa.IsSafetyEngaged();
            yield return PullTrigger(g.fa, 0.8f, k => shots = k);
            int safeShots = shots;
            yield return SafetyByHand(g, n, false);
            yield return PullTrigger(g.fa, 1.5f, k => shots = k);
            Check($"{n}: selector: on safe the trigger does not fire, off safe it does", safe && safeShots == 0 && shots >= 1,
                  $"safety engaged {safe}, shots on safe {safeShots}, shots off safe {shots}; {FireState(g.fa)}");
            DropAll(); yield return Wait(0.2f);
            yield return DestroyGunLeavesFirst(g); g = null;
        }

        IEnumerator CatchGun(string n, string mag)
        {
            DropAll(); yield return Wait(0.3f);
            // the last round chambered and the magazine empty, as a player has it before the last shot (loaded and readied
            // as the game's spawner readies a firearm)
            g = SpawnLoaded(n, mag, Front(), chamber: true, magRounds: 0);
            if (!Check($"{n}: spawns with a live round chambered and an empty magazine", g.fa != null && LiveChambered(g.fa) && RoundsLoaded(g) == 0, g.fa != null ? $"{g.loadNote}; {FireState(g.fa)}" : g.loadNote)) { yield return DestroyGunLeavesFirst(g); g = null; yield break; }
            var catches = g.go.GetComponentsInChildren<BoltCatchInteraction>(true);
            Log($"INFO {n}: bolt catch interactions {catches.Length}");
            yield return HoldRight(g);
            if (!Check($"{n}: held in the right hand", HeldRight(g), "")) { DropAll(); yield return DestroyGunLeavesFirst(g); g = null; yield break; }
            var bolt = g.fa.GetCyclicBolt(0);
            int shots = 0;
            yield return PullTrigger(g.fa, 1.5f, k => shots = k);
            yield return Wait(0.5f);
            float heldBack = bolt.PosNrm;
            Check($"{n}: bolt catch: the last round's shot locks the action open", shots >= 1 && heldBack > 0.5f, $"shots {shots}, bolt at {heldBack:F2} 0.5 s later; {FireState(g.fa)}");
            // the empty magazine taken out first with the game's own release (MagazineWell.RemoveMagazine), as a player
            // drops it before reaching for the catch; with it in, the left hand reaching for the magazine-well grip took
            // hold of nothing. The loose magazine is destroyed with the firearm at the end
            var well = g.fa.GetMagazineWell(0);
            var magIn = well != null ? well.CurrentMagazine : null;
            string removed = "no magazine in the well";
            if (magIn != null)
            {
                bool ok = well.RemoveMagazine(false, false, false);
                yield return Wait(0.3f);
                if (ok) g.magGo = magIn.gameObject;
                removed = $"the empty magazine removed {ok}";
            }
            string pressed = "";
            yield return PressBoltCatch(g, s => pressed = s);
            string how = "with the hand that holds the catch's grab point";
            if (pressed.StartsWith("NONE"))
            {
                // No catch accepts a press from the hands as the right-handed hold has them (the M4A1's two catches,
                // on the main grip and on the magazine-well grip, both take the LEFT hand only). The magazine-well reach
                // is reported, not judged: the desktop rig's left hand does not take that grip (its distance and active
                // state are in this line). The path a left-handed player uses is the check: the left hand holds the main
                // grip and presses its own B/Y, which the main-grip catch accepts (engage and disengage Left).
                Log($"INFO {n}: right-handed hold: {pressed}");
                var kin = g.go.GetComponentsInChildren<Rigidbody>(true).ToDictionary(rb => rb, rb => rb.isKinematic);
                foreach (var rb in kin.Keys) if (rb != null) rb.isKinematic = true;
                Drop(Footlong.Input.XRHand.Right);
                yield return Wait(0.2f);
                yield return Grab(Footlong.Input.XRHand.Left, g.fa.mainGrip.transform);
                foreach (var kv in kin) if (kv.Key != null) kv.Key.isKinematic = kv.Value;
                yield return Wait(0.3f);
                bool leftHolds = g.fa.mainGrip.MainHoldingHand == Left;
                var mainCatch = g.go.GetComponentsInChildren<BoltCatchInteraction>(true).FirstOrDefault(b => b.GetGrabPoint() == g.fa.mainGrip);
                bool accepts = mainCatch != null && mainCatch.CheckInput(Footlong.Input.XRHand.Left, false, true);
                string state = $"left hand holds the main grip {leftHolds}; main-grip catch {(mainCatch != null ? $"'{mainCatch.name}'" : "none")}, CheckInput(Left, B/Y) {accepts}, input priority {(mainCatch != null && mainCatch.IsBoltCatchInputPriority())}";
                if (!leftHolds || !accepts)
                {
                    Check($"{n}: bolt catch: the left hand on the main grip can press the catch (a left-handed player's hold)", false,
                          state + (leftHolds && !accepts ? "; the catch refuses the left hand's B/Y even on the main grip: nothing shows this catch working (a build suspect)" : ""));
                    DropAll(); yield return Wait(0.2f);
                    yield return DestroyGunLeavesFirst(g); g = null;
                    yield break;
                }
                float press = 0f;
                SetSecondary(Footlong.Input.XRHand.Left, true);
                float t0 = Time.realtimeSinceStartup;
                while (Time.realtimeSinceStartup - t0 < 0.3f) { press = Mathf.Max(press, mainCatch.PressPositionNrm); yield return null; }
                SetSecondary(Footlong.Input.XRHand.Left, false);
                yield return Wait(0.4f);
                how = "with the left hand holding the main grip (a left-handed player's hold)";
                pressed = $"{state}; press reached {press:F2}";
            }
            pressed = removed + "; " + pressed;
            float after = bolt.PosNrm;
            Check($"{n}: bolt catch: a short B/Y press {how} releases it forward", heldBack > 0.5f && after < 0.05f, $"bolt {heldBack:F2} -> {after:F2}; {pressed}");
            DropAll(); yield return Wait(0.2f);
            yield return DestroyGunLeavesFirst(g); g = null;
        }
    }
}
