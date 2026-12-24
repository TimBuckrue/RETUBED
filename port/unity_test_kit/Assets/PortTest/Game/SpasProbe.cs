using System;
using System.Collections;
using System.Linq;
using Footlong;
using Footlong.FirearmModules;
using Footlong.Serialization;
using UnityEngine;

namespace PortTest
{
    // -porttest-spas (desktop, Hub): the SPAS-12 of game build v200609, its two modes and its new parts.
    //   parts      the SPAS12 item spawns with the new SPASPumpHandle and SPASActionLock (its selector valid), a
    //              MagazineCarrierLifter, and its action-lock lever as an FCGSelectorInteraction on the alternative
    //              input (A/X); the lock's FCGEvent is in the fire control group's event list
    //   load       its tube loaded as the game's spawners load an item (RoundContainerUtil, the default round), and readied
    //              as the game's ItemConfigSpawner readies a configured firearm (chamber loaded, hammer cocked)
    //   safeties   its two safeties set by hand through their own selector interactions (the crossbolt safety on B/Y, the
    //              quick safety, the action lock's selector, on A/X): on (a pull does not fire), then both off
    //   semi       pump forward (pump position 0): the barrel's gas port as built; one trigger pull fires, and the gas
    //              cycles a live round into the chamber; a second pull fires again
    //   pump mode  the left hand holds the pump, presses B/Y (its toggle button), slides the pump back over the unlock
    //              travel and lets go of the button: the pump position is 1 or more, the gas port is closed (0), the
    //              bolt handle is enabled. If the hand cannot do it the probe enters pump mode through the pump's own
    //              saved state (ISavableState.RestoreState, PosNrm 1) so the rest still runs, and the hand check fails
    //   pump fire  a pull fires; no live round is chambered afterwards (no gas cycling); the left hand racks the pump
    //              back and forward (the bolt handle's grab point; if the hand cannot, the probe moves the bolt with
    //              CyclicBolt.SetPosDirect and says so) and a live round is chambered; a pull fires again
    //   action lock  the action-lock lever (A/X on the right hand) moves the lock's selector or the lock holds it, and
    //              SPASActionLock.IsLocked follows the selector's rounded position
    //   save       the pump in pump mode, the item saved (ObjectSerialization.SaveObjectState) and restored
    //              (RestoreObjects): the restored pump is in pump mode
    //   back       button pressed, pump slid forward, button let go: the pump is at 0 and the gas port is open again
    // Logs "[PortTest] spas: <check>: PASS|FAIL (...)" and "[PortTest] spas: N passed, M failed".
    public sealed class SpasProbe : NewBuildProbe
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void InstallMe() => Install<SpasProbe>("-porttest-spas");

        protected override string Tag => "spas";
        Gun g;

        protected override void Cleanup()
        {
            DropAll();
            StopShots();
            DestroyGun(g);   // at the end only; the gun is destroyed leaves first in the run (DestroyGunLeavesFirst)
        }

        static float PumpPos(SPASPumpHandle p) => Get<float>(p, "_posNrm");

