using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using Footlong;
using Footlong.Content;
using Footlong.Serialization;
using UnityEngine;

namespace PortTest
{
    // -porttest-meatmas (desktop, Hub): the Meatmas gifts of game build v200609. It writes the profile (the opened
    // gifts are saved), so it runs only with a scratch save folder (-recomp-userdata, as selftest.py gives every probe)
    // and fails at once without one.
    //   spawner    the scene has a MeatmasGiftSpawner with gifts and its box item; no "[MeatmasGiftSpawner]" error
    //   boxes      every gift not yet opened has its box (a StoreBox) spawned near its spawn point, holding the
    //              gift's item and count; the box is neither saved nor storable (its SerializableObjectRoot and
    //              Storable off)
    //   open       a gift box opened (StoreBox.Open, what tearing the tag calls) spawns its item and additional items,
    //              the box is gone, the gift's ID is in the opened list, no exception or error is logged
    //   saved      the profile file of the gift group (SavedMeatmasGiftState) on disk names the opened ID; the
    //              spawner's SpawnGifts run again reads it back (LoadSavedData) and does not respawn the opened gift
    //   held       a second gift opened while the right hand holds its box: the hand ends up holding the gift's item
    //   box item   the MeatmasBox item spawned alone, filled (SetContents) and opened, gives its content; a
    //              MaterialRandomizer on it picks the same material for the same seed and keeps it through its saved state
    // Logs "[PortTest] meatmas: <check>: PASS|FAIL (...)" and "[PortTest] meatmas: N passed, M failed".
    public sealed class MeatmasGiftProbe : NewBuildProbe
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void InstallMe() => Install<MeatmasGiftProbe>("-porttest-meatmas");

        protected override string Tag => "meatmas";
        readonly List<string> problems = new List<string>();
        bool listening;
        readonly List<GameObject> spawned = new List<GameObject>();

        void OnLogMessage(string condition, string stack, LogType type)
        {
            if (!listening || condition == null || condition.StartsWith("[PortTest]")) return;
            if (type == LogType.Exception || type == LogType.Error || condition.Contains("[MeatmasGiftSpawner"))
                problems.Add(type + ": " + (condition.Length > 160 ? condition.Substring(0, 160) : condition));
        }

        void OnEnable() { Application.logMessageReceived += OnLogMessage; }
        void OnDisable() { Application.logMessageReceived -= OnLogMessage; }

        protected override void Cleanup()
        {
            DropAll();
            foreach (var o in spawned) if (o != null) DestroyItem(o);
        }

        static string Arg(string name)
        {
            var a = Environment.GetCommandLineArgs();
            int i = Array.IndexOf(a, name);
            return i >= 0 && i + 1 < a.Length ? a[i + 1] : null;
        }

        static IEnumerable<GameObject> ItemsOf(ItemDef def) =>
            FindObjectsByType<SerializableObjectRoot>(FindObjectsInactive.Exclude, FindObjectsSortMode.None)
                .Where(s => s != null && DefOf(s) == def).Select(s => s.gameObject);

        static ItemDef DefOf(SerializableObjectRoot s) => s != null && s.ItemDef.TryGetAsset(out var d) ? d : null;

        protected override IEnumerator Run()
        {
            yield return RunInner();
            yield return DestroyAllLeavesFirst(spawned);
        }

