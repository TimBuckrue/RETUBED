using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using Footlong;
using UnityEngine;

namespace PortTest
{
    // -porttest-knuckles (desktop, Hub): the melee items a new game build adds, from the new build's item list
    // (-porttest-new-items, recomp/dev/new_content.py: the items whose probe is "knuckles"; for v200609 the brass
    // knuckles BrassKnuckles_Beat and BrassKnuckles_Meat), with the once-per-collider rule of v200599 that MeleeOnceProbe checks on the
    // Hammer (MeleeWeapon.touchedThisFrame, cleared by its FixedUpdate through UpdateManager). For each:
    //   spawn      it spawns with a MeleeWeapon, a Throwable, and a Rigidbody, and the weapon is an IOnUpdate in
    //              UpdateManager's list as FixedUpdate
    //   punch      held in the right hand and swung through a probe target (a kinematic body whose collider has an
    //              IGetBluntHit): at least one blunt hit, never two in one physics step
    //   once       thrown by the game's Throwable.Throw at the target, each collision delivered twice in the same step
    //              (the probe calls OnCollisionEnter a second time): exactly one blunt hit in every step with a collision
    // (v200609 removed the game's "Melee weapon ... hitting collider ..." log line, so no log line is expected.)
    // Logs "[PortTest] knuckles: <check>: PASS|FAIL (...)" and "[PortTest] knuckles: N passed, M failed".
    public sealed class BrassKnucklesProbe : NewBuildProbe
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void InstallMe() => Install<BrassKnucklesProbe>("-porttest-knuckles");

        protected override string Tag => "knuckles";
        static int step;
        GameObject item, tgo;

        void FixedUpdate() { step++; }

        sealed class Target : MonoBehaviour, IGetBluntHit
        {
            public readonly List<int> hits = new List<int>();
            public void BluntHit(BluntHitSummary summary) { hits.Add(step); }
        }

        sealed class Relay : MonoBehaviour
        {
            public MeleeWeapon weapon; public Collider target; public MethodInfo enter;
            public readonly List<int> calls = new List<int>(); public string error;
            void OnCollisionEnter(Collision c)
            {
                if (c.collider != target) return;
                calls.Add(step);
                try { enter.Invoke(weapon, new object[] { c }); }
                catch (Exception e) { error = Ex(e); }
            }
        }

        protected override void Cleanup()
        {
            DropAll();
            if (item != null) DestroyItem(item);
            if (tgo != null) Destroy(tgo);
        }

        static int MaxPerStep(List<int> hits)
        {
            var d = new Dictionary<int, int>();
            int m = 0;
            foreach (var s in hits) { d[s] = d.TryGetValue(s, out var c) ? c + 1 : 1; m = System.Math.Max(m, d[s]); }
            return m;
        }

