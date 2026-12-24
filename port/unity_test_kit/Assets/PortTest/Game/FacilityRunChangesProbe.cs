using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using Footlong;
using Footlong.PCG;
using Footlong.Serialization;
using UnityEngine;

namespace PortTest
{
    // -porttest-facilitychanges (desktop, with -porttest-facility, which starts a campaign run from the Hub as a player
    // does; FacilityAutopilot): what game build v200609 changed around a Facility run.
    //   hub        in the Hub, before the run: no run in progress (HubManager.Start now clears a saved one); the
    //              Facility panel (FacilityPanel, which FacilityAutopilot works) has its daily run screen, which refreshes
    //              and makes a configuration exactly when it says it is ready to grind (the day comes from the online
    //              services, offline on PC)
    //   autosave   in the level, once it has generated: the run is saved as in progress exactly when the mode can save
    //              and quit (Facility.Run.config.GetMode().canSaveAndQuit; IsRunInProgress reads the file back)
    //   loot       the level's spawned loot is marked as scoreable (Items.SetScoreableLoot from LootSpawning,
    //              SecurityNode, and AIManager): at least one marked item in the level, and none of the items the player
    //              carries in is marked (only loot found in the run scores)
    //   extract    a marked loot item with a vendable value (only those count: RegisterExtractedItem) stored in a free pocket, then the player enters the grinder to the Hub
    //              (Facility.PlayerEnteredGrinderToHub, as ExtractLoopProbe does): the run's loot count goes up and the
    //              item's mark is cleared (loot on the body scores once, new in v200609); the run's end screen
    //              (FacilityScoreboard, in the scene the extraction loads) appears; no run is saved as in progress after it
    // The run's save files go to the probe's own save folder (selftest.py gives each probe one).
    // Logs "[PortTest] facilitychanges: <check>: PASS|FAIL (...)" and "[PortTest] facilitychanges: N passed, M failed".
    public sealed class FacilityRunChangesProbe : NewBuildProbe
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void InstallMe() => Install<FacilityRunChangesProbe>("-porttest-facilitychanges");

        protected override string Tag => "facilitychanges";

        static bool IsVendable(SerializableObjectRoot x)
        {
            Footlong.Content.ItemDef d;
            return x.ItemDef.TryGetAsset(out d) && d != null && d.HasProperty<Footlong.Content.ItemVendableDef>();
        }

        static bool LevelReady()
        {
            if (Facility.Run == null || Singleton<Facility>.I == null) return false;
            var gen = FindFirstObjectByType<GridLevelGenerator>();
            return gen != null && gen.DoneGenerating;
        }

