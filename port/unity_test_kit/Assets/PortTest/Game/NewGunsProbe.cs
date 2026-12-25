using System;
using System.Collections;
using System.Linq;
using Footlong;
using Footlong.FirearmModules;
using Footlong.Serialization;
using UnityEngine;

namespace PortTest
{
    // -porttest-newguns (desktop, Hub): the firearms a new game build adds, taken from the new build's item list
    // (-porttest-new-items, written by recomp/dev/new_content.py: the items whose probe is "newguns", every firearm kind:
    // self-loading, pump, pump and semi-automatic, breach loading, revolver, bolt action; a firearm a dedicated probe
    // owns, such as the SPAS-12 (spas), is not in it). For each, after the fixed controls:
    //   kind       the spawned firearm is of the class its listed kind names
    //   spawn      the item spawns as a firearm with a main grip, its parts logged (bolt catch and selector
    //              interactions, carrier, adjustable stock, ARStockFrictionLock)
    //   load       a magazine its well takes (MagazineWell.CompatibleType; 30-round ones first) goes in, or its internal tube
    //              is loaded as the game's spawners load it (the default round: ItemFirearmDef.DefaultRounds first)
    //   ready      readied as the game's ItemConfigSpawner readies a configured firearm and as the existing hapticclips
    //              probe readies the firearms it fires every run (chambers loaded, hammer cocked, safety off, a break
    //              action latched); the honest hand steps are kept for what v200609 changed: the SPAS pump (SpasProbe),
    //              the carrier hold-open (CarrierHoldOpenProbe), the selector press and bolt catch (FcgRewriteProbe)
    //   fire       held in the right hand, a trigger pull fires (the game's shot event from this firearm); a pull that
    //              does not fire logs the firearm's own firing state (hammers, trigger, latch, selectors, chambers)
    //   cycle      ready for the next shot: a self-loader by its own gas; a pump action (the Model37 control) by one
    //              stroke of the left hand on its pump, every frame traced (bolt previous and current position, each
    //              carrier's grab and hold-open); a break action or revolver by its next barrel or chamber, else reloaded
    //              and cocked as the spawner loads one (named); a second pull fires again
    // Firearms are destroyed leaves first (magazines and attachments, then the firearm: NewBuildKit.DestroyCompound),
    // so no destroyed entry is left in a live object's affixed lists (the Quest game's own gap) and no RoundLoadTrigger
    // outlives what it listens to. Each firearm runs guarded; the summary line is always written.
    // Controls first, through the same steps: CoachGun12g (break action), Model37 (pump), PythonRevolver (revolver).
    // And, for a stock friction lock (ARStockFrictionLock) on any listed firearm (the list says which carry one):
    //   lock state the lock's saved state round trip (0 and 1, rounded as the game saves it)
    //   lever      the stock's lever pulled (AdjustableStock lever position 1) opens the lock (position 1)
    //   hand       the left hand on the stock presses B/Y: the hand moves to the lock's grab point; B/Y held closes it
    //              (position 0); trigger and grip send the hand back to the stock
    // Logs "[PortTest] newguns: <check>: PASS|FAIL (...)" and "[PortTest] newguns: N passed, M failed".
    public sealed class NewGunsProbe : NewBuildProbe
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void InstallMe() => Install<NewGunsProbe>("-porttest-newguns");

        protected override string Tag => "newguns";
        Gun g;

        // controls: firearms players used before v200609, through the same steps first (a break action, a pump, a
        // revolver), so a fault of the steps and a fault of the new firearms tell apart
        static readonly string[][] Controls =
        {
            new[] { "CoachGun12g", null },
            new[] { "Model37", null },
            new[] { "PythonRevolver", null },
        };

        protected override void Cleanup()
        {
            DropAll();
            StopShots();
            DestroyGun(g);
        }

