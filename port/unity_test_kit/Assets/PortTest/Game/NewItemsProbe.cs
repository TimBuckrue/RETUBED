using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using Footlong;
using Footlong.Content;
using Footlong.Serialization;
using UnityEngine;

namespace PortTest
{
    // -porttest-newitems (desktop, Hub): the coverage gate of a new build's item list and the items no other probe
    // takes. The list (-porttest-new-items) is recomp/dev/new_content.py's comparison of the two builds' content.
    //   coverage   every new item has a probe ("new kind, not covered" fails, one check per item), and every class
    //              that is new in this build's code is claimed by a probe (one check per class no probe claims): a new
    //              mechanism cannot pass untested
    //   store box  a new StoreBox item (the items whose probe is "newitems" and kind "storebox") spawns with its
    //              StoreBox, is filled (SetContents, an M1911A1) and opened (StoreBox.Open, what tearing its tag calls):
    //              the content spawns and the box is gone, nothing thrown
    //   plain item a new item of generic parts only (kind "item.plain") spawns with its SerializableObjectRoot, the right
    //              hand takes hold of it, and lets go
    // Logs "[PortTest] newitems: <check>: PASS|FAIL (...)" and "[PortTest] newitems: N passed, M failed".
    public sealed class NewItemsProbe : NewBuildProbe
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void InstallMe() => Install<NewItemsProbe>("-porttest-newitems");

        protected override string Tag => "newitems";
        readonly List<GameObject> spawned = new List<GameObject>();

        protected override void Cleanup()
        {
            DropAll();
            foreach (var o in spawned) if (o != null) DestroyItem(o);
        }

        protected override IEnumerator Run()
        {
            var list = NewItems();
            // the gate
            var uncovered = list.items.Where(x => x != null && x.kind != "shared" && string.IsNullOrEmpty(x.probe)).ToList();
            foreach (var x in uncovered)
                Check($"coverage: {x.name} ({x.kind}) has a probe", false, $"new kind, not covered: classes {string.Join(", ", x.classes ?? new string[0])}");
            foreach (var c in list.added_classes_not_claimed ?? new string[0])
                Check($"coverage: the class {c}, new in this build, is claimed by a probe", false, "new kind, not covered (recomp/dev/new_content.py CLAIMS)");
            Check("coverage: every new item and every new class has a probe", uncovered.Count == 0 && (list.added_classes_not_claimed == null || list.added_classes_not_claimed.Length == 0),
                  $"{list.items.Count(x => x != null && x.kind != "shared")} new items, {(list.added_classes ?? new string[0]).Length} new classes ({string.Join(", ", list.added_classes ?? new string[0])})");

            yield return WaitForGame();
            if (!Check("set-up: both hands on the desktop rig", player != null && PrepareHands(), "player and HandTrackingDriver's controllers")) yield break;
            var mine = ItemsFor(list, "newitems");
            Log($"INFO the new build's items for this probe: {(mine.Count > 0 ? string.Join(", ", mine.Select(x => $"{x.name} ({x.kind})")) : "none")}");
            foreach (var it in mine)
            {
                if (it.kind == "storebox") yield return Guarded(it.name, StoreBoxItem(it));
                else if (it.kind == "item.plain") yield return Guarded(it.name, PlainItem(it));
                else Check($"{it.name}: a kind this probe knows ({it.kind})", false, "new kind, not covered");
            }
            yield return DestroyAllLeavesFirst(spawned);
        }

        static IEnumerable<GameObject> ItemsOf(ItemDef def) =>
            FindObjectsByType<SerializableObjectRoot>(FindObjectsInactive.Exclude, FindObjectsSortMode.None)
                .Where(s => s != null && s.ItemDef.TryGetAsset(out var d) && d == def).Select(s => s.gameObject);

        IEnumerator StoreBoxItem(NewItem it)
        {
            var def = FindItem(it.name);
            var content = FindItem("M1911A1");
            if (!Check($"{it.name}: in the content", def != null && content != null, $"item {def != null}, M1911A1 {content != null}")) yield break;
            var go = Items.SpawnItem(def, Front(0.6f, 0.1f), Quaternion.identity);
            if (go != null) spawned.Add(go);
            var box = go != null ? go.GetComponentInChildren<StoreBox>() : null;
            if (!Check($"{it.name}: spawns with a StoreBox", box != null, go != null ? go.name : "nothing spawned")) yield break;
            var before = new HashSet<GameObject>(ItemsOf(content));
            string threw = null;
            try { box.SetContents(content, 1); box.Open(); } catch (Exception e) { threw = Ex(e); }
            yield return Wait(0.6f);
            var got = ItemsOf(content).Where(o => !before.Contains(o)).ToList();
            spawned.AddRange(got);
            Check($"{it.name}: filled and opened, it gives its content and is gone", threw == null && got.Count == 1 && box == null, $"{(threw ?? "no exception")}; new {content.name} x{got.Count}; box gone {box == null}");
        }

        IEnumerator PlainItem(NewItem it)
        {
            var def = FindItem(it.name);
            if (!Check($"{it.name}: in the content", def != null, "")) yield break;
            var go = Items.SpawnItem(def, Front(0.45f, 0.3f), Quaternion.identity);
            if (go != null) spawned.Add(go);
            var sor = go != null ? go.GetComponentInChildren<SerializableObjectRoot>() : null;
            var inter = go != null ? go.GetComponentInChildren<Interactable>() : null;
            if (!Check($"{it.name}: spawns as a saveable item with an Interactable", sor != null && inter != null, $"SerializableObjectRoot {sor != null}, Interactable {inter != null}")) yield break;
            var kin = go.GetComponentsInChildren<Rigidbody>(true).ToDictionary(r => r, r => r.isKinematic);
            foreach (var r in kin.Keys) r.isKinematic = true;
            var grip = inter.GrabPoints != null && inter.GrabPoints.Count > 0 && inter.GrabPoints[0] != null ? inter.GrabPoints[0].transform : go.transform;
            yield return Grab(Footlong.Input.XRHand.Right, grip);
            foreach (var kv in kin) if (kv.Key != null) kv.Key.isKinematic = kv.Value;
            bool held = Right.IsHoldingSomething && Right.HoldingInteractable != null && Right.HoldingInteractable.transform.root == go.transform.root;
            Check($"{it.name}: the right hand takes hold of it", held, $"holding {(Right.HoldingInteractable != null ? Right.HoldingInteractable.name : "nothing")}");
            Drop(Footlong.Input.XRHand.Right);
            yield return Wait(0.3f);
        }
    }
}