        protected override IEnumerator Run()
        {
            if (!Check("set-up: started with -porttest-facility (the run is started by FacilityAutopilot)", HasArg("-porttest-facility"), "")) yield break;
            float t0 = Time.realtimeSinceStartup;
            while ((Singleton<Player>.I == null || FindObjectsByType<HubManager>(FindObjectsSortMode.None).Length == 0) && Time.realtimeSinceStartup - t0 < 120f) yield return null;
            yield return Wait(1f);

            // ---- the Hub
            bool inProgress = true; string ipErr = null;
            try { inProgress = Facility.IsRunInProgress(out _); } catch (Exception e) { ipErr = Ex(e); }
            Check("hub: no Facility run in progress in the Hub", ipErr == null && !inProgress, ipErr ?? $"in progress {inProgress}");

            // the daily run screen is the Facility panel's own (FacilityPanel._dailyRunMenu, a FacilityDailyRunScreen:
            // the panel FacilityAutopilot works, as a player does). The changed FacilityDailyRunMenu belongs to the older
            // FacilityMenuNew, which the v200609 Hub does not hold. The screen reads its day from the online services
            // (offline on PC), so a configuration is expected exactly when it says it is ready to grind
            FacilityPanel panel = null;
            float tp = Time.realtimeSinceStartup;
            while ((panel = FindFirstObjectByType<FacilityPanel>(FindObjectsInactive.Include)) == null && Time.realtimeSinceStartup - tp < 120f) yield return Wait(0.25f);
            string menuNote; bool menuOk = false;
            var daily = panel != null ? Get(panel, "_dailyRunMenu") as FacilityDailyRunScreen : null;
            if (panel == null) menuNote = "no FacilityPanel within 120 s";
            else if (daily == null) menuNote = $"the Facility panel '{panel.name}' has no daily run screen";
            else
            {
                try
                {
                    if (daily.isActiveAndEnabled) daily.Refresh();
                    bool readyToGrind = daily.ReadyToGrind();
                    var cfg = daily.GetConfig();
                    menuOk = (cfg != null) == readyToGrind;
                    menuNote = $"the Facility panel's daily run screen '{daily.name}', active {daily.isActiveAndEnabled} (refreshed only when active); ready to grind {readyToGrind}, configuration {(cfg != null ? "made" : "none")}";
                }
                catch (Exception e) { menuNote = "threw " + Ex(e); }
            }
            Check("hub: the Facility panel's daily run screen refreshes and makes a configuration exactly when it is ready", menuOk, menuNote);

            // ---- the level
            t0 = Time.realtimeSinceStartup;
            while (!LevelReady() && Time.realtimeSinceStartup - t0 < 480f) yield return Wait(0.5f);
            if (!Check("level: the run's first level generated within 480 s", LevelReady(), $"run {Facility.Run != null}, Facility {Singleton<Facility>.I != null}")) yield break;
            yield return Wait(5f);

            object canSave = null; string modeErr = null;
            try { canSave = TryGet(Facility.Run.config.GetMode(), "canSaveAndQuit"); } catch (Exception e) { modeErr = Ex(e); }
            bool saved = false; string saveErr = null; FacilityRun savedRun = null;
            try { saved = Facility.IsRunInProgress(out savedRun); } catch (Exception e) { saveErr = Ex(e); }
            Check("autosave: the run is saved as in progress at the level's start exactly when its mode can save and quit",
                  saveErr == null && modeErr == null && canSave is bool cs && saved == cs && (!saved || savedRun != null),
                  $"{(saveErr ?? modeErr ?? "read")}; in progress {saved}, saved run {(savedRun != null)}; the mode's canSaveAndQuit {(canSave ?? "not found")}");

            // ---- loot marks
            var facScene = Singleton<Facility>.I.gameObject.scene;
            var carried = new HashSet<SerializableObjectRoot>();
            try
            {
                foreach (var s in Singleton<Player>.I.GetComponentsInChildren<SerializableObjectRoot>(true)) carried.Add(s);
                foreach (var st in Singleton<Player>.I.GetAllStorables())
                    if (st != null) foreach (var s in st.GetComponentsInChildren<SerializableObjectRoot>(true)) carried.Add(s);
            }
            catch (Exception e) { Log("INFO the player's storables threw " + Ex(e)); }
            var all = FindObjectsByType<SerializableObjectRoot>(FindObjectsInactive.Exclude, FindObjectsSortMode.None);
            int marked = all.Count(s => s.ScoreableLoot && !carried.Contains(s));
            int carriedMarked = carried.Count(s => s != null && s.ScoreableLoot);
            Check("loot: the level's loot is marked scoreable and nothing the player carries in is",
                  marked > 0 && carriedMarked == 0,
                  $"{all.Length} saved objects loaded ({all.Count(s => s.gameObject.scene == facScene)} in the level's scene); marked {marked}; carried by the player {carried.Count}, of them marked {carriedMarked}");

            // ---- extraction with loot on the body
            var fac = Singleton<Facility>.I;
            SerializableObjectRoot lootItem = null; Pocket pocket = null;
            // a marked item that has a vendable value: Facility.RegisterExtractedItem counts an item (loot count and
            // value) only when its ItemDef has an ItemVendableDef; the mark is cleared either way
            // (ScanExtractedItemRecursive), so an unvendable marked item (an ammo box) clears without counting
            foreach (var s in all.Where(x => x != null && x.ScoreableLoot && !carried.Contains(x)
                                             && IsVendable(x)))
            {
                var st = s.GetComponent<Storable>();
                if (st == null || st.IsInStorage) continue;
                pocket = Singleton<Player>.I.pockets.AllPockets().FirstOrDefault(pk => !pk.Occupied && !pk.virtualPocket && pk.CanStore(st, true));
                if (pocket == null) continue;
                try { pocket.Store(st, false, true); } catch (Exception e) { Log("INFO storing a loot item threw " + Ex(e)); pocket = null; continue; }
                if (pocket.Occupied) { lootItem = s; break; }
            }
            Check("extract: a marked loot item with a vendable value goes into a free pocket", lootItem != null, lootItem != null ? $"'{lootItem.name}' in pocket '{pocket.name}'" : "no marked vendable loot item fits a free pocket");
            object tracker = TryGet(fac, "scoreTracker");
            object score0 = tracker != null ? TryGet(tracker, "Score") : null;
            int count0 = score0 != null && TryGet(score0, "lootCount") is int c0 ? c0 : -1;
            // the spawn room delivers the loadout's starting equipment after its equipmentDelay while the player stands in
            // its volume (FacilitySpawnRoom.WaitAndGiveEquipment); extracting before that leaves its wait running past
            // the scene change (Volume.ContainsPoint on the unloaded room) and its delivery dissolving at the unload.
            // A player is never out that fast: the probe waits the delay and 10 s more (60 s at most) before extracting
            var room = FindFirstObjectByType<FacilitySpawnRoom>();
            float delay = room != null && TryGet(room, "equipmentDelay") is float d ? d : 20f;
            float waitFor = Mathf.Min(60f, delay + 10f);
            Log($"INFO waiting {waitFor:F0} s for the spawn room's starting equipment (its equipmentDelay {delay:F0} s, spawn room {(room != null)})");
            yield return Wait(waitFor);
            // nothing held across the scene change the extraction starts: a multi-grab dissolved during the scene change
            // after the Player is gone throws in the game (Throwable.GetFinalThrowVelocity from MultiGrabInstance.Dissolve)
            DropAll();
            var mgs = FindObjectsByType<MultiGrabInstance>(FindObjectsSortMode.None);
            Log($"INFO multi-grabs before the extraction: {mgs.Length}" + string.Concat(mgs.Select(mg => $"; hand {mg.hand}, {mg.children.Count} item(s), first '{(mg.children.Count > 0 && mg.children[0] != null ? mg.children[0].name : "?")}'")));
            yield return Wait(0.5f);
            string grindErr = null;
            try { fac.PlayerEnteredGrinderToHub(); } catch (Exception e) { grindErr = Ex(e); }
            object score1 = tracker != null ? TryGet(tracker, "Score") : null;
            int count1 = score1 != null && TryGet(score1, "lootCount") is int c1 ? c1 : -1;
            bool cleared = lootItem != null && !lootItem.ScoreableLoot;
            Check("extract: the grinder scores the loot on the body once (the run's loot count goes up, the item's mark is cleared)",
                  grindErr == null && lootItem != null && count0 >= 0 && count1 > count0 && cleared,
                  $"{(grindErr ?? "entered the grinder")}; loot count {count0} -> {count1}; the item's mark cleared {cleared}");
            FacilityScoreboard board = null;
            float tb = Time.realtimeSinceStartup;
            while ((board = FindFirstObjectByType<FacilityScoreboard>()) == null && Time.realtimeSinceStartup - tb < 180f) yield return Wait(0.5f);
            Check("scoreboard: the run's end screen (FacilityScoreboard) loads after the extraction", board != null,
                  board != null ? $"in '{board.gameObject.scene.name}' after {Time.realtimeSinceStartup - tb:F0} s" : "not within 180 s");
            yield return Wait(2f);
            bool still = true; string e2 = null;
            try { still = Facility.IsRunInProgress(out _); } catch (Exception e) { e2 = Ex(e); }
            Check("extract: after the extraction no run is saved as in progress", e2 == null && !still, e2 ?? $"in progress {still}");
        }
    }
}