        protected override IEnumerator Run()
        {
            yield return WaitForGame();
            if (player == null || FindItem("SPAS12") == null) { Check("set-up (player, the SPAS12 item)", false, $"player {player != null}, SPAS12 {FindItem("SPAS12") != null}"); yield break; }
            if (!Check("set-up: both hands on the desktop rig", PrepareHands(), "HandTrackingDriver's controllers")) yield break;
            ListenShots();

            g = SpawnLoaded("SPAS12", null, Front());
            if (!Check("spawn: the SPAS12 spawns as a firearm", g.fa != null, g.loadNote)) yield break;
            yield return Wait(0.3f);
            var slf = g.fa as SelfLoadingFirearm;
            var pump = g.go.GetComponentInChildren<SPASPumpHandle>(true);
            var alock = g.go.GetComponentInChildren<SPASActionLock>(true);
            var carrier = g.go.GetComponentInChildren<MagazineCarrierLifter>(true);
            var altSel = g.go.GetComponentsInChildren<FCGSelectorInteraction>(true).FirstOrDefault(s => Get<bool>(s, "_usesAlternativeInput"));
            bool lockEvent = false;
            if (slf != null && alock != null)
            {
                var ev = Get(alock, "_event");
                lockEvent = ev != null && slf.FireControlGroup.Events.GetEvents(false).Concat(slf.FireControlGroup.Events.GetEvents(true)).Contains(ev);
            }
            Check("parts: SelfLoadingFirearm with SPASPumpHandle, SPASActionLock (selector valid), MagazineCarrierLifter, the lever on the alternative input, the lock's FCGEvent registered",
                  slf != null && pump != null && alock != null && alock.SelectorValid && carrier != null && altSel != null && lockEvent,
                  $"{g.fa.GetType().Name}; pump {pump != null}, action lock {alock != null} (selector valid {alock != null && alock.SelectorValid}), carrier {carrier != null}, alternative-input selector {altSel != null}, FCGEvent in the list {lockEvent}");
            if (slf == null || pump == null || alock == null) yield break;
            var barrel = slf.GetBarrel(Get<int>(pump, "_barrelIndex"));
            var boltHandle = Get(pump, "_boltHandle") as CyclicBoltHandle;
            var pumpGrip = Get(pump, "_grabPoint") as GrabPoint;
            float unlock = Get<float>(pump, "_unlockMovement");
            float gasStart = Get<float>(pump, "_startGasPort");
            int loaded = RoundsLoaded(g);
            Check("load: the tube holds rounds and the gun is readied as the game's spawner readies one (a live round chambered, cocked)", loaded > 0 && LiveChambered(g.fa) && g.fa.IsCocked(), $"{g.loadNote}; {loaded} in magazines; {FireState(g.fa)}");

            yield return HoldRight(g);
            if (!Check("hold: the right hand holds the SPAS12 by its main grip", HeldRight(g), $"holding {(Right.HoldingInteractable != null ? Right.HoldingInteractable.name : "nothing")}")) yield break;
            Log($"INFO as spawned: {FireState(g.fa)}; action lock selector {(alock.SelectorValid ? alock.Selector.PosNrm.ToString("F2") : "-")}, locked {alock.IsLocked}");
            // its two safeties (the crossbolt safety on B/Y and the quick safety, the action lock's selector, on A/X), set
            // by hand: on, then off; the game's safety is on while either stands at Safe
            yield return SafetyByHand(g, "safeties", true);
            int shotsSafe = 0;
            yield return PullTrigger(g.fa, 0.8f, n => shotsSafe = n);
            Check("safeties: on safe a pull does not fire", g.fa.IsSafetyEngaged() && shotsSafe == 0, $"shots {shotsSafe}; {Selectors(g.fa)}");
            yield return SafetyByHand(g, "safeties", false);
            Check("ready: a live round chambered, cocked, both safeties off", LiveChambered(g.fa) && g.fa.IsCocked() && !g.fa.IsSafetyEngaged(), FireState(g.fa));

            // ---- semi-automatic (pump forward)
            Check("semi: the pump is forward and the gas port as built", PumpPos(pump) < 0.01f && barrel.gasPortFactor > 0f && Mathf.Abs(barrel.gasPortFactor - gasStart) < 1e-4f,
                  $"pump {PumpPos(pump):F2}, gas port {barrel.gasPortFactor:F2} (built {gasStart:F2}), bolt handle enabled {boltHandle != null && boltHandle.enabled}");
            int shots = 0;
            yield return PullTrigger(g.fa, 1.5f, n => shots = n);
            yield return Wait(0.4f);
            bool cycled = LiveChambered(g.fa);
            Check("semi: a pull fires and the gas cycles a live round into the chamber", shots >= 1 && cycled, $"shots {shots}, {RoundsLoaded(g)} left; {FireState(g.fa)}");
            yield return PullTrigger(g.fa, 1.5f, n => shots = n);
            Check("semi: a second pull fires again", shots >= 1, $"shots {shots}");

            // ---- pump mode by the left hand
            yield return Grab(Footlong.Input.XRHand.Left, pumpGrip.transform);
            bool leftOnPump = pumpGrip.MainHoldingHand == Left;
            SetSecondary(Footlong.Input.XRHand.Left, true);
            yield return Wait(0.25f);
            var dir = boltHandle.transform.parent.TransformDirection(boltHandle.CycleDirection).normalized;
            yield return MoveController(Footlong.Input.XRHand.Left, dir * (unlock * 1.3f + 0.005f), 0.4f);
            yield return Wait(0.2f);
            float during = PumpPos(pump);
            SetSecondary(Footlong.Input.XRHand.Left, false);
            yield return Wait(0.3f);
            float pumpPos = PumpPos(pump);
            bool handOk = pumpPos >= 0.9f && barrel.gasPortFactor < 0.01f && boltHandle.enabled;
            Check("pump mode: the left hand on the pump, B/Y pressed, pump slid back, button let go: pump position 1 or more, gas port closed, bolt handle enabled",
                  handOk, $"left hand on the pump {leftOnPump}; pump {during:F2} with the button, {pumpPos:F2} after; gas port {barrel.gasPortFactor:F2}; bolt handle enabled {boltHandle.enabled}");
            if (!handOk)
            {
                Drop(Footlong.Input.XRHand.Left);
                yield return Wait(0.2f);
                RestorePump(pump, 1f);
                yield return Wait(0.3f);
                Log($"INFO pump mode entered through the pump's saved state instead: pump {PumpPos(pump):F2}, gas port {barrel.gasPortFactor:F2}, bolt handle enabled {boltHandle.enabled}");
            }
            Drop(Footlong.Input.XRHand.Left);
            yield return Wait(0.3f);
            if (!HeldRight(g)) yield return HoldRight(g);

            // ---- pump-mode fire and rack
            if (!LiveChambered(g.fa) || !g.fa.IsCocked())
            {
                if (g.roundDef != null) g.fa.LoadAllChambers(new RoundData(g.roundDef));
                g.fa.SetHammerCocked(true);
                Log($"INFO before the pump-mode shot: no live round or no cocked hammer; reloaded and cocked as the game's spawner does: {FireState(g.fa)}");
            }
            if (g.fa.IsSafetyEngaged()) yield return SafetyByHand(g, "pump mode", false);
            yield return PullTrigger(g.fa, 1.5f, n => shots = n);
            yield return Wait(0.5f);
            bool noGas = !LiveChambered(g.fa);
            Check("pump fire: a pull fires and the gun does not cycle itself (no live round chambered after the shot)", shots >= 1 && noGas,
                  $"shots {shots}, gas port {barrel.gasPortFactor:F2}; {FireState(g.fa)}");
            string rack = "";
            yield return CycleBoltByHand(g.fa, s => rack = s, trace: "pump mode");
            bool byHand = LiveChambered(g.fa);
            Check("pump fire: one stroke of the left hand on the pump chambers a live round from the tube", byHand, $"{rack}; {FireState(g.fa)}");
            if (!byHand)
            {
                if (g.roundDef != null) g.fa.LoadAllChambers(new RoundData(g.roundDef));
                g.fa.SetHammerCocked(true);
                Log($"INFO FALLBACK reloaded and cocked as the game's spawner does, so the next check still runs: {FireState(g.fa)}");
            }
            if (!HeldRight(g)) yield return HoldRight(g);
            yield return PullTrigger(g.fa, 1.5f, n => shots = n);
            Check("pump fire: a pull after racking fires again", shots >= 1, $"shots {shots}");

            // ---- action lock lever (A/X)
            if (alock.SelectorValid && altSel != null)
            {
                float s0 = alock.Selector.PosNrm;
                bool l0 = alock.IsLocked;
                SetPrimary(Footlong.Input.XRHand.Right, true);
                yield return Wait(0.3f);
                SetPrimary(Footlong.Input.XRHand.Right, false);
                yield return Wait(0.5f);
                float s1 = alock.Selector.PosNrm;
                bool consistent = alock.IsLocked == (Mathf.RoundToInt(s1) == Get<int>(alock, "_firePosition"));
                Check("action lock: the lever on A/X moves the lock's selector or the lock holds it, IsLocked follows the selector",
                      consistent && !float.IsNaN(s1), $"selector {s0:F2} -> {s1:F2}, locked {l0} -> {alock.IsLocked} (moved {Mathf.Abs(s1 - s0) > 0.5f})");
            }
            else Check("action lock: the lever", false, $"selector valid {alock.SelectorValid}, alternative-input selector {altSel != null}");

            // ---- save and restore in pump mode
            RestorePump(pump, 1f);
            yield return Wait(0.2f);
            GameObject[] restored = null;
            string saveNote = "";
            try
            {
                var root = g.fa.transform.root.gameObject;
                var state = ObjectSerialization.SaveObjectState(root);
                restored = ObjectSerialization.RestoreObjects(state, Front(0.8f, 0.2f), Quaternion.identity);
                saveNote = $"{state.Objects.Count} object(s) saved, {(restored != null ? restored.Length : 0)} restored";
            }
            catch (Exception e) { saveNote = "threw " + Ex(e); }
            yield return Wait(0.5f);
            SPASPumpHandle rp = restored?.Where(o => o != null).Select(o => o.GetComponentInChildren<SPASPumpHandle>(true)).FirstOrDefault(p => p != null);
            Check("save: the SPAS12 saved in pump mode restores in pump mode", rp != null && PumpPos(rp) >= 0.99f, $"{saveNote}; restored pump {(rp != null ? PumpPos(rp).ToString("F2") : "none")}");
            if (restored != null) foreach (var o in restored) if (o != null) yield return DestroyCompound(o);

            // ---- back to semi by the hand
            if (!HeldRight(g)) yield return HoldRight(g);
            yield return Grab(Footlong.Input.XRHand.Left, pumpGrip.transform);
            SetSecondary(Footlong.Input.XRHand.Left, true);
            yield return Wait(0.25f);
            yield return MoveController(Footlong.Input.XRHand.Left, -dir * (unlock * 1.5f + 0.01f), 0.4f);
            yield return Wait(0.2f);
            SetSecondary(Footlong.Input.XRHand.Left, false);
            yield return Wait(0.4f);
            Check("back: button, pump forward, button let go: pump at 0 and the gas port open again", PumpPos(pump) < 0.01f && Mathf.Abs(barrel.gasPortFactor - gasStart) < 0.01f,
                  $"pump {PumpPos(pump):F2}, gas port {barrel.gasPortFactor:F2}, bolt handle enabled {boltHandle.enabled}");
            Drop(Footlong.Input.XRHand.Left);
            yield return Wait(0.3f);
            DropAll();
            yield return DestroyGunLeavesFirst(g); g = null;
        }

        // the pump's own saved state applied (its private SavedState type, made by reflection)
        static void RestorePump(SPASPumpHandle pump, float pos)
        {
            var st = typeof(SPASPumpHandle).GetNestedType("SavedState", Any);
            if (st == null) throw new MissingMemberException("SPASPumpHandle", "SavedState");
            var s = (SavedStateBase)Activator.CreateInstance(st, true);
            st.GetField("PosNrm", Any).SetValue(s, pos);
            ((ISavableState)pump).RestoreState(null, s);
        }
    }
}
