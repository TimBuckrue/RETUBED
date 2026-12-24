using System;
using System.Collections;
using System.Linq;
using Footlong;
using Footlong.FirearmModules;
using UnityEngine;

namespace PortTest
{
    // -porttest-carrierholdopen (desktop, Hub): the magazine carrier's hold-open of game build v200609
    // (MagazineCarrierLifter: when its carrier is empty the hold-open engages and blocks the bolt; it is released by
    // a BoltCatchInteraction of the new RoundCarrierHoldOpen kind, or by a hand passing through the new
    // MagazineCarrierHoldOpenReleaseTrigger, which calls PressHoldOpen). On every firearm among SPAS12,
    // CortariShotgun_12Gauge, Model37, Model37_Stakeout, USAS12 whose carrier has a hold-open, held in the right hand
    // and empty:
    //   engaged    HoldOpenMechanicallyEngaged() with an empty carrier, GetHoldOpenPos() 1 with nothing pressed
    //   press      PressHoldOpen() releases it (GetHoldOpenPos() 0) for its 0.25 s, then it engages again
    //   trigger    a body moved through each MagazineCarrierHoldOpenReleaseTrigger faster than its threshold, in the
    //              threshold's direction, releases it
    //   button     the RoundCarrierHoldOpen interaction pressed with B/Y releases it (HoldOpenInteractionPressPos)
    //   loaded     a round on the carrier (TryLoad) disengages it
    // At least one firearm must have a hold-open (the SPAS-12's carrier is wired to its action lock).
    // Logs "[PortTest] carrierholdopen: <check>: PASS|FAIL (...)" and "[PortTest] carrierholdopen: N passed, M failed".
    public sealed class CarrierHoldOpenProbe : NewBuildProbe
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void InstallMe() => Install<CarrierHoldOpenProbe>("-porttest-carrierholdopen");

        protected override string Tag => "carrierholdopen";
        static readonly string[] Names = { "SPAS12", "CortariShotgun_12Gauge", "Model37", "Model37_Stakeout", "USAS12" };
        GameObject go, body;

        protected override void Cleanup()
        {
            DropAll();
            if (body != null) Destroy(body);
            if (go != null) DestroyItem(go);
        }

