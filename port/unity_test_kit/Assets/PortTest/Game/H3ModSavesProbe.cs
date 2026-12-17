using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Text;
using Footlong;
using Footlong.Content;
using Footlong.FirearmModules;
using Footlong.Serialization;
using UnityEngine;
using UnityEngine.UI;
using SpawnerApp = Footlong.VendOS.ItemSpawner.ItemSpawner;
using VaultPage = Footlong.VendOS.ItemSpawner.VaultListItemSpawnerPage;

namespace PortTest
{
    // A save that names an item of a Quest content mod that was removed afterwards. Two runs that share the report
    // folder (selftest.py --only h3modsave, then --only h3modload, test code only, nothing changes for a normal start):
    //
    // -porttest-h3modsave (in the Hub, with Quest mods compiled into the test copy's content: h3mod.py stage). It reads
    //   the mods' items from the content folder's h3mods.json and makes, with the game's own serializer:
    //     vault entries (VaultSystem.SaveObject, as the VendO's vault does)
    //       mod_alone            a mod item alone (Mod_GravityGun, else the first spawnable mod item)
    //       game_gun_mod_mag     an M1911A1 with the mod's Mod_M1911A1_150rd_Magazine in its well
    //       game_gun_mod_rounds  an M1911A1 whose 7-round magazine holds the mod's .45 round, one more chambered
    //       missing_mag          game_gun_mod_mag's entry with the magazine's content ID changed to one no content has
    //                            (made by the probe: a mod magazine whose prefab names its own content ID)
    //       missing_attachment   a game gun with a laser on its rail, the laser's content ID changed the same way
    //     the Hub's saved player state (HubPlayerStateSaver's file, written as the game writes it)
    //       left hand  the mod item of mod_alone      right hand  the M1911A1 with the mod magazine
    //       a pocket   the mod's .45 round            a pocket    a 7-round magazine of the mod's .45 rounds
    //   It logs which content ID each part was saved under (a mod item whose prefab keeps its donor's ID saves as the
    //   game item), copies the save folder as it is then to <report>/h3modsaves/userdata (the second run starts from a
    //   copy of it), writes <report>/h3modsaves/manifest.txt, and puts its own save folder back (vault files deleted,
    //   the Hub state as it was).
    //
    // -porttest-h3modload (in the Hub, the same game without the mods, selftest.py seeds its save folder with a copy of
    //   <report>/h3modsaves/userdata). It records:
    //     start      what Player.Start's restore of the saved Hub state threw (every exception from the start, with
    //                its top frames), whether Player.Start ran to its end, and what the hands and pockets hold
    //     next save  the game's own SaveHubPlayerState: does the file still name the mod items
    //     parts      each part of the saved state restored alone through the game's own entry points
    //                (Player.RestoreHolding, Player.RestorePockets, Player.RestoreState), and the two synthetic vault
    //                states in a hand and a pocket: the exception, the errors logged, what spawned
    //     vault      each vault entry restored with ObjectSerialization.RestoreObjects, then in the Indoor Range the
    //                VendO's vault list and each entry's page (the text it ends on, the Load button) and a Load press
    //   Results: log lines "[PortTest] h3modload: ..." and <report>/h3modsaves/load_findings.txt with every logged
    //   error and exception by step. Its PASS / FAIL checks only say whether a step could run, the findings are the
    //   lines. It writes only into the copy selftest.py made for it.
    // Both log "[PortTest] <name>: N passed, M failed".
    public sealed class H3ModSavesProbe : MonoBehaviour
    {
        const BindingFlags Any = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static;
        const string Folder = "h3modsaves";
        const string Ns = "footlong.base";
        const string MissingMag = "extref://footlong.base/PortTestRemovedMod_Magazine";
        const string MissingLaser = "extref://footlong.base/PortTestRemovedMod_Laser";
        static readonly string[] RangeRefs = { "extref://footlong.base/SceneDef_Sandbox_IndoorRange", "extref://footlong.base/Scene/Sandbox_IndoorRange" };

        static bool saveMode, loadMode;
        static string step = "start";

        sealed class Ev { public string step; public LogType type; public string text; public string stack; public float t; }
        static readonly List<Ev> events = new List<Ev>();

        static void Modes()
        {
            var a = Environment.GetCommandLineArgs();
            saveMode = Array.IndexOf(a, "-porttest-h3modsave") >= 0;
            loadMode = Array.IndexOf(a, "-porttest-h3modload") >= 0;
        }

