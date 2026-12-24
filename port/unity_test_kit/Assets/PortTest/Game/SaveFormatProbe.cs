using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using Footlong;
using Footlong.Content;
using Footlong.Serialization;
using UnityEngine;

namespace PortTest
{
    // -porttest-saveformat (desktop, Hub): the save format of game build v200609. The update added one field to a saved
    // object (CompoundObjectState.ObjectState.ScoreableLoot, from SerializableObjectRoot.ScoreableLoot, set by
    // Items.SetScoreableLoot on Facility loot) and three savable components (SPASPumpHandle, ARStockFrictionLock,
    // MaterialRandomizer). Saves are Newtonsoft JSON (SaveManager.GetJsonSettings), written gzipped by the game's
    // VaultSystem into the probe's own save folder (-recomp-userdata, required: it fails at once without one).
    //   loot       an M1911A1 (magazine in) marked as scoreable loot: the saved state has ScoreableLoot true, the
    //              JSON on disk has it, the game's loader reads it back, and the restored copy is scoreable loot
    //   plain      an unmarked item saves ScoreableLoot false and restores unmarked
    //   old shape  the same file with every "ScoreableLoot" key taken out (a v200599-shaped save): the game's loader
    //              reads it, ScoreableLoot is false, the restored copy is a whole M1911A1 with its magazine and rounds
    //   new parts  a SPAS12 in pump mode, a CivFlattopAR15 with its friction lock closed (0), and a MeatmasBox whose
    //              MaterialRandomizer picked an index, saved to disk and read back: each restored copy keeps them
    //   scene      ObjectSerialization.SaveSceneState throws NullReferenceException with objects in the scene: the
    //              game's own v200609 behavior (it reads its null root before the fallback; the machine code does the
    //              same), whose only callers are the VendO vault's scene panel, so saving a scene to the vault fails on
    //              Quest too; and the scene file through the paths that work: the scene's compounds serialized each with
    //              its root (SaveObjectStates), VaultSystem.SaveScene / GetSavedScene with the same count, one restored
    // The probe's vault files are deleted at the end.
    // Logs "[PortTest] saveformat: <check>: PASS|FAIL (...)" and "[PortTest] saveformat: N passed, M failed".
    public sealed class SaveFormatProbe : NewBuildProbe
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void InstallMe() => Install<SaveFormatProbe>("-porttest-saveformat");

        protected override string Tag => "saveformat";
        readonly List<GameObject> spawned = new List<GameObject>();
        readonly List<string> vaultFiles = new List<string>();
        string userdata;

        protected override void Cleanup()
        {
            foreach (var o in spawned) if (o != null) DestroyItem(o);
            foreach (var f in vaultFiles) { try { VaultSystem.DeleteSavedObject(f); } catch (Exception) { } }
            if (userdata != null)
                try { foreach (var f in Directory.GetFiles(userdata, "porttest_saveformat_*", SearchOption.AllDirectories)) File.Delete(f); } catch (Exception) { }
        }

        static string Arg(string name)
        {
            var a = Environment.GetCommandLineArgs();
            int i = Array.IndexOf(a, name);
            return i >= 0 && i + 1 < a.Length ? a[i + 1] : null;
        }

        static string ReadGz(string path)
        {
            using (var fs = File.OpenRead(path))
            using (var gz = new GZipStream(fs, CompressionMode.Decompress))
            using (var r = new StreamReader(gz))
                return r.ReadToEnd();
        }

        static void WriteGz(string path, string text)
        {
            using (var fs = File.Open(path, FileMode.Create))
            using (var gz = new GZipStream(fs, CompressionMode.Compress))
            using (var w = new StreamWriter(gz, new UTF8Encoding(false)))
                w.Write(text);
        }

        string FileOf(string name) => Directory.GetFiles(userdata, name + ".json*", SearchOption.AllDirectories).FirstOrDefault();

        GameObject Spawn(string name, float dx)
        {
            var d = FindItem(name);
            if (d == null) return null;
            var go = Items.SpawnItem(d, Front(0.8f, 0f) + Vector3.Cross(Vector3.up, Forward) * dx, Quaternion.LookRotation(Forward));
            if (go != null) spawned.Add(go);
            return go;
        }