        IEnumerator RunInner()
        {
            string userdata = Arg("-recomp-userdata");
            if (!Check("set-up: a scratch save folder (-recomp-userdata)", !string.IsNullOrEmpty(userdata), "the probe writes the profile: never without a folder of its own")) yield break;
            yield return WaitForGame();
            if (!Check("set-up: both hands on the desktop rig", player != null && PrepareHands(), "player and HandTrackingDriver's controllers")) yield break;
            listening = true;

            var spawners = FindObjectsByType<MeatmasGiftSpawner>(FindObjectsInactive.Include, FindObjectsSortMode.None);
            var sp = spawners.FirstOrDefault(s => s != null && Get<Array>(s, "_gifts").Length > 0);
            Check("spawner: the scene has a MeatmasGiftSpawner with gifts", sp != null,
                  $"{spawners.Length} spawner(s) in '{UnityEngine.SceneManagement.SceneManager.GetActiveScene().name}'" + (sp != null ? $", group {sp.GiftGroupID}, {Get<Array>(sp, "_gifts").Length} gift(s), active {sp.isActiveAndEnabled}" : ""));
            if (sp != null) yield return Gifts(sp, userdata);
            yield return BoxItem();
            listening = false;
            Check("log: no exception, error, or spawner error while the gifts were spawned and opened", problems.Count == 0, problems.Count == 0 ? "none" : string.Join(" | ", problems.Take(6)));
        }