        // from the first scene on: Player.Start's restore runs before the probe object exists
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void Hook()
        {
            Modes();
            if (!saveMode && !loadMode) return;
            Application.logMessageReceived += OnLog;
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            Modes();
            if (!saveMode && !loadMode) return;
            var go = new GameObject("PortTest.H3ModSavesProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<H3ModSavesProbe>();
        }

        static void OnLog(string text, string stack, LogType type)
        {
            if (type == LogType.Log || text == null || text.StartsWith("[PortTest]", StringComparison.Ordinal)) return;
            if (events.Count >= 4000) return;
            events.Add(new Ev { step = step, type = type, text = text, stack = stack ?? "", t = Time.realtimeSinceStartup });
        }

        string Name => saveMode ? "h3modsave" : "h3modload";
        int passed, failed;
        readonly List<string> findings = new List<string>();

        void Log(string s) => Debug.Log($"[PortTest] {Name}: {s}");

        void Find(string s)
        {
            findings.Add(s);
            Log(s);
        }

        void Check(string what, bool ok, string detail = "")
        {
            if (ok) passed++; else failed++;
            Log($"{(ok ? "PASS" : "FAIL")} {what}" + (detail.Length > 0 ? " | " + detail : ""));
        }

        void Summary() => Log($"{passed} passed, {failed} failed");

        static string Arg(string name)
        {
            var a = Environment.GetCommandLineArgs();
            int i = Array.IndexOf(a, name);
            return i >= 0 && i + 1 < a.Length ? a[i + 1] : null;
        }

        static IEnumerator Frames(int n) { for (int i = 0; i < n; i++) yield return null; }

        static IEnumerator Seconds(float s) { float end = Time.realtimeSinceStartup + s; while (Time.realtimeSinceStartup < end) yield return null; }

        static string Top(string stack, int n = 4)
        {
            var lines = (stack ?? "").Split('\n').Select(l => l.Trim()).Where(l => l.Length > 0).Take(n);
            return string.Join(" < ", lines);
        }

        static string Ex(Exception e)
        {
            var x = e is TargetInvocationException t && t.InnerException != null ? t.InnerException : e;
            return $"{x.GetType().Name}: {x.Message} at {Top(x.StackTrace)}";
        }

        // what was logged since a mark: errors and exceptions with their top frames (warnings counted)
        static string Heard(int mark, int max = 8)
        {
            var got = events.Skip(mark).ToList();
            int warnings = got.Count(e => e.type == LogType.Warning);
            var bad = got.Where(e => e.type != LogType.Warning).ToList();
            if (bad.Count == 0) return $"no error logged ({warnings} warning(s))";
            var shown = bad.Take(max).Select(e => $"{e.type}: {Short(e.text)}" + (e.type == LogType.Exception ? " at " + Top(e.stack) : ""));
            return $"{bad.Count} error(s) or exception(s), {warnings} warning(s): " + string.Join(" || ", shown) + (bad.Count > max ? " || ..." : "");
        }

        static string Short(string s) { s = (s ?? "").Replace('\n', ' ').Replace('\r', ' '); return s.Length > 240 ? s.Substring(0, 240) + "..." : s; }

        // ------------------------------------------------------------------------------------------------ common
        Player player;
        object profile;
        IDictionary refs;

        static Type HubStateType => typeof(HubPlayerStateSaver).GetNestedType("SavedPlayerHubState", Any);

        static object GetOrCreate(object scope, Type component, string name)
        {
            var m = scope.GetType().GetMethods(BindingFlags.Public | BindingFlags.Instance).First(x => x.Name == "GetOrCreateComponent"
                && x.GetParameters().Length == 2 && x.GetParameters()[0].ParameterType == typeof(string));
            return m.MakeGenericMethod(component).Invoke(scope, new object[] { Ns, name });
        }

        string HubFile() =>
            (string)profile.GetType().GetMethod("GetFilePath", new[] { typeof(string), typeof(string) }).Invoke(profile, new object[] { Ns, "PlayerHubState" }) + ".json.gz";

        void WriteNow() => profile.GetType().GetMethod("Save", Any).Invoke(profile, new object[] { true });

        static void SetDirtyAndSave(object component)
        {
            for (var t = component.GetType(); t != null; t = t.BaseType)
            {
                var m = t.GetMethod("SetDirtyAndSave", Any | BindingFlags.DeclaredOnly, null, Type.EmptyTypes, null);
                if (m != null) { m.Invoke(component, null); return; }
            }
            throw new MissingMethodException("SetDirtyAndSave");
        }

        static string ReadGz(string path)
        {
            using (var fs = File.OpenRead(path))
            using (var gz = new GZipStream(fs, CompressionMode.Decompress))
            using (var r = new StreamReader(gz))
                return r.ReadToEnd();
        }

        // as CompressionUtils.WriteCompressedFile writes it: gzip of the text through a StreamWriter
        static void WriteGz(string path, string text)
        {
            using (var fs = File.Open(path, FileMode.Create))
            using (var gz = new GZipStream(fs, CompressionMode.Compress))
            using (var w = new StreamWriter(gz, new UTF8Encoding(false)))
                w.Write(text);
        }

        static string Userdata()
        {
            string u = Arg("-recomp-userdata");
            if (!string.IsNullOrEmpty(u)) return u;
            foreach (var asm in AppDomain.CurrentDomain.GetAssemblies())
            {
                var t = asm.GetType("Footlong.PortCompat.RecompPaths");
                var p = t?.GetProperty("PersistentDataPath", Any);
                if (p != null) return p.GetValue(null) as string;
            }
            return Application.persistentDataPath;
        }

        static void CopyTree(string src, string dst)
        {
            Directory.CreateDirectory(dst);
            foreach (var f in Directory.GetFiles(src)) File.Copy(f, Path.Combine(dst, Path.GetFileName(f)), true);
            foreach (var d in Directory.GetDirectories(src)) CopyTree(d, Path.Combine(dst, Path.GetFileName(d)));
        }

        IEnumerator WaitHub()
        {
            float t0 = Time.realtimeSinceStartup;
            while ((player = Singleton<Player>.I) == null || Singleton<HubPlayerStateSaver>.I == null || !ContentLoadManager.IsInitialized)
            {
                if (Time.realtimeSinceStartup - t0 > 300f) yield break;
                yield return null;
            }
            yield return Frames(300);     // Player.Start's restore, the inventory dump queue
            profile = typeof(SaveManager).GetProperty("CurrentProfile", Any).GetValue(null);
            refs = typeof(ContentLoadManager).GetField("ReferencableAssetsByExtRef", Any)?.GetValue(null) as IDictionary;
        }

        static ItemDef FindItem(string name)
        {
            foreach (var d in ContentLoadManager.GetAssetsOfType<ItemDef>())
                if (d != null && d.name == name) return d;
            return null;
        }

        bool Known(string id) => refs != null && id != null && refs.Contains(id);

        Vector3 Spot(float right, float up = 1.2f, float ahead = 1.4f)
        {
            var head = player != null ? (player.Head != null ? player.Head : player.transform) : null;
            if (head == null) return new Vector3(right, up, ahead);
            var fwd = Vector3.ProjectOnPlane(head.forward, Vector3.up);
            if (fwd.sqrMagnitude < 1e-4f) fwd = Vector3.forward;
            fwd.Normalize();
            return player.transform.position + fwd * ahead + Vector3.Cross(Vector3.up, fwd) * right + Vector3.up * up;
        }

        readonly List<GameObject> made = new List<GameObject>();

        GameObject Spawn(ItemDef def, Vector3 pos)
        {
            if (def == null) return null;
            GameObject go = null;
            try { go = Items.SpawnItem(def, pos, Quaternion.identity); }
            catch (Exception e) { Log($"spawning {def.name} threw {Ex(e)}"); }
            if (go == null) return null;
            made.Add(go);
            foreach (var rb in go.GetComponentsInChildren<Rigidbody>(true)) rb.isKinematic = true;
            return go;
        }

        static string SavedAs(GameObject go)
        {
            var sor = go != null ? (go.GetComponent<SerializableObjectRoot>() ?? go.GetComponentInChildren<SerializableObjectRoot>(true)) : null;
            return sor != null ? sor.ItemDef.RefId : "(no SerializableObjectRoot)";
        }

        static void DestroyWithCompound(GameObject go)
        {
            if (go == null) return;
            var vr = go.GetComponent<VirtualRigidbody>();
            var compound = vr != null ? vr.parent : null;
            Destroy(go);
            if (compound != null) Destroy(compound.gameObject);
        }

        void ClearMade()
        {
            foreach (var go in made) DestroyWithCompound(go);
            made.Clear();
        }

        static Magazine MagOf(GameObject go) => go != null ? go.GetComponentInChildren<Magazine>(true) : null;
        static FirearmBase GunOf(GameObject go) => go != null ? go.GetComponentInChildren<FirearmBase>(true) : null;

        static int Fill(Magazine mag, ItemDef round, int max)
        {
            var holder = mag.RoundHolder;
            holder.SetRounds(new RoundData[0]);
            int n = 0;
            while (n < max && holder.TryLoadRound(new RoundData(round))) n++;
            return n;
        }

        // ------------------------------------------------------------------------------------------------ restored objects
        static HashSet<int> Roots() =>
            new HashSet<int>(FindObjectsByType<SerializableObjectRoot>(FindObjectsInactive.Include, FindObjectsSortMode.None).Select(s => s.gameObject.GetInstanceID()));

        static List<GameObject> NewRoots(HashSet<int> before) =>
            FindObjectsByType<SerializableObjectRoot>(FindObjectsInactive.Include, FindObjectsSortMode.None)
                .Where(s => s != null && !before.Contains(s.gameObject.GetInstanceID())).Select(s => s.gameObject).ToList();

        static string Describe(GameObject g)
        {
            if (g == null) return "[null]";
            var sb = new StringBuilder("[" + SavedAs(g));
            var vr = g.GetComponent<VirtualRigidbody>();
            if (vr != null && vr.parent != null) sb.Append(", in a compound");
            foreach (var well in g.GetComponentsInChildren<MagazineWell>(true))
                sb.Append($", well holds {(well.CurrentMagazine != null ? SavedAs(well.CurrentMagazine.gameObject) : "nothing")}");
            var mag = g.GetComponent<Magazine>();
            if (mag != null) sb.Append(", " + Rounds(mag));
            var gun = g.GetComponent<FirearmBase>();
            if (gun != null)
            {
                try
                {
                    foreach (var b in gun.GetBarrels())
                    {
                        RoundData r = b != null && b.chamber != null ? b.chamber.LoadedRound() : null;
                        sb.Append($", chamber {(r == null ? "empty" : r.def != null ? r.def.RefId.RefId : "a round without a definition")}");
                    }
                }
                catch (Exception e) { sb.Append(", chamber read threw " + e.GetType().Name); }
            }
            return sb.Append("]").ToString();
        }

        static string Rounds(Magazine mag)
        {
            var list = typeof(RoundHolder).GetField("_rounds", Any)?.GetValue(mag.RoundHolder) as IList;
            if (list == null) return "rounds unreadable";
            int nulls = 0;
            var ids = new SortedDictionary<string, int>();
            foreach (RoundData r in list)
            {
                if (r == null) { nulls++; continue; }
                string k = r.def != null ? r.def.RefId.RefId : "no definition";
                ids[k] = ids.TryGetValue(k, out int c) ? c + 1 : 1;
            }
            string length;
            try { length = mag.RoundHolder.LoadedLength().ToString("F3"); }
            catch (Exception e) { length = "threw " + e.GetType().Name; }
            return $"{list.Count} round slot(s), {nulls} null ({string.Join(", ", ids.Select(kv => kv.Value + " x " + kv.Key))}) | RoundHolder.LoadedLength {length}";
        }

        // ================================================================================================ the run
        IEnumerator Start()
        {
            step = "waiting for the Hub";
            yield return WaitHub();
            if (player == null || profile == null)
            {
                Check("setup: the Hub (Player, HubPlayerStateSaver, content, save profile) within 300 s", false);
                Summary();
                yield break;
            }
            string report = Arg("-porttest-content");
            if (string.IsNullOrEmpty(report))
            {
                Check("setup: the report folder (-porttest-content)", false);
                Summary();
                yield break;
            }
            if (saveMode) yield return SaveHalf(Path.Combine(report, Folder));
            else yield return LoadHalf(Path.Combine(report, Folder));
            Summary();
        }

        // ================================================================================================ first run: save
        [Serializable] class Record { public Expect expect; }
        [Serializable] class Expect { public ModE[] mods; }
        [Serializable] class ModE { public string id; public string name; public ItemE[] items; }
        [Serializable] class ItemE { public string key; public string @ref; public bool spawn; }

        readonly Dictionary<string, string> modRefByKey = new Dictionary<string, string>();
        readonly List<string> manifest = new List<string>();

        ItemDef Mod(string key) => modRefByKey.TryGetValue(key, out var r) && refs.Contains(r) ? refs[r] as ItemDef : null;

        IEnumerator SaveHalf(string outDir)
        {
            step = "save: setup";
            string file = Arg("-porttest-h3mods-file") ?? Path.Combine(Arg("-footlong-content") ?? ".", "h3mods.json");
            Record rec = null;
            try { rec = JsonUtility.FromJson<Record>(File.ReadAllText(file, Encoding.UTF8)); }
            catch (Exception e) { Log($"{file}: {e.GetType().Name}: {e.Message}"); }
            var spawnable = new List<ItemE>();
            foreach (var m in rec?.expect?.mods ?? new ModE[0])
                foreach (var it in m.items ?? new ItemE[0])
                {
                    if (string.IsNullOrEmpty(it.key) || string.IsNullOrEmpty(it.@ref)) continue;
                    modRefByKey[it.key] = it.@ref;
                    if (it.spawn) spawnable.Add(it);
                }
            Check("setup: h3mods.json names compiled mod items", modRefByKey.Count > 0, $"{file}: {modRefByKey.Count} item(s), {spawnable.Count} spawnable");
            if (modRefByKey.Count == 0 || refs == null) yield break;
            int loaded = modRefByKey.Values.Count(Known);
            Check("setup: the mods are installed (their items are known to the game)", loaded == modRefByKey.Count, $"{loaded} of {modRefByKey.Count}");

            ItemDef modGun = Mod("Mod_GravityGun");
            if (modGun == null)
                foreach (var it in spawnable)
                    if (!it.key.StartsWith("Round_", StringComparison.Ordinal) && !it.key.Contains("Magazine") && Mod(it.key) != null) { modGun = Mod(it.key); break; }
            ItemDef modMag = Mod("Mod_M1911A1_150rd_Magazine");
            ItemDef modRound = Mod("Round_45ACP_FMJ_M1911_Overkill");
            ItemDef gun = FindItem("M1911A1"), mag7 = FindItem("M1911A1_7rd_Magazine");
            Log($"items: mod item {modGun?.name ?? "none"}, mod magazine {modMag?.name ?? "none"}, mod round {modRound?.name ?? "none"}, game gun {gun?.name ?? "none"}, game magazine {mag7?.name ?? "none"}");
            if (modGun == null) Log("no stand-alone mod item: compile Mod_GravityGun.h3mod (or any mod with an item) for the mod_alone and left-hand cases");
            if (modMag == null) Log("no Mod_M1911A1_150rd_Magazine: compile M1911_150rdV6.h3mod for the game_gun_mod_mag and right-hand cases");
            if (modRound == null) Log("no Round_45ACP_FMJ_M1911_Overkill: compile Mexicattos_Special_Ammunition_Depot.h3mod for the round cases");
            foreach (var kv in modRefByKey) manifest.Add("modref=" + kv.Value);

            if (Directory.Exists(outDir)) Directory.Delete(outDir, true);
            Directory.CreateDirectory(outDir);
            string userdata = Userdata();
            string profileRoot = (string)profile.GetType().GetField("_rootFolder", Any).GetValue(profile);
            Log($"userdata {userdata} | profile {profileRoot}");
            string stamp = DateTime.Now.ToString("yyyyMMddHHmmss");
            var vaultFiles = new List<string>();

            // ---------------------------------------------------------------- vault entries
            step = "save: vault entries";
            void Vault(string key, GameObject root, string what, params string[] expectIds)
            {
                if (root == null) { Log($"vault {key}: not made ({what})"); return; }
                string name = "PortTestH3Mod_" + key + "_" + stamp;
                try
                {
                    var state = ObjectSerialization.SaveObjectState(root);
                    if (state == null) { Check($"vault {key}: the game's serializer saved it", false, "SaveObjectState gave null"); return; }
                    VaultSystem.SaveObject(state, name);
                    string json = ReadGz(Path.Combine(userdata, "Vault", "Objects", name + ".json.gz"));
                    vaultFiles.Add(name);
                    manifest.Add($"vault={key}|{name}|{what}");
                    var ids = state.Objects.Select(o => o.ItemDef.RefId).ToList();
                    Check($"vault {key}: written", true, $"{name}: objects [{string.Join(", ", ids)}] | {json.Length} characters");
                    foreach (var id in expectIds.Where(x => x != null))
                        Find($"vault {key}: the save {(json.Contains("\"" + id + "\"") ? "names" : "does NOT name")} {id}");
                }
                catch (Exception e) { Check($"vault {key}: written", false, Ex(e)); }
            }