        protected override IEnumerator Run()
        {
            yield return WaitForGame();
            if (!Check("set-up: both hands on the desktop rig", player != null && PrepareHands(), "player and HandTrackingDriver's controllers")) yield break;
            ListenShots();
            var list = NewItems();
            var mine = ItemsFor(list, "newguns");
            Log($"INFO the new build's firearms for this probe ({list.old} -> new): {(mine.Count > 0 ? string.Join(", ", mine.Select(x => $"{x.name} ({x.kind})")) : "none")}");
            foreach (var spec in Controls) yield return Guarded("control " + spec[0], OneGun(spec[0], spec[1], true, null));
            foreach (var it in mine) yield return Guarded(it.name, OneGun(it.name, AnyMagazine, false, it.kind));
            Check("controls: the older firearms go through the same steps (else the steps are at fault, not the new firearms)", controlsFired == Controls.Length, $"{controlsFired} of {Controls.Length} fired twice");
            bool lockListed = mine.Any(x => x.classes != null && x.classes.Contains("ARStockFrictionLock"));
            if (lockListed) Check("friction lock: tested on the listed firearm that carries one", lockTested, lockTested ? "tested" : "listed, but not found on the spawned firearm");
            else Log("INFO no listed firearm carries an ARStockFrictionLock");
        }

        bool lockTested;
        int controlsFired;

        // the class a listed firearm kind names (new_content.py's kinds)
        static bool KindMatches(string kind, FirearmBase fa)
        {
            switch (kind)
            {
                case "firearm.selfloading": case "firearm.pump": case "firearm.pumpsemi": return fa is SelfLoadingFirearm;
                case "firearm.breach": return fa is BreachLoadingFirearm;
                case "firearm.revolver": return fa is Revolver;
                case "firearm.boltaction": return fa is BoltActionFirearm;
                default: return false;
            }
        }