        IEnumerator Gifts(MeatmasGiftSpawner sp, string userdata)
        {
            var gifts = Get<Array>(sp, "_gifts").Cast<MeatmasGiftSpawner.Gift>().ToArray();
            var opened = Get<List<string>>(sp, "_openedGifts");
            var boxes = new List<string>();
            bool boxesOk = true;
            foreach (var gift in gifts)
            {
                var box = Get(gift, "_spawnedGift") as StoreBox;
                if (opened.Contains(gift.ID)) { boxes.Add($"{gift.ID}: opened before"); continue; }
                gift.Item.TryGetAsset(out var item);
                var sor = box != null ? box.GetComponent<SerializableObjectRoot>() : null;
                var sto = box != null ? box.GetComponent<Storable>() : null;
                bool ok = box != null && item != null && box.Contents == item && box.ContentsQuantity == gift.ItemCount
                          && Vector3.Distance(box.transform.position, gift.SpawnPoint.WorldPosition(sp.transform)) < 1.5f
                          && (sor == null || !sor.enabled) && (sto == null || !sto.enabled);
                if (!ok) boxesOk = false;
                boxes.Add($"{gift.ID}: box {(box != null ? "spawned" : "MISSING")}, item {(item != null ? item.name : "none")} x{gift.ItemCount}" +
                          (box != null ? $", holds {(box.Contents != null ? box.Contents.name : "none")} x{box.ContentsQuantity}, {Vector3.Distance(box.transform.position, gift.SpawnPoint.WorldPosition(sp.transform)):F2} m from its point, saved {(sor != null && sor.enabled)}, storable {(sto != null && sto.enabled)}" : ""));
            }
            Check("boxes: every gift not yet opened has its box with the gift's item and count, not saved, not storable", boxesOk && gifts.Length > 0, string.Join(" | ", boxes));

            var toOpen = gifts.Where(x => Get(x, "_spawnedGift") is StoreBox b && b != null).ToList();
            if (toOpen.Count == 0) { Check("open: a gift box to open", false, "none spawned"); yield break; }

            // ---- open the first
            var first = toOpen[0];
            first.Item.TryGetAsset(out var firstItem);
            var box1 = (StoreBox)Get(first, "_spawnedGift");
            var before = firstItem != null ? new HashSet<GameObject>(ItemsOf(firstItem)) : new HashSet<GameObject>();
            int extraBefore = first.AdditionalItems.Sum(a => a.Item.TryGetAsset(out var ai) ? ItemsOf(ai).Count() : 0);
            int problemsBefore = problems.Count;
            string threw = null;
            try { box1.Open(); } catch (Exception e) { threw = Ex(e); }
            yield return Wait(0.6f);
            var newItems = firstItem != null ? ItemsOf(firstItem).Where(o => !before.Contains(o)).ToList() : new List<GameObject>();
            spawned.AddRange(newItems);
            int extraAfter = first.AdditionalItems.Sum(a => a.Item.TryGetAsset(out var ai) ? ItemsOf(ai).Count() : 0);
            Check("open: the gift's item and additional items spawn, the box is gone, the ID is in the opened list, nothing thrown",
                  threw == null && newItems.Count >= first.ItemCount && extraAfter - extraBefore >= first.AdditionalItems.Length && box1 == null && opened.Contains(first.ID) && problems.Count == problemsBefore,
                  $"{first.ID}: opened {(threw ?? "without an exception")}; new {(firstItem != null ? firstItem.name : "?")} x{newItems.Count} (expected {first.ItemCount}); additional items +{extraAfter - extraBefore} (expected {first.AdditionalItems.Length}); box gone {box1 == null}; in the opened list {opened.Contains(first.ID)}; new log problems {problems.Count - problemsBefore}");

            // ---- saved
            yield return Wait(1.5f);
            string file = null, text = null;
            try
            {
                foreach (var f in Directory.GetFiles(userdata, "*" + sp.GiftGroupID + "*", SearchOption.AllDirectories))
                {
                    file = f;
                    text = f.EndsWith(".gz") ? ReadGz(f) : File.ReadAllText(f);
                    break;
                }
            }
            catch (Exception e) { text = "reading threw " + Ex(e); }
            Check("saved: the gift group's profile file names the opened gift", text != null && text.Contains(first.ID), file != null ? $"{Path.GetFileName(file)}: {(text != null && text.Contains(first.ID) ? "has" : "does NOT have")} '{first.ID}'" : $"no file named like '{sp.GiftGroupID}' under the save folder");

            opened.Clear();
            int boxesBefore = FindObjectsByType<StoreBox>(FindObjectsSortMode.None).Length;
            try { sp.SpawnGifts(); } catch (Exception e) { threw = Ex(e); }
            yield return Wait(0.5f);
            bool reread = opened.Contains(first.ID);
            bool respawned = Get(first, "_spawnedGift") is StoreBox rb && rb != null;
            Check("saved: SpawnGifts again reads the opened gift back and does not respawn it", reread && !respawned,
                  $"read back {reread} ({string.Join(", ", opened)}), respawned {respawned}, store boxes {boxesBefore} -> {FindObjectsByType<StoreBox>(FindObjectsSortMode.None).Length}");

            // ---- open the second while held
            if (toOpen.Count < 2) { Log("INFO only one gift: the held opening is not checked"); yield break; }
            var second = toOpen[1];
            second.Item.TryGetAsset(out var secondItem);
            var box2 = Get(second, "_spawnedGift") as StoreBox;
            if (box2 == null) { Check("held: the second gift's box", false, "gone"); yield break; }
            var kin = box2.GetComponentsInChildren<Rigidbody>().ToDictionary(r => r, r => r.isKinematic);
            foreach (var r in kin.Keys) r.isKinematic = true;
            box2.transform.position = Front(0.4f, 0.2f);
            yield return Grab(Footlong.Input.XRHand.Right, box2.transform);
            foreach (var kv in kin) if (kv.Key != null) kv.Key.isKinematic = kv.Value;
            bool heldBox = Right.IsHoldingSomething;
            var before2 = secondItem != null ? new HashSet<GameObject>(ItemsOf(secondItem)) : new HashSet<GameObject>();
            threw = null;
            try { box2.Open(); } catch (Exception e) { threw = Ex(e); }
            yield return Wait(0.6f);
            // what the hand holds: the item itself (a count of 1), or, for several, the game's multi-grab of them
            // (StoreBox.Open: MultiGrabInstance.Create; the hand then holds the compound's "Affixment Root"); the
            // items are found under the held object's root and among the right hand's multi-grab children
            var holding = Right.HoldingInteractable;
            var held = new HashSet<SerializableObjectRoot>();
            if (holding != null) foreach (var s2 in holding.transform.root.GetComponentsInChildren<SerializableObjectRoot>(true)) held.Add(s2);
            foreach (var mg in FindObjectsByType<MultiGrabInstance>(FindObjectsSortMode.None))
                if (mg != null && mg.hand == Footlong.Input.XRHand.Right)
                    foreach (var c in mg.children) if (c != null) foreach (var s2 in c.GetComponentsInChildren<SerializableObjectRoot>(true)) held.Add(s2);
            int heldGift = held.Count(x => DefOf(x) == secondItem && !before2.Contains(x.gameObject));
            int heldOther = held.Count(x => DefOf(x) != secondItem);
            Check("held: a gift opened in the hand leaves the hand holding its item (all of the gift's count, newly spawned, nothing else)",
                  heldBox && threw == null && holding != null && heldGift == second.ItemCount && heldOther == 0,
                  $"held the box {heldBox}; opened {(threw ?? "without an exception")}; the hand holds '{(holding != null ? holding.name : "nothing")}': {heldGift} new {(secondItem != null ? secondItem.name : "?")} of {second.ItemCount} expected, {heldOther} other item(s)");
            foreach (var x in held) if (x != null) spawned.Add(x.gameObject);
            Drop(Footlong.Input.XRHand.Right);
            yield return Wait(0.2f);
        }