            GameObject alone = Spawn(modGun, Spot(-0.8f));
            if (alone != null) Find($"mod_alone: {modGun.name} spawns with SerializableObjectRoot ID {SavedAs(alone)} (its content ID {modGun.RefId.RefId})");
            Vault("mod_alone", alone, $"{modGun?.name} alone", modGun?.RefId.RefId);

            GameObject gunA = null, magA = null;
            if (gun != null && modMag != null)
            {
                gunA = Spawn(gun, Spot(0f)); magA = Spawn(modMag, Spot(0f, 1.5f));
                bool inA = false;
                try { inA = GunOf(gunA).GetMagazineWell(0).TryInsertMagazine(MagOf(magA), 1f, skipAudio: true); } catch (Exception e) { Log("inserting the mod magazine threw " + Ex(e)); }
                yield return Frames(5);
                Find($"game_gun_mod_mag: the mod magazine {(inA ? "is in" : "did NOT go into")} the M1911A1's well | it saves as {SavedAs(magA)} (its content ID {modMag.RefId.RefId}) | {Describe(gunA)}");
            }
            Vault("game_gun_mod_mag", gunA, "M1911A1 with the mod's 150-round magazine", modMag?.RefId.RefId);

            GameObject gunB = null, magB = null;
            if (gun != null && mag7 != null && modRound != null)
            {
                gunB = Spawn(gun, Spot(0.8f)); magB = Spawn(mag7, Spot(0.8f, 1.5f));
                int n = 0;
                try { n = Fill(MagOf(magB), modRound, 64); } catch (Exception e) { Log("filling threw " + Ex(e)); }
                try { GunOf(gunB).GetMagazineWell(0).TryInsertMagazine(MagOf(magB), 1f, skipAudio: true); } catch (Exception e) { Log("inserting threw " + Ex(e)); }
                try { GunOf(gunB).LoadAllChambers(new RoundData(modRound)); } catch (Exception e) { Log("chambering threw " + Ex(e)); }
                yield return Frames(5);
                Find($"game_gun_mod_rounds: {n} mod round(s) loaded, one chambered | {Describe(gunB)}");
            }
            Vault("game_gun_mod_rounds", gunB, "M1911A1, 7-round magazine of the mod's .45 rounds, one chambered", modRound?.RefId.RefId);