        protected override IEnumerator Run()
        {
            yield return WaitForGame();
            if (!Check("set-up: both hands on the desktop rig", player != null && PrepareHands(), "player and HandTrackingDriver's controllers")) yield break;
            var enter = typeof(MeleeWeapon).GetMethod("OnCollisionEnter", Any, null, new[] { typeof(Collision) }, null);
            var lst = typeof(UpdateManager).GetField("behaviours", Any)?.GetValue(null) as List<IOnUpdate>;
            var typ = typeof(UpdateManager).GetField("types", Any)?.GetValue(null) as List<UpdateType>;
            var newItems = NewItems();
            var names = ItemsFor(newItems, "knuckles").Select(x => x.name).ToList();
            Log($"INFO the new build's melee items for this probe: {(names.Count > 0 ? string.Join(", ", names) : "none")}");
            foreach (var n in names)
            {
                var def = FindItem(n);
                if (!Check($"{n}: in the content", def != null, "")) continue;
                DropAll(); yield return Wait(0.2f);
                var spot = Front(1.0f, -0.1f);
                item = Items.SpawnItem(def, spot, Quaternion.LookRotation(Forward));
                var mw = item != null ? item.GetComponentInChildren<MeleeWeapon>() : null;
                var th = item != null ? item.GetComponentInChildren<Throwable>() : null;
                var rb = mw != null ? mw.Rigidbody : null;
                yield return Steps(3);
                var asUpd = (object)mw as IOnUpdate;
                string where = asUpd == null ? "not an IOnUpdate" : lst == null || typ == null ? "UpdateManager's lists not found"
                    : asUpd.Index >= 0 && asUpd.Index < lst.Count && ReferenceEquals(lst[asUpd.Index], asUpd) ? "in the list as " + typ[asUpd.Index] : "not in the list";
                if (!Check($"{n}: spawns as a melee weapon (MeleeWeapon, Throwable, Rigidbody), in UpdateManager's list as FixedUpdate",
                           mw != null && th != null && rb != null && enter != null && where == "in the list as " + UpdateType.FixedUpdate,
                           $"MeleeWeapon {mw != null}, Throwable {th != null}, Rigidbody {rb != null}, OnCollisionEnter {enter != null}, {where}"))
                { DestroyItem(item); item = null; continue; }

                // the target
                tgo = GameObject.CreatePrimitive(PrimitiveType.Cube);
                tgo.name = "PortTest.KnuckleTarget";
                tgo.transform.localScale = new Vector3(0.25f, 0.25f, 0.25f);
                var side = Vector3.Cross(Vector3.up, Forward);
                tgo.transform.position = Front(0.55f, 0.2f) + side * 0.25f;
                var trb = tgo.AddComponent<Rigidbody>(); trb.isKinematic = true; trb.useGravity = false;
                var target = tgo.AddComponent<Target>();
                var tcol = tgo.GetComponent<Collider>();

                // ---- a punch with the knuckles held
                var kin = item.GetComponentsInChildren<Rigidbody>(true);
                foreach (var r in kin) r.isKinematic = true;
                var grip = th.preferredGrabPoint != null ? th.preferredGrabPoint.transform : item.transform;
                item.transform.position = Front(0.4f, 0.3f) - side * 0.15f;
                yield return Grab(Footlong.Input.XRHand.Right, grip);
                foreach (var r in kin) if (r != null) r.isKinematic = false;
                bool held = Right.IsHoldingSomething;
                yield return Wait(0.3f);
                var ctrl = Ctrl(Footlong.Input.XRHand.Right);
                var startPos = tgo.transform.position - side * 0.45f;
                PutController(Footlong.Input.XRHand.Right, startPos - (Right.transform.position - ctrl.position), ctrl.rotation);
                yield return Wait(0.4f);
                target.hits.Clear();
                yield return MoveController(Footlong.Input.XRHand.Right, side * 0.9f, 0.12f);
                yield return Wait(0.4f);
                var punch = new List<int>(target.hits);
                Check($"{n}: punch: held and swung through the target, at least one blunt hit, never two in one physics step",
                      held && punch.Count >= 1 && MaxPerStep(punch) == 1, $"held {held}; blunt hits {punch.Count}, at most {MaxPerStep(punch)} in one step");
                Drop(Footlong.Input.XRHand.Right);
                yield return Wait(0.4f);

                // ---- thrown, each collision delivered twice in the same step
                var relay = rb.gameObject.AddComponent<Relay>();
                relay.weapon = mw; relay.target = tcol; relay.enter = enter;
                rb.isKinematic = true;
                var from = tgo.transform.position - side * 0.6f;
                rb.position = from; item.transform.position = from;
                yield return Steps(2);
                rb.isKinematic = false; rb.useGravity = true;
                rb.linearVelocity = Vector3.zero; rb.angularVelocity = Vector3.zero;
                target.hits.Clear();
                try { th.Throw(side * 6f + Vector3.up * 0.4f, Vector3.zero); } catch (Exception e) { Log("INFO Throwable.Throw threw " + Ex(e)); }
                float t0 = Time.realtimeSinceStartup;
                while (Time.realtimeSinceStartup - t0 < 1.5f) yield return new WaitForFixedUpdate();
                var callSteps = new HashSet<int>(relay.calls);
                bool everyOne = true;
                foreach (var s in callSteps) if (target.hits.FindAll(x => x == s).Count != 1) everyOne = false;
                Check($"{n}: once: thrown at the target with each collision delivered twice in a step, one blunt hit in every step with a collision",
                      relay.calls.Count > 0 && target.hits.Count > 0 && MaxPerStep(target.hits) == 1 && everyOne && relay.error == null,
                      $"collisions {relay.calls.Count} in {callSteps.Count} step(s); blunt hits {target.hits.Count}, at most {MaxPerStep(target.hits)} in one step" + (relay.error != null ? "; the second call threw " + relay.error : ""));
                Destroy(relay);
                DestroyItem(item); item = null;
                Destroy(tgo); tgo = null;
                yield return Wait(0.3f);
            }
        }
    }
}