        static SerializableObjectRoot Sor(GameObject go) => go == null ? null : go.GetComponent<SerializableObjectRoot>() ?? go.GetComponentInChildren<SerializableObjectRoot>(true);

        GameObject[] Restore(CompoundObjectState st, float dx)
        {
            var r = ObjectSerialization.RestoreObjects(st, Front(1.0f, -0.2f) + Vector3.Cross(Vector3.up, Forward) * dx, Quaternion.identity);
            if (r != null) spawned.AddRange(r.Where(o => o != null));
            return r;
        }

        protected override IEnumerator Run()
        {
            yield return RunInner();
            yield return DestroyAllLeavesFirst(spawned);
        }

        IEnumerator RunInner()
        {
            userdata = Arg("-recomp-userdata");
            if (!Check("set-up: a scratch save folder (-recomp-userdata)", !string.IsNullOrEmpty(userdata), "the probe writes vault files: never without a folder of its own")) yield break;
            yield return WaitForGame();

            // ---- loot and plain
            var gun = SpawnLoaded("M1911A1", "M1911A1_7rd_Magazine", Front(0.8f, 0f));
            spawned.Add(gun.go);
            var plain = Spawn("M1911A1_7rd_Magazine", 0.4f);
            yield return Wait(0.5f);
            if (!Check("set-up: an M1911A1 with its magazine and a loose magazine", gun.fa != null && plain != null, gun.loadNote)) yield break;
            var root = gun.fa.transform.root.gameObject;
            int rounds = RoundsLoaded(gun);
            Items.SetScoreableLoot(root);
            foreach (var s in root.GetComponentsInChildren<SerializableObjectRoot>(true)) s.ScoreableLoot = true;
            CompoundObjectState st = null, stPlain = null;
            string json = null, file = null;
            const string name = "porttest_saveformat_loot";
            try
            {
                st = ObjectSerialization.SaveObjectState(root);
                stPlain = ObjectSerialization.SaveObjectState(plain);
                VaultSystem.SaveObject(st, name); vaultFiles.Add(name);
                file = FileOf(name);
                json = file != null ? (file.EndsWith(".gz") ? ReadGz(file) : File.ReadAllText(file)) : null;
            }
            catch (Exception e) { Check("loot: saving", false, "threw " + Ex(e)); yield break; }
            bool inState = st.Objects.Count > 0 && st.Objects.All(o => o.ScoreableLoot);
            bool inJson = json != null && Regex.IsMatch(json, "\"ScoreableLoot\"\\s*:\\s*true");
            CompoundObjectState back = null; string backErr = null;
            try { back = VaultSystem.GetSavedObject(name); } catch (Exception e) { backErr = Ex(e); }
            bool inBack = back != null && back.Objects.Count == st.Objects.Count && back.Objects.All(o => o.ScoreableLoot);
            GameObject[] r1 = null;
            try { r1 = Restore(back ?? st, 0f); } catch (Exception e) { backErr = (backErr != null ? backErr + "; " : "") + "restore threw " + Ex(e); }
            yield return Wait(0.5f);
            bool inCopy = r1 != null && r1.Length > 0 && r1.Where(o => o != null).All(o => Sor(o) == null || Sor(o).ScoreableLoot);
            Check("loot: ScoreableLoot true in the saved state, in the JSON on disk, read back by the game's loader, and on the restored copy",
                  inState && inJson && inBack && inCopy, $"{st.Objects.Count} object(s); state {inState}, JSON {inJson} ({(file != null ? Path.GetFileName(file) : "no file")}), read back {inBack}, copy {inCopy}{(backErr != null ? "; " + backErr : "")}");
            bool plainOk = stPlain.Objects.Count > 0 && stPlain.Objects.All(o => !o.ScoreableLoot);
            GameObject[] rp = null;
            try { rp = Restore(stPlain, 0.5f); } catch (Exception e) { Log("INFO plain restore threw " + Ex(e)); }
            yield return Wait(0.3f);
            Check("plain: an unmarked item saves ScoreableLoot false and restores unmarked", plainOk && rp != null && rp.Where(o => o != null).All(o => Sor(o) == null || !Sor(o).ScoreableLoot), $"state {plainOk}, copy {(rp != null ? rp.Length : 0)}");

            // ---- the old shape
            const string oldName = "porttest_saveformat_old";
            string oldErr = null; CompoundObjectState oldSt = null; GameObject[] r2 = null;
            try
            {
                string stripped = Regex.Replace(json ?? "", "\"ScoreableLoot\"\\s*:\\s*(true|false)\\s*,?", "");
                stripped = Regex.Replace(stripped, ",\\s*}", "}");
                bool noKey = !stripped.Contains("ScoreableLoot");
                string dir = Path.GetDirectoryName(file);
                WriteGz(Path.Combine(dir, oldName + ".json.gz"), stripped); vaultFiles.Add(oldName);
                oldSt = VaultSystem.GetSavedObject(oldName);
                if (!noKey) oldErr = "the key was not removed";
                r2 = Restore(oldSt, 1.0f);
            }
            catch (Exception e) { oldErr = Ex(e); }
            yield return Wait(0.5f);
            var r2Fa = r2?.Where(o => o != null).Select(o => o.GetComponentInChildren<FirearmBase>()).FirstOrDefault(f => f != null);
            int r2Rounds = r2Fa != null ? RoundsInMagazines(r2Fa.transform.root.gameObject) : -1;
            Check("old shape: a save without ScoreableLoot loads with it false and restores the whole M1911A1 with its magazine and rounds",
                  oldErr == null && oldSt != null && oldSt.Objects.All(o => !o.ScoreableLoot) && r2Fa != null && r2Rounds == rounds,
                  $"{(oldErr ?? "read")}; objects {(oldSt != null ? oldSt.Objects.Count : 0)}, all false {(oldSt != null && oldSt.Objects.All(o => !o.ScoreableLoot))}; restored firearm {r2Fa != null}, rounds in magazines {r2Rounds} (saved {rounds})");

            // ---- the new savable parts through a file
            yield return NewParts();

            // ---- the scene
            // SaveSceneState serializes each scene compound with no root object; v200609's own code (confirmed in the
            // machine code) reads that null root (TryGetComponent<VirtualRigidbody>) before its fallback, so with any
            // saveable object in the scene it throws NullReferenceException, as on Quest. Its only callers are the
            // VendO vault's scene panel (VaultSceneSavePanel: the scan that shows the object count and the Save
            // button, and VaultListItemSpawnerPage.SaveScene): saving a scene to the vault fails in v200609. The check
            // states that behavior; a build that throws something else, or returns, fails it and must be looked at.
            int sceneObjects = FindObjectsByType<SerializableObjectRoot>(FindObjectsSortMode.None).Count(x => x.enabled && x.gameObject.activeInHierarchy);
            Exception sceneEx = null; SavedSceneState scene = null;
            try { scene = ObjectSerialization.SaveSceneState(); } catch (Exception e) { sceneEx = e; }
            Check("scene: SaveSceneState with objects in the scene throws NullReferenceException, the game's own v200609 behavior (the vault's scene save fails on Quest too)",
                  sceneObjects > 0 && sceneEx is NullReferenceException && scene == null,
                  $"{sceneObjects} saveable object(s) in the scene; {(sceneEx != null ? "threw " + Ex(sceneEx) : scene != null ? $"returned {scene.ObjectsInScene.Count} compound(s)" : "returned null")}");

            // the scene file itself, through the paths the game uses that work: a scene state of the scene's loose
            // compounds serialized each with its root (ObjectSerialization.SaveObjectStates, the path the Hub's loose
            // items take, AutoStoreLooseItems), written and read by VaultSystem.SaveScene / GetSavedScene, and one
            // compound restored as the vault's scene load does (RestoreObjects)
            SavedSceneState made = null, sceneBack = null; string sceneErr = null; GameObject[] fromScene = null;
            try
            {
                var roots = FindObjectsByType<SerializableObjectRoot>(FindObjectsSortMode.None)
                    .Where(x => x.enabled && x.gameObject.activeInHierarchy && !(x.TryGetComponent<Storable>(out var st2) && st2.IsInStorage))
                    .Select(x => x.transform.root.gameObject).Distinct().Where(r => r.GetComponentInChildren<Player>() == null).ToList();
                made = new SavedSceneState { SceneRef = SceneSettings.Current != null ? SceneSettings.Current.SceneDef.RefId : default };
                made.ObjectsInScene.AddRange(ObjectSerialization.SaveObjectStates(roots).Where(c => c != null));
                const string sceneName = "porttest_saveformat_scene";
                VaultSystem.SaveScene(made, sceneName);
                sceneBack = VaultSystem.GetSavedScene(sceneName);
                var one = sceneBack?.ObjectsInScene.FirstOrDefault(c => c != null && c.Objects.Count > 0);
                if (one != null) fromScene = Restore(one, -0.5f);
            }
            catch (Exception e) { sceneErr = "threw " + Ex(e); }
            yield return Wait(0.3f);
            Check("scene: a scene state of the scene's compounds round trips through the vault's scene file, and a compound from it restores",
                  sceneErr == null && made != null && made.ObjectsInScene.Count > 0 && sceneBack != null && sceneBack.ObjectsInScene.Count == made.ObjectsInScene.Count && fromScene != null && fromScene.Length > 0,
                  $"{(sceneErr ?? "no exception")}; saved {(made != null ? made.ObjectsInScene.Count : 0)} compound(s), read back {(sceneBack != null ? sceneBack.ObjectsInScene.Count : 0)}, restored {(fromScene != null ? fromScene.Length : 0)} object(s)");
        }