        IEnumerator BoxItem()
        {
            var boxDef = FindItem("MeatmasBox");
            var content = FindItem("M1911A1");
            if (!Check("box item: MeatmasBox is in the content", boxDef != null && content != null, $"MeatmasBox {boxDef != null}")) yield break;
            var go = Items.SpawnItem(boxDef, Front(0.6f, 0.1f), Quaternion.identity);
            spawned.Add(go);
            var box = go != null ? go.GetComponentInChildren<StoreBox>() : null;
            if (!Check("box item: it spawns with a StoreBox", box != null, go != null ? go.name : "nothing spawned")) yield break;

            var mr = go.GetComponentInChildren<MaterialRandomizer>(true);
            if (mr != null)
            {
                string note; bool ok;
                try
                {
                    var rends = Get<Renderer[]>(mr, "renderers");
                    mr.SetSeed(12345);
                    var m1 = rends.Length > 0 ? rends[0].sharedMaterial : null;
                    var saved = mr.SaveState(null);
                    mr.SetSeed(54321);
                    mr.SetSeed(12345);
                    var m2 = rends.Length > 0 ? rends[0].sharedMaterial : null;
                    mr.SetSeed(99);
                    mr.RestoreState(null, saved);
                    var m3 = rends.Length > 0 ? rends[0].sharedMaterial : null;
                    ok = rends.Length > 0 && m1 != null && m1 == m2 && m1 == m3;
                    note = $"{rends.Length} renderer(s), {Get<Material[]>(mr, "mats").Length} material(s); seed 12345 -> {(m1 != null ? m1.name : "none")} twice {m1 == m2}, kept through its saved state {m1 == m3}";
                }
                catch (Exception e) { ok = false; note = "threw " + Ex(e); }
                Check("box item: its MaterialRandomizer is deterministic and keeps its pick through its saved state", ok, note);
            }
            else Log("INFO the MeatmasBox has no MaterialRandomizer");

            var before = new HashSet<GameObject>(ItemsOf(content));
            string threw = null;
            try { box.SetContents(content, 1); box.Open(); } catch (Exception e) { threw = Ex(e); }
            yield return Wait(0.6f);
            var got = ItemsOf(content).Where(o => !before.Contains(o)).ToList();
            spawned.AddRange(got);
            Check("box item: filled and opened, it gives its content", threw == null && got.Count == 1 && box == null, $"{(threw ?? "no exception")}; new {content.name} x{got.Count}; box gone {box == null}");
        }

        static string ReadGz(string path)
        {
            using (var fs = File.OpenRead(path))
            using (var gz = new GZipStream(fs, CompressionMode.Decompress))
            using (var r = new StreamReader(gz))
                return r.ReadToEnd();
        }
    }
}