            // synthetic: the same gun and magazine with the magazine's ID changed to one no content has
            if (gunA == null && gun != null && mag7 != null)
            {
                gunA = Spawn(gun, Spot(0f)); magA = Spawn(mag7, Spot(0f, 1.5f));
                try { GunOf(gunA).GetMagazineWell(0).TryInsertMagazine(MagOf(magA), 1f, skipAudio: true); } catch (Exception e) { Log("inserting threw " + Ex(e)); }
                yield return Frames(5);
            }
            if (gunA != null && magA != null) Synthetic("missing_mag", gunA, SavedAs(magA), MissingMag, "a game gun whose magazine names a content ID no content has", userdata, stamp, vaultFiles);

            GameObject gunD = null, laser = null;
            bool attached = false;
            foreach (var candidate in new[] { "G17Gen3", "M4A1" })
            {
                var gd = FindItem(candidate); var ld = FindItem("Laser_Nstar");
                if (gd == null || ld == null) continue;
                gunD = Spawn(gd, Spot(1.6f)); laser = Spawn(ld, Spot(1.6f, 1.5f));
                yield return Frames(5);
                var att = laser != null ? laser.GetComponent<Attachment>() : null;
                foreach (var mount in gunD != null ? gunD.GetComponentsInChildren<AttachmentMount>(true) : new AttachmentMount[0])
                {
                    foreach (float pos in new[] { 0.5f, 0.25f, 0.75f, 0f, 1f })
                    {
                        try { attached = att != null && att.DirectAttach(mount, 0, 0, pos, false, 0f); } catch (Exception e) { Log("DirectAttach threw " + Ex(e)); }
                        if (attached) break;
                    }
                    if (attached) break;
                }
                if (attached) { Log($"missing_attachment: Laser_Nstar on {candidate}"); break; }
                DestroyWithCompound(laser); DestroyWithCompound(gunD); gunD = laser = null;
            }
            yield return Frames(5);
            if (attached) Synthetic("missing_attachment", gunD, SavedAs(laser), MissingLaser, "a game gun whose rail laser names a content ID no content has", userdata, stamp, vaultFiles);
            else Log("missing_attachment: no game gun took the laser (skipped)");