        protected override IEnumerator Run()
        {
            yield return WaitForGame();
            if (!Check("set-up: both hands on the desktop rig", player != null && PrepareHands(), "player and HandTrackingDriver's controllers")) yield break;
            int withHoldOpen = 0;
            foreach (var n in Names)
            {
                var def = FindItem(n);
                if (def == null) { Log($"INFO {n}: not in the content"); continue; }
                DropAll(); yield return Wait(0.2f);
                go = Items.SpawnItem(def, Front(), Quaternion.LookRotation(Forward));
                var fa = go != null ? go.GetComponentInChildren<FirearmBase>() : null;
                var carrier = go != null ? go.GetComponentsInChildren<MagazineCarrierLifter>(true).FirstOrDefault(c => Get<bool>(c, "_hasHoldOpen")) : null;
                if (fa == null || carrier == null)
                {
                    Log($"INFO {n}: {(fa == null ? "no firearm" : "no carrier with a hold-open")}");
                    DestroyItem(go); go = null; continue;
                }
                withHoldOpen++;
                var gun = new Gun { name = n, def = def, go = go, fa = fa };
                yield return HoldRight(gun);
                yield return Wait(0.3f);
                bool engaged = carrier.HoldOpenMechanicallyEngaged();
                float pos = carrier.GetHoldOpenPos();
                Check($"{n}: engaged: the empty carrier engages the hold-open, nothing pressed", engaged && pos > 0.99f,
                      $"engaged {engaged}, hold-open position {pos:F2}, carrier {carrier.CarrierPosNrm:F2} (highest {carrier.HighestCarrierPosNrm:F2}), held {HeldRight(gun)}");

                carrier.PressHoldOpen();
                float during = carrier.GetHoldOpenPos();
                yield return Wait(0.45f);
                float afterPress = carrier.GetHoldOpenPos();
                Check($"{n}: press: PressHoldOpen releases it for its 0.25 s, then it engages again", during < 0.01f && afterPress > 0.99f, $"{during:F2} right after, {afterPress:F2} 0.45 s later");

                var triggers = go.GetComponentsInChildren<MagazineCarrierHoldOpenReleaseTrigger>(true);
                foreach (var t in triggers)
                {
                    float seen = 1f;
                    yield return ThroughTrigger(t, carrier, v => seen = v);
                    Check($"{n}: trigger: a body through '{t.name}' faster than its threshold releases it", seen < 0.01f, $"lowest hold-open position seen {seen:F2}");
                    yield return Wait(0.4f);
                }
                if (triggers.Length == 0) Log($"INFO {n}: no MagazineCarrierHoldOpenReleaseTrigger");

                var button = go.GetComponentsInChildren<BoltCatchInteraction>(true).FirstOrDefault(b => Get<BoltCatchInteraction.InteractionType>(b, "_type") == BoltCatchInteraction.InteractionType.RoundCarrierHoldOpen);
                if (button != null)
                {
                    // the press goes to the hand that holds the button's grab point (FirearmInteractionManager.
                    // CheckComponentInput reads the input of GetGrabPoint().MainHoldingHand): the firearm's main grip
                    // (the right hand here) or a grab point of its own, which the left hand takes first
                    var bgp = button.GetGrabPoint();
                    var gun2 = new Gun { name = n, def = def, go = go, fa = fa };
                    if (!HeldRight(gun2)) yield return HoldRight(gun2);
                    if (bgp != null && !bgp.IsBeingHeld) { yield return Grab(Footlong.Input.XRHand.Left, bgp.transform); yield return Wait(0.3f); }
                    var holder = bgp != null ? bgp.MainHoldingHand : null;
                    var hand = holder != null ? holder.xrHand : Footlong.Input.XRHand.Right;
                    string why = $"grab type {TryGet(button, "grabType")}, grab point '{(bgp != null ? bgp.name : "none")}' held by {(holder != null ? holder.xrHand.ToString() : "nobody")}; " +
                                 $"disengage handedness {TryGet(button, "disengageHandedness")}, engage {TryGet(button, "engageHandedness")}; " +
                                 $"accepts B/Y from that hand {button.CheckInput(hand, false, true)}, priority {button.InteractionPriority()} (input priority {button.IsBoltCatchInputPriority()})";
                    float low = 1f, press = 0f;
                    SetSecondary(hand, true);
                    float t0 = Time.realtimeSinceStartup;
                    while (Time.realtimeSinceStartup - t0 < 0.5f) { low = Mathf.Min(low, carrier.GetHoldOpenPos()); press = Mathf.Max(press, button.PressPositionNrm); yield return null; }
                    SetSecondary(hand, false);
                    yield return Wait(0.3f);
                    Check($"{n}: button: the hold-open button on B/Y (the hand on its grab point) releases it", holder != null && low < 0.5f,
                          $"{why}; button press reached {press:F2}, lowest hold-open position {low:F2}");
                    Drop(Footlong.Input.XRHand.Left);
                    yield return Wait(0.2f);
                }
                else Log($"INFO {n}: no RoundCarrierHoldOpen interaction");

                // a round put on the carrier (MagazineCarrierLifter.TryLoad, the carrier's own hand-load entry)
                var rdef = DefaultRoundFor(def, fa);
                bool took = false; string how;
                try { took = rdef != null && carrier.TryLoad(new RoundData(rdef), null, null); } catch (Exception e) { Log($"INFO {n}: TryLoad threw {Ex(e)}"); }
                how = took ? "TryLoad put it on the carrier" : $"TryLoad refused {(rdef != null ? rdef.name : "(no default round)")}";
                yield return Wait(0.3f);
                bool engagedAfter = carrier.HoldOpenMechanicallyEngaged();
                Check($"{n}: loaded: a round on the carrier disengages the hold-open", rdef != null && !engagedAfter && carrier.GetHoldOpenPos() < 0.01f,
                      $"{how}; engaged {engagedAfter}, position {carrier.GetHoldOpenPos():F2}");
                DropAll(); yield return Wait(0.2f);
                yield return DestroyCompound(go); go = null;
            }
            Check("carrier: at least one firearm has a carrier hold-open", withHoldOpen > 0, $"{withHoldOpen} of {Names.Length}");
        }

        // a small body (the right hand's layer, no gravity) sent through the trigger along its threshold direction
        IEnumerator ThroughTrigger(MagazineCarrierHoldOpenReleaseTrigger t, MagazineCarrierLifter carrier, Action<float> lowest)
        {
            var thr = Get<Vector3>(t, "velocityThreshold");
            var dir = (t.transform.rotation * (thr.sqrMagnitude > 0 ? thr.normalized : Vector3.right)).normalized;
            float speed = thr.magnitude * 3f + 0.5f;
            body = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            body.name = "PortTest.HoldOpenFinger";
            body.transform.localScale = Vector3.one * 0.02f;
            body.layer = Right.gameObject.layer;
            var rb = body.AddComponent<Rigidbody>();
            rb.useGravity = false;
            rb.collisionDetectionMode = CollisionDetectionMode.ContinuousSpeculative;
            rb.position = t.transform.position - dir * 0.08f;
            body.transform.position = rb.position;
            yield return new WaitForFixedUpdate();
            rb.linearVelocity = dir * speed;
            float low = 1f, t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < 0.35f) { low = Mathf.Min(low, carrier.GetHoldOpenPos()); yield return null; }
            Destroy(body); body = null;
            lowest(low);
        }
    }
}