        IEnumerator NewParts()
        {
            var spas = Spawn("SPAS12", -0.5f);
            var ar = Spawn("CivFlattopAR15", -0.9f);
            var box = Spawn("MeatmasBox", 0.9f);
            yield return Wait(0.5f);
            var pump = spas != null ? spas.GetComponentInChildren<SPASPumpHandle>(true) : null;
            var fl = ar != null ? ar.GetComponentInChildren<ARStockFrictionLock>(true) : null;
            var mr = box != null ? box.GetComponentInChildren<MaterialRandomizer>(true) : null;
            Log($"INFO new parts found: SPASPumpHandle {pump != null}, ARStockFrictionLock {fl != null}, MaterialRandomizer on the MeatmasBox {mr != null}");
            foreach (var (label, go, comp, setTo, field) in new (string, GameObject, Component, float, string)[]
            {
                ("SPAS12 pump in pump mode", spas, pump, 1f, "_posNrm"),
                ("CivFlattopAR15 friction lock closed", ar, fl, 0f, "_posNrm"),
                ("MeatmasBox material pick", box, mr, 1f, "randomMatIndex"),
            })
            {
                if (comp == null && label.StartsWith("MeatmasBox") && go != null) { Log("INFO the MeatmasBox has no MaterialRandomizer: its save is not checked here"); continue; }
                if (comp == null) { Check($"new parts: {label}", false, go == null ? "item not in the content" : "the component is not on the item"); continue; }
                string err = null; object want = null, got = null;
                try
                {
                    if (comp is MaterialRandomizer m)
                    {
                        m.SetSeed(777);
                        want = Get(m, "randomMatIndex");
                    }
                    else
                    {
                        var stt = comp.GetType().GetNestedType("SavedState", Any);
                        var s = (SavedStateBase)Activator.CreateInstance(stt, true);
                        stt.GetField("PosNrm", Any).SetValue(s, setTo);
                        ((ISavableState)comp).RestoreState(null, s);
                        want = setTo;
                    }
                    var rootGo = comp.transform.root.gameObject;
                    string fname = "porttest_saveformat_" + label.Split(' ')[0].ToLowerInvariant();
                    VaultSystem.SaveObject(ObjectSerialization.SaveObjectState(rootGo), fname); vaultFiles.Add(fname);
                    var back = VaultSystem.GetSavedObject(fname);
                    var copy = Restore(back, -1.4f);
                    var c = copy?.Where(o => o != null).Select(o => o.GetComponentInChildren(comp.GetType(), true)).FirstOrDefault(x => x != null);
                    got = c != null ? Get(c, field) : null;
                }
                catch (Exception e) { err = Ex(e); }
                yield return Wait(0.3f);
                Check($"new parts: {label} survives a save file", err == null && got != null && Equals(Convert.ToSingle(got), Convert.ToSingle(want)), $"{(err ?? "saved and read back")}; set {want}, restored {got ?? "nothing"}");
            }
        }
    }
}