            // ---------------------------------------------------------------- the Hub's saved player state
            step = "save: Hub state";
            var component = GetOrCreate(profile, HubStateType, "PlayerHubState");
            var stateProp = HubStateType.GetProperty("PlayerState");
            var before = stateProp.GetValue(component);
            GameObject left = Spawn(modGun, player.LeftInteractionHand != null ? player.LeftInteractionHand.transform.position : Spot(-0.3f));
            GameObject right = null, rightMag = null;
            if (gun != null && modMag != null)
            {
                right = Spawn(gun, player.RightInteractionHand != null ? player.RightInteractionHand.transform.position : Spot(0.3f));
                rightMag = Spawn(modMag, Spot(0.3f, 1.5f));
                try { GunOf(right).GetMagazineWell(0).TryInsertMagazine(MagOf(rightMag), 1f, skipAudio: true); } catch (Exception e) { Log("inserting threw " + Ex(e)); }
            }
            GameObject loose = Spawn(modRound, Spot(-0.4f, 1.0f));
            GameObject pmag = Spawn(mag7, Spot(0.4f, 1.0f));
            if (pmag != null && modRound != null) { try { Fill(MagOf(pmag), modRound, 64); } catch (Exception e) { Log("filling threw " + Ex(e)); } }
            yield return Frames(5);
            var usedPockets = new List<Pocket>();
            string Pocketed(GameObject go)
            {
                var st = go != null ? (go.GetComponent<Storable>() ?? go.GetComponentInChildren<Storable>()) : null;
                if (st == null) return null;
                foreach (var p in player.pockets.AllPockets())
                {
                    if (p.Occupied || p.virtualPocket || !p.CanStore(st)) continue;
                    try { p.Store(st, easeIn: false); } catch (Exception e) { Log("storing threw " + Ex(e)); continue; }
                    if (p.Occupied && p.GetMainStored() == st) { usedPockets.Add(p); return p.tag; }
                }
                return null;
            }
            string tagLoose = Pocketed(loose), tagMag = Pocketed(pmag);
            string Grab(InteractionHand hand, GameObject go)
            {
                if (hand == null || go == null) return "nothing to grab";
                var it = go.GetComponentInChildren<Interactable>(true);
                if (it == null) return "no Interactable";
                try { hand.ForceGrab(it.Root != null ? it.Root : it); } catch (Exception e) { return "ForceGrab threw " + Ex(e); }
                return hand.IsHoldingSomething ? null : "not held after ForceGrab";
            }
            string whyL = Grab(player.LeftInteractionHand, left), whyR = Grab(player.RightInteractionHand, right);
            // in the same frame: the hand of a run without a headset may let go on the next one
            SavedPlayerState saved = null;
            try { saved = player.SaveState(false); } catch (Exception e) { Check("Hub state: Player.SaveState", false, Ex(e)); }
            if (saved != null)
            {
                string how = "";
                if (left != null && saved.HoldingInHandLeft == null)
                {
                    saved.HoldingInHandLeft = new SavedPlayerState.SavedHoldingInHand { State = ObjectSerialization.SaveObjectState(left), grabPointIndex = 0 };
                    how += $" | left hand made by the probe ({whyL ?? "the hand did not keep it"})";
                }
                if (right != null && saved.HoldingInHandRight == null)
                {
                    saved.HoldingInHandRight = new SavedPlayerState.SavedHoldingInHand { State = ObjectSerialization.SaveObjectState(right), grabPointIndex = 0 };
                    how += $" | right hand made by the probe ({whyR ?? "the hand did not keep it"})";
                }
                how += ManualPocket(saved, loose, tagLoose, "the mod round");
                how += ManualPocket(saved, pmag, tagMag, "the magazine of mod rounds");
                try
                {
                    stateProp.SetValue(component, saved);
                    SetDirtyAndSave(component);
                    WriteNow();
                    string json = ReadGz(HubFile());
                    Check("Hub state: written by the game's save", true, $"{HubFile()} ({json.Length} characters){(how.Length > 0 ? how : " | hands and pockets as the game saved them")}");
                    foreach (var def in new[] { modGun, modMag, modRound })
                        if (def != null) Find($"Hub state: the save {(json.Contains("\"" + def.RefId.RefId + "\"") ? "names" : "does NOT name")} {def.RefId.RefId}");
                    manifest.Add("hub=left hand " + (modGun?.name ?? "none") + " | right hand M1911A1 with " + (modMag?.name ?? "none") +
                                 $" | pocket {tagLoose ?? "(by the probe)"} {modRound?.name ?? "none"} | pocket {tagMag ?? "(by the probe)"} 7-round magazine of {modRound?.name ?? "none"}");
                }
                catch (Exception e) { Check("Hub state: written by the game's save", false, Ex(e)); }
            }

            // ---------------------------------------------------------------- the copy for the second run
            step = "save: snapshot";
            try
            {
                string snap = Path.Combine(outDir, "userdata");
                foreach (var sub in new[] { "SaveData", "Vault" })
                    if (Directory.Exists(Path.Combine(userdata, sub))) CopyTree(Path.Combine(userdata, sub), Path.Combine(snap, sub));
                string rel = profileRoot.StartsWith(userdata, StringComparison.OrdinalIgnoreCase) ? profileRoot.Substring(userdata.Length).TrimStart('\\', '/') : null;
                manifest.Insert(0, "profile=" + (rel ?? ""));
                File.WriteAllLines(Path.Combine(outDir, "manifest.txt"), manifest, new UTF8Encoding(false));
                Check("the saves copied for the second run", rel != null, $"{snap} | profile {rel ?? "outside the userdata folder: " + profileRoot}");
            }
            catch (Exception e) { Check("the saves copied for the second run", false, Ex(e)); }

            // ---------------------------------------------------------------- its own save folder put back
            step = "save: cleanup";
            try { player.LeftInteractionHand?.ForceDrop(); } catch (Exception) { }
            try { player.RightInteractionHand?.ForceDrop(); } catch (Exception) { }
            foreach (var p in usedPockets) { try { if (p.Occupied) { var s = p.GetMainStored(); p.Remove(s); } } catch (Exception) { } }
            ClearMade();
            try
            {
                stateProp.SetValue(component, before);
                SetDirtyAndSave(component);
                WriteNow();
                foreach (var f in vaultFiles) VaultSystem.DeleteSavedObject(f);
                Check("its own save folder put back (vault entries deleted, the Hub state as it was)", true, $"{vaultFiles.Count} vault file(s)");
            }
            catch (Exception e) { Check("its own save folder put back", false, Ex(e)); }
            File.WriteAllLines(Path.Combine(outDir, "save_findings.txt"), findings, new UTF8Encoding(false));
        }

        void Synthetic(string key, GameObject root, string partId, string missingId, string what, string userdata, string stamp, List<string> vaultFiles)
        {
            string name = "PortTestH3Mod_" + key + "_" + stamp;
            try
            {
                var state = ObjectSerialization.SaveObjectState(root);
                VaultSystem.SaveObject(state, name);
                string path = Path.Combine(userdata, "Vault", "Objects", name + ".json.gz");
                string json = ReadGz(path);
                string from = "\"ItemDef\":\"" + partId + "\"";
                int at = json.IndexOf(from, StringComparison.Ordinal);
                if (at < 0) { Check($"vault {key}: made", false, $"the save has no {from}"); File.Delete(path); return; }
                json = json.Substring(0, at) + "\"ItemDef\":\"" + missingId + "\"" + json.Substring(at + from.Length);
                WriteGz(path, json);
                vaultFiles.Add(name);
                manifest.Add($"vault={key}|{name}|{what} (made by the probe)");
                manifest.Add("modref=" + missingId);
                Check($"vault {key}: made", true, $"{name}: {partId} -> {missingId}");
            }
            catch (Exception e) { Check($"vault {key}: made", false, Ex(e)); }
        }

        string ManualPocket(SavedPlayerState saved, GameObject go, string tag, string what)
        {
            if (go == null || tag != null) return "";
            var entry = saved.Pockets?.FirstOrDefault(p => p != null && p.state != null && p.state.contents == null);
            if (entry == null) return $" | {what}: no pocket entry to put it in";
            entry.state.contents = ObjectSerialization.SaveObjectState(go);
            return $" | {what} put into pocket {entry.tag}'s saved state by the probe (no free pocket took it)";
        }

        // ================================================================================================ second run: load
        IEnumerator LoadHalf(string dir)
        {
            step = "load: setup";
            string mf = Path.Combine(dir, "manifest.txt");
            if (!File.Exists(mf))
            {
                Check("setup: the first run's saves", false, $"no {mf}: run selftest.py --only h3modsave first, with the same --report");
                yield break;
            }
            var lines = File.ReadAllLines(mf, Encoding.UTF8);
            string profileRel = lines.FirstOrDefault(l => l.StartsWith("profile=", StringComparison.Ordinal))?.Substring(8) ?? "";
            var modRefs = lines.Where(l => l.StartsWith("modref=", StringComparison.Ordinal)).Select(l => l.Substring(7)).Distinct().ToList();
            var vaults = lines.Where(l => l.StartsWith("vault=", StringComparison.Ordinal)).Select(l => l.Substring(6).Split('|')).Where(p => p.Length >= 3).ToList();
            foreach (var l in lines.Where(l => l.StartsWith("hub=", StringComparison.Ordinal))) Log("the saved Hub state: " + l.Substring(4));
            int known = modRefs.Count(Known);
            Check("setup: the mods are removed (none of their items is known to the game)", known == 0,
                  $"{known} of {modRefs.Count} still known{(known > 0 ? ": run this half on a game folder without the Quest mods" : "")}");

            // ---------------------------------------------------------------- the start
            step = "load: findings";
            var startEx = events.Where(e => e.type == LogType.Exception).ToList();
            Find($"start: {startEx.Count} exception(s) before the probe began");
            foreach (var e in startEx.Take(12)) Find($"start: exception during '{e.step}': {Short(e.text)} at {Top(e.stack, 6)}");
            Find("start: " + Heard(0, 12));
            var settings = Singleton<Settings>.I;
            bool tail = settings != null && settings.OnSettingsChanged != null &&
                        settings.OnSettingsChanged.GetInvocationList().Any(d => ReferenceEquals(d.Target, player) && d.Method.Name == "UpdateSettings");
            Find($"start: Player.Start {(tail ? "ran to its end" : "did NOT reach its end")} (its last step puts Player.UpdateSettings on Settings.OnSettingsChanged: {(tail ? "there" : "missing")})");
            Find("start: the player now holds " + Hands() + " | pockets " + Pockets());

            // ---------------------------------------------------------------- the next save
            step = "load: next save";
            int mark = events.Count;
            try
            {
                typeof(HubPlayerStateSaver).GetMethod("SaveHubPlayerState", Any).Invoke(null, null);
                WriteNow();
                string json = ReadGz(HubFile());
                var kept = modRefs.Where(r => json.Contains("\"" + r + "\"")).ToList();
                Find($"next save: the game's SaveHubPlayerState wrote {json.Length} characters | the mod items it still names: {(kept.Count == 0 ? "none (dropped)" : string.Join(", ", kept))} | {Heard(mark)}");
                Check("next save: the game's own save ran", true);
            }
            catch (Exception e) { Check("next save: the game's own save ran", false, Ex(e)); }

            // ---------------------------------------------------------------- each part alone, from the first run's file
            step = "load: parts";
            SavedPlayerState ps = null;
            try
            {
                string root = Path.Combine(dir, "userdata", profileRel);
                var jsonSettings = typeof(SaveManager).GetMethod("GetJsonSettings", Any).Invoke(null, null);
                var scope = Activator.CreateInstance(profile.GetType(), root, jsonSettings);
                ps = HubStateType.GetProperty("PlayerState").GetValue(GetOrCreate(scope, HubStateType, "PlayerHubState")) as SavedPlayerState;
                Check("parts: the first run's Hub state read with the game's loader", ps != null, root);
            }
            catch (Exception e) { Check("parts: the first run's Hub state read with the game's loader", false, Ex(e)); }

            var vaultStates = new Dictionary<string, CompoundObjectState>();
            foreach (var v in vaults)
            {
                try { vaultStates[v[0]] = VaultSystem.GetSavedObject(v[1]); }
                catch (Exception e) { Find($"vault {v[0]}: reading the file threw {Ex(e)}"); }
            }

            if (ps != null)
            {
                yield return Part("hand_left (as saved)", () => player.RestoreHolding(Footlong.Input.XRHand.Left, ps.HoldingInHandLeft));
                yield return Part("hand_right (as saved)", () => player.RestoreHolding(Footlong.Input.XRHand.Right, ps.HoldingInHandRight));
                yield return Part("pockets (as saved)", () => player.RestorePockets(ps.Pockets ?? new SavedPlayerState.SavedPocketState[0]));
                yield return Part("whole player state (Player.RestoreState, as Player.Start calls it)", () => player.RestoreState(ps));
            }
            if (vaultStates.TryGetValue("missing_mag", out var mm) && mm != null)
            {
                yield return Part("hand_right holding missing_mag (a gun whose magazine is unknown)",
                                  () => player.RestoreHolding(Footlong.Input.XRHand.Right, new SavedPlayerState.SavedHoldingInHand { State = Fresh(vaults, "missing_mag"), grabPointIndex = 0 }));
                var pocket = player.pockets.AllPockets().FirstOrDefault(p => !p.virtualPocket);
                if (pocket != null)
                    yield return Part($"pocket {pocket.tag} holding missing_mag",
                                      () => player.RestorePockets(new[] { new SavedPlayerState.SavedPocketState { tag = pocket.tag, state = new Pocket.SavedState { contents = Fresh(vaults, "missing_mag") } } }));
            }

            // ---------------------------------------------------------------- vault entries restored directly
            step = "load: vault restores";
            float x = -1.6f;
            foreach (var v in vaults)
            {
                var state = Fresh(vaults, v[0]);
                if (state == null) { Find($"vault {v[0]}: no file {v[1]}"); continue; }
                var ids = state.Objects.Select(o => o.ItemDef.RefId + (Known(o.ItemDef.RefId) ? "" : " (unknown)")).ToList();
                Find($"vault {v[0]} ({v[2]}): objects [{string.Join(", ", ids)}]");
                var at = Spot(x, 1.2f, 2.2f); x += 0.8f;
                yield return Part($"vault {v[0]} restored with ObjectSerialization.RestoreObjects", () => ObjectSerialization.RestoreObjects(state, at, Quaternion.identity));
            }

            // ---------------------------------------------------------------- the VendO's vault page
            step = "load: to the range";
            SceneDef range = null;
            foreach (var r in RangeRefs)
            {
                try { if (ExternalReference<SceneDef>.Create(r).TryGetAsset(out range) && range != null) break; } catch (Exception) { }
            }
            if (range == null) { Check("vault page: the Indoor Range's scene", false); WriteFindings(dir); yield break; }
            var oldPlayer = player;
            _ = FLSceneManager.SceneTransitionAsync(range, keepPlayerState: false, keepPlayerHealth: false);
            float t0 = Time.realtimeSinceStartup;
            SpawnerApp spawner = null;
            while (Time.realtimeSinceStartup - t0 < 240f)
            {
                player = Singleton<Player>.I;
                if (player != null && player != oldPlayer)
                    spawner = FindObjectsByType<SpawnerApp>(FindObjectsInactive.Include, FindObjectsSortMode.None)
                        .FirstOrDefault(s => s != null && s.VendOS != null && s.gameObject.scene.isLoaded && s.VendOS.gameObject.activeInHierarchy);
                if (spawner != null) break;
                yield return Seconds(0.5f);
            }
            Check("vault page: the Indoor Range with a VendO item spawner", spawner != null, $"after {Time.realtimeSinceStartup - t0:F0} s");
            if (spawner == null) { WriteFindings(dir); yield break; }
            yield return Seconds(3f);
            step = "load: vault page";
            mark = events.Count;
            try { spawner.VendOS.NavigateAppState(spawner, new SpawnerApp.VaultAppState(SpawnerApp.VaultFileType.Object, "")); }
            catch (Exception e) { Find("vault page: opening the list threw " + Ex(e)); }
            yield return Seconds(2f);
            var page = typeof(SpawnerApp).GetField("_vaultListPage", Any)?.GetValue(spawner) as VaultPage;
            Find($"vault page: the list {(page != null && page.isActiveAndEnabled ? "is open" : "did NOT open")}, {VaultSystem.GetSavedObjects().Length} entr(y/ies) in the folder | {Heard(mark)}");
            foreach (var v in vaults)
            {
                mark = events.Count;
                try { spawner.VendOS.NavigateAppState(spawner, new SpawnerApp.VaultAppState(SpawnerApp.VaultFileType.Object, v[1])); }
                catch (Exception e) { Find($"vault page {v[0]}: opening threw {Ex(e)}"); continue; }
                yield return Seconds(3f);
                var panel = page != null ? typeof(VaultPage).GetField("_loadItemPanel", Any)?.GetValue(page) : null;
                var text = panel != null ? panel.GetType().GetField("_outputText", Any)?.GetValue(panel) : null;
                string shown = text != null ? text.GetType().GetProperty("text")?.GetValue(text) as string : null;
                var load = panel != null ? panel.GetType().GetField("_loadButton", Any)?.GetValue(panel) as Button : null;
                Find($"vault page {v[0]}: the page ends on \"{Short(shown ?? "(no text)")}\" | Load {(load == null ? "missing" : load.interactable ? "on" : "off")} | {Heard(mark)}");
                if (load != null && load.interactable)
                {
                    int m2 = events.Count;
                    var before = Roots();
                    string threw = "nothing";
                    try { load.onClick.Invoke(); } catch (Exception e) { threw = Ex(e); }
                    yield return Seconds(1f);
                    var got = NewRoots(before);
                    Find($"vault page {v[0]}: Load pressed: threw {threw} | spawned {got.Count}: {string.Join(" ", got.Select(Describe))} | {Heard(m2)}");
                    foreach (var g in got) DestroyWithCompound(g);
                    yield return Frames(5);
                }
            }
            Check("vault page: every entry opened", true, $"{vaults.Count} entr(y/ies)");
            WriteFindings(dir);
        }

        // a fresh read of a vault file (RestoreObjects caches component states in the object it is given)
        static CompoundObjectState Fresh(List<string[]> vaults, string key)
        {
            var v = vaults.FirstOrDefault(p => p[0] == key);
            return v != null ? VaultSystem.GetSavedObject(v[1]) : null;
        }

        IEnumerator Part(string name, Action run)
        {
            foreach (var h in new[] { player.LeftInteractionHand, player.RightInteractionHand })
                try { if (h != null && h.IsHoldingSomething) h.ForceDrop(); } catch (Exception) { }
            yield return Frames(3);
            int mark = events.Count;
            var before = Roots();
            string threw = "nothing";
            try { run(); } catch (Exception e) { threw = Ex(e); }
            yield return Frames(30);
            var got = NewRoots(before);
            Find($"{name}: threw {threw} | spawned {got.Count}: {string.Join(" ", got.Select(Describe))} | holds {Hands()} | pockets {Pockets()} | {Heard(mark)}");
            foreach (var h in new[] { player.LeftInteractionHand, player.RightInteractionHand })
                try { if (h != null && h.IsHoldingSomething) h.ForceDrop(); } catch (Exception) { }
            foreach (var g in got) DestroyWithCompound(g);
            yield return Frames(5);
        }

        string Hands()
        {
            string One(InteractionHand h) => h == null ? "-" : h.IsHoldingSomething && h.HoldingInteractable != null ? SavedAs(h.HoldingInteractable.gameObject) : "nothing";
            return $"left {One(player.LeftInteractionHand)}, right {One(player.RightInteractionHand)}";
        }

        string Pockets()
        {
            var parts = new List<string>();
            foreach (var p in player.pockets.AllPockets())
                if (p.Occupied) parts.Add($"{p.tag}={(p.GetMainStored() != null ? SavedAs(p.GetMainStored().gameObject) : "?")}");
            return parts.Count == 0 ? "all empty" : string.Join(", ", parts);
        }

        void WriteFindings(string dir)
        {
            try
            {
                var all = new List<string>(findings) { "", "every error, exception, and warning logged, by step:" };
                foreach (var e in events)
                    all.Add($"[{e.step}] {e.type}: {Short(e.text)}" + (e.type == LogType.Exception || e.type == LogType.Error ? " at " + Top(e.stack, 6) : ""));
                File.WriteAllLines(Path.Combine(dir, "load_findings.txt"), all, new UTF8Encoding(false));
                Log($"findings written to {Path.Combine(dir, "load_findings.txt")}");
            }
            catch (Exception e) { Log("could not write the findings: " + Ex(e)); }
        }
    }
}