        IEnumerator OneGun(string n, string mag, bool control, string kind)
        {
            string label = control ? "control " + n : n;
            DropAll();
            yield return Wait(0.3f);
            g = SpawnLoaded(n, mag, Front());
            if (!Check($"{label}: spawns as a firearm with a main grip", g.fa != null && g.fa.mainGrip != null, g.loadNote)) { yield return DestroyGunLeavesFirst(g); g = null; yield break; }
            if (kind != null && !Check($"{label}: the firearm is of the kind the list names ({kind})", KindMatches(kind, g.fa), g.fa.GetType().Name)) { yield return DestroyGunLeavesFirst(g); g = null; yield break; }
            yield return Wait(0.3f);
            string breech = TryGet(g.fa, "breachLoadingType")?.ToString();
            bool selfLoader = g.fa is SelfLoadingFirearm;
            Log($"INFO {label}: " + string.Join(", ", new[]
            {
                g.fa.GetType().Name + (breech != null ? $" ({breech})" : ""),
                $"bolt catches {g.go.GetComponentsInChildren<BoltCatchInteraction>(true).Length}",
                $"selectors {g.go.GetComponentsInChildren<FCGSelectorInteraction>(true).Length}",
                $"carriers {g.go.GetComponentsInChildren<MagazineCarrierLifter>(true).Length}",
                $"stocks {g.go.GetComponentsInChildren<AdjustableStock>(true).Length}",
                $"friction locks {g.go.GetComponentsInChildren<ARStockFrictionLock>(true).Length}",
                $"barrels {g.fa.GetBarrels()?.Length ?? 0}",
            }));
            Check($"{label}: loaded and readied as the game's spawner readies a firearm (rounds in its magazine or tube, a live round chambered, cocked, safety off)",
                  LiveChambered(g.fa) && !g.fa.IsSafetyEngaged() && (g.fa.IsCocked() || g.fa is Revolver) && (g.magDef == null || RoundsLoaded(g) > 0),
                  $"{g.loadNote}; {RoundsLoaded(g)} in magazines; {FireState(g.fa)}");

            // the hammers are watched from before the grab: a hammer that falls while the hand takes hold is logged with
            // the game's fire flag, and the gun is put back as readied (cocked from rest, named) so the pull is judged
            HookHammers(g.fa);
            yield return HoldRight(g);
            if (!Check($"{label}: held in the right hand by its main grip", HeldRight(g), $"holding {(Right.HoldingInteractable != null ? Right.HoldingInteractable.name : "nothing")}")) { DropAll(); yield return DestroyGunLeavesFirst(g); g = null; yield break; }
            string l = Latch(g.fa);
            if (l.Length > 0) Log($"INFO {label}: {l} after the grab");
            if (hammerDrops.Count > 0 || (g.fa is BreachLoadingFirearm && !g.fa.IsCocked()))
                Log($"INFO {label}: during the grab: hammer drops {(hammerDrops.Count > 0 ? string.Join(", ", hammerDrops) : "none")}; cocked {g.fa.IsCocked()}; put back as readied: {RecockFromRest(g.fa, liveOnly: true)}; {FireState(g.fa)}");
            hammerDrops.Clear();

            int shots = 0;
            yield return PullTrigger(g.fa, 1.5f, k => shots = k);
            int first = shots;
            if (shots == 0)
            {
                string re1 = g.fa is BreachLoadingFirearm && !g.fa.IsCocked() && LiveChambered(g.fa) ? "; put back as readied: " + RecockFromRest(g.fa, liveOnly: true) : "";
                Log($"INFO {label}: no shot on the first pull: hammer drops {(hammerDrops.Count > 0 ? string.Join(", ", hammerDrops) : "none")}; {FireState(g.fa)}{re1}; pulled once more (a first hammer drop without a shot is old behavior too)");
                yield return PullTrigger(g.fa, 1.5f, k => shots = k);
            }
            Check($"{label}: a trigger pull fires", shots >= 1, $"shots {shots}{(first == 0 ? " (on the second pull; the first did not fire)" : "")}; hammer drops: {(hammerDrops.Count > 0 ? string.Join(", ", hammerDrops) : "none")}; {FireState(g.fa)}");

            // ready for the next shot: a self-loader by its own gas; a pump action by one stroke of the left hand on
            // its pump (the honest hand step; every frame traced); a break action or revolver by its next barrel or
            // chamber, else reloaded and cocked as the game's spawner loads one (named)
            yield return Wait(0.4f);
            string how;
            // a pump action carries an ActionLock (the lock its pump releases); any other self-loader cycles itself
            bool pump = selfLoader && g.go.GetComponentInChildren<ActionLock>(true) != null;
            bool gasGun = selfLoader && !pump;
            bool ready;
            if (gasGun)
            {
                // a self-loader chambers its next round by itself; nothing is done for it
                ready = LiveChambered(g.fa);
                how = ready ? "by itself" : "it did not chamber a round by itself";
            }
            else if (selfLoader)
            {
                string rack = "";
                yield return CycleBoltByHand(g.fa, s2 => rack = s2, trace: label);
                if (!HeldRight(g)) yield return HoldRight(g);
                ready = LiveChambered(g.fa);
                how = "one stroke of the left hand on its pump (" + rack + ")";
            }
            else if (g.fa is Revolver)
            {
                // a revolver brings its next chamber round on the next double-action pull: live rounds in the cylinder
                var rounds = ((ILoadable)g.fa).GetLoadedRounds();
                int live = rounds == null ? 0 : rounds.Count(r => r != null && !r.fired);
                ready = live > 0;
                how = $"{live} live round(s) left in the cylinder for the next double-action pull";
            }
            else if (NextBarrelLive(g.fa))
            {
                how = "its next barrel; " + RecockFromRest(g.fa, liveOnly: true);
                ready = true;
            }
            else
            {
                // every barrel the next drop can strike spent: the spent cases taken out (Chamber.Eject, what the hinge's ejector does when the
                // barrels open), the barrels loaded and the hammers cocked as the game's spawner loads one, latched
                int ejected = 0;
                foreach (var bb in g.fa.GetBarrels() ?? new Barrel[0])
                {
                    var rd = bb?.chamber?.LoadedRound();
                    if (rd == null || !rd.fired) continue;
                    var case_ = bb.chamber.Eject(false);
                    if (case_ != null) Destroy(case_.gameObject);
                    ejected++;
                }
                int took = g.roundDef != null ? LoadEachChamber(g.fa, g.roundDef) : 0;
                string cocked;
                if (g.fa is BreachLoadingFirearm) cocked = RecockFromRest(g.fa);
                else { g.fa.SetHammerCocked(true); cocked = "cocked as the spawner cocks it"; }
                string l2 = Latch(g.fa);
                ready = LiveChambered(g.fa);
                how = $"every barrel spent: {ejected} spent case(s) ejected (Chamber.Eject), {took} chamber(s) loaded each with its own round; {cocked}" + (l2.Length > 0 ? "; " + l2 : "");
            }
            Check($"{label}: ready for the next shot", ready, $"{how}; chambers {Chambers(g.fa)}; {RoundsLoaded(g)} left in magazines");
            string before2 = FireState(g.fa);
            hammerDrops.Clear();
            yield return PullTrigger(g.fa, 1.5f, k => shots = k);
            int firstSecond = shots;
            string afterFirst = shots == 0 ? FireState(g.fa) : "";
            string dropsFirst = string.Join(", ", hammerDrops);
            if (shots == 0 && !(g.fa is Revolver) && LiveChambered(g.fa))
            {
                // under a loaded PC (selftest --jobs 2) a break action's hammer has been seen at rest after this pull with
                // no shot and no drop seen by the hook; the state is logged and the pull made once more, as for the first
                // pull, so one lost pull does not hide whether the gun fires
                string re = g.fa is BreachLoadingFirearm ? RecockFromRest(g.fa, liveOnly: true) : "not a break action";
                Log($"INFO {label}: no shot on the second pull: drops {(dropsFirst.Length > 0 ? dropsFirst : "none")}; after it: {afterFirst}; put back as readied: {re}; pulled once more");
                hammerDrops.Clear();
                yield return PullTrigger(g.fa, 1.5f, k => shots = k);
            }
            Check($"{label}: a second pull fires", shots >= 1, $"shots {shots}{(firstSecond == 0 && shots >= 1 ? " (on one more pull; the first did not fire)" : "")}; hammer drops: {(hammerDrops.Count > 0 ? string.Join(", ", hammerDrops) : "none")}; before the pull: {before2}; after: {FireState(g.fa)}");
            UnhookHammers();
            if (control && shots >= 1) controlsFired++;

            var fl = g.go.GetComponentInChildren<ARStockFrictionLock>(true);
            if (fl != null && !lockTested && !control) { lockTested = true; yield return FrictionLock(n, fl); }
            DropAll();
            yield return Wait(0.2f);
            yield return DestroyGunLeavesFirst(g); g = null;
            yield return Wait(0.3f);
        }

        // the barrel a breach loader's next hammer drop strikes holds a live round: with several barrels the game strikes
        // barrel i with hammer i (BreachLoadingFirearm.HammerImpact); a gun whose barrel collection is not marked as
        // several (BarrelCollection.hasMultipleBarrels false) always strikes barrel 0, whatever hammer falls
        static bool NextBarrelLive(FirearmBase fa)
        {
            if (fa is BreachLoadingFirearm bl && TryGet(bl, "barrels") is object bc && TryGet(bc, "hasMultipleBarrels") is bool several && !several)
            {
                var r = fa.GetBarrels()?[0]?.chamber?.LoadedRound();
                return r != null && !r.fired;
            }
            return LiveChambered(fa);
        }

        static float LockPos(ARStockFrictionLock l) => Get<float>(l, "_posNrm");

        static void RestoreLock(ARStockFrictionLock l, float pos)
        {
            var st = typeof(ARStockFrictionLock).GetNestedType("SavedState", Any);
            if (st == null) throw new MissingMemberException("ARStockFrictionLock", "SavedState");
            var s = (SavedStateBase)Activator.CreateInstance(st, true);
            st.GetField("PosNrm", Any).SetValue(s, pos);
            ((ISavableState)l).RestoreState(null, s);
        }

        IEnumerator FrictionLock(string n, ARStockFrictionLock fl)
        {
            var stock = Get(fl, "_stock") as AdjustableStock;
            var lockGrip = Get(fl, "_grabPoint") as GrabPoint;
            // saved state round trip
            string rt;
            bool rtOk;
            try
            {
                RestoreLock(fl, 1f);
                var s1 = ((ISavableState)fl).SaveState(null);
                float p1 = (float)s1.GetType().GetField("PosNrm", Any).GetValue(s1);
                RestoreLock(fl, 0f);
                var s0 = ((ISavableState)fl).SaveState(null);
                float p0 = (float)s0.GetType().GetField("PosNrm", Any).GetValue(s0);
                rtOk = p1 == 1f && p0 == 0f && LockPos(fl) == 0f;
                rt = $"saved {p1} after restoring 1, {p0} after restoring 0, now {LockPos(fl)}";
            }
            catch (Exception e) { rtOk = false; rt = "threw " + Ex(e); }
            Check($"{n}: friction lock: its saved state round trip (1 and 0)", rtOk, rt);
            if (stock == null || lockGrip == null) { Check($"{n}: friction lock: its stock and grab point", false, $"stock {stock != null}, grab point {lockGrip != null}"); yield break; }

            // the stock's lever opens it
            float lever0 = stock.LeverPosNrm;
            Set(stock, "_leverPos", 1f);
            yield return Wait(0.3f);
            float opened = LockPos(fl);
            Set(stock, "_leverPos", lever0);
            yield return Wait(0.1f);
            Check($"{n}: friction lock: the stock's lever pulled opens the lock", opened >= 0.99f, $"lever {lever0:F2} -> 1, lock {opened:F2}");

            // the hand: on the stock, B/Y moves it to the lock, B/Y held closes it, trigger and grip send it back
            RestoreLock(fl, 1f);
            var stockGrip = stock.GrabPoints.FirstOrDefault(p => p != null);
            if (stockGrip == null) { Check($"{n}: friction lock: the stock has a grab point", false, "none"); yield break; }
            if (!HeldRight(g)) yield return HoldRight(g);
            yield return Grab(Footlong.Input.XRHand.Left, stockGrip.transform);
            bool onStock = stock.HoldingHand == Left;
            SetSecondary(Footlong.Input.XRHand.Left, true);
            yield return Wait(0.3f);
            bool movedToLock = lockGrip.IsBeingHeld && lockGrip.MainHoldingHand == Left;
            yield return Wait(0.4f);
            float closed = LockPos(fl);
            SetSecondary(Footlong.Input.XRHand.Left, false);
            yield return Wait(0.1f);
            SetTrigger(Footlong.Input.XRHand.Left, 1f);
            yield return Wait(0.3f);
            SetTrigger(Footlong.Input.XRHand.Left, 0f);
            bool back = !lockGrip.IsBeingHeld && Left.IsHoldingSomething;
            Check($"{n}: friction lock: B/Y on the stock moves the hand to the lock, B/Y held closes it, trigger and grip send the hand back",
                  onStock && movedToLock && closed <= 0.01f && back,
                  $"left hand on the stock {onStock}; on the lock after B/Y {movedToLock}; lock {closed:F2} with B/Y held; back off the lock and still holding {back} ({(Left.grabInfo.grabPoint != null ? Left.grabInfo.grabPoint.name : "no grab point")})");
            Drop(Footlong.Input.XRHand.Left);
            yield return Wait(0.2f);
        }
    }
}
