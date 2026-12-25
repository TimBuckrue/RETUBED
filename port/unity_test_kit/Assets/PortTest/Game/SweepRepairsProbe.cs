using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using Footlong;
using Footlong.Content;
using Footlong.PCG;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace PortTest
{
    // -porttest-sweeprepairs (desktop, Hub): proof of the machine code comparison sweep's repairs 600 to 610
    // (port/REPAIRS.md), each by an oracle that does not use the repaired code: state read back, the game's own log, or a
    // relation the machine code fixes. Each check is meant to FAIL on a game without the repair.
    //   600 EventTracker.IsEventValid, the sosig-profile filter: v200609 ignores whether the found sosig matches, so
    //       for each preposition (Is, IsNot) the answer for a matching and a non-matching sosig is the same, and a found
    //       sosig answers differently from none. Two profiles of different families from the content.
    //   602 BreakActionHingePhysical.Update: the break-open (or cock-on-open) sound. A coach gun held in the right hand,
    //       its release pressed with the right hand's buttons until the hinge unlatches; the barrel swings past the open
    //       threshold (the hinge's own _passedOpenThreshold) and no "[Audio] Could not play sound, event was not found"
    //       with a GUID that begins with zeros is logged (without the repair the sound's GUID is zeros and one real part).
    //       The other sites of #602 (bolt catch interaction, scoreboard, input mapping, projectile hits, platform start,
    //       the Hindi fixer) are not reached by a step whose result can be read: logged as not checked.
    //   603 InVentO.ChangePage: with page 2 shown, a change to page 1 has direction -1 and a change to page 3 has +1
    //       (pageChangeState read back; the InVentO's fields are put back at once, nothing is saved: save false).
    //   604 MagazinePalming.Update, a palmed pair into a gun: the desktop rig cannot palm a pair (the palm gesture of a
    //       hand with two magazines), so it is logged as not checked.
    //   605, 606 the vertical slice sosig classes: no shipped content holds them (a scan of v200609's footlong.base
    //       found no bundle with SosigLinkManagerVerticalSlice or SosigLinkVerticalSlice): logged as not checked.
    //   607 WienRpediaPageView.UpdateVisibleDefs: WienRpedia pages opened on a Hub VendOS until one has definition
    //       links; no InvalidCastException from the page view is logged, and its visible definitions equal those the
    //       probe counts itself (each link whose id starts with "definition:" and that the game's IsLinkVisible says is
    //       in the viewport), with at least one page showing one.
    //   608 GridShifterGraph: no shipped content holds a shifter graph (same scan): logged as not checked.
    //   609 MenuDropdownInput.Setup: a copy of a Hub settings dropdown set up for every unit system, turn mode, and
    //       teleport mode setting; its caption is the setting's own value's enum name (read from the setting).
    //   610 SL_Manager.SetupStepButtons: last, the certification range is loaded (its SceneDef found in the content),
    //       a lesson with steps, a definition, and a bay in the scene selected as a player selects it (SelectLesson with
    //       its id), the selection waited for, then started (StartCurrentLesson); no exception, one step button per step, each with its
    //       SL_StepButton component, and the manager's list holds them all.
    // First, a quick part of pure-logic checks for the packages' repairs, each on objects of the probe's own:
    //   787 I2's Polish plurals against the CLDR rule (12, 13, 14, 112 Plural; 2, 22, 24 Few; 5 Plural).
    //   790 an I2 spreadsheet import into a new source (unloading never, so nothing is written): string.Empty and the
    //       term's text read back from its term list; a one-cell header returns I2's bad-format text.
    //   788 a translation query with results returns its result.
    //   789 loading a missing file with logging on returns null and logs the failure.
    //   816, 828 both copies of Odin's float and double equality comparer delegates say NaN equals NaN.
    //   763 a motor on an inactive object: a NaN only in z of its base velocity, or of its attached rigidbody's
    //       velocity, is reset by UpdatePhase1 as one in x is.
    //   765 with no vignette, HandlePlayerHit throws and leaves the hit timer as it was.
    //   630 a plug and socket on inactive objects: a plug-in starts one rotate tween with id plug2 (DOTween's own list).
    //   Not checked, with the reason logged: 613, 629, 669, 768.
    // The 607 set-up tries every Hub VendOS (those holding a WienRpedia first) until one lists the app.
    // -porttest-sweeprepairs-facility (with -porttest-facility, FacilityAutopilot starts the run): only
    //   601 FacilityMap3D.ConstructMap: on the first level, once the map has been built, ConstructMap(true) is called
    //       again and the map reads constructed as soon as the call returns (v200609 builds it in one call; without the
    //       repair the build waits a frame per hall chunk and room).
    // Logs "[PortTest] sweeprepairs: N passed, M failed".
    public sealed class SweepRepairsProbe : NewBuildProbe
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void InstallMe() => Install<SweepRepairsProbe>("-porttest-sweeprepairs");

        protected override string Tag => "sweeprepairs";
        Gun g;
        readonly List<string> logs = new List<string>();
        bool listening;

        void OnLog(string msg, string stack, LogType type)
        {
            if (type == LogType.Log) return;
            if (logs.Count < 4000) logs.Add($"{type}: {msg} {(stack ?? "").Split('\n').FirstOrDefault()}");
        }

        void Listen() { if (!listening) { Application.logMessageReceived += OnLog; listening = true; } }

        protected override void Cleanup()
        {
            if (listening) { Application.logMessageReceived -= OnLog; listening = false; }
            DropAll();
            StopShots();
            if (g != null) DestroyGun(g);
            base.Cleanup();
        }

        List<string> LogsSince(int from, string contains) => logs.Skip(from).Where(l => l.Contains(contains)).ToList();

        static IEnumerable<T> AllOf<T>() where T : UnityEngine.Object =>
            FindObjectsByType<T>(FindObjectsInactive.Include, FindObjectsSortMode.None).Where(x => x != null);

        static MonoBehaviour FirstByTypeName(string name) =>
            AllOf<MonoBehaviour>().FirstOrDefault(m => m.GetType().Name == name && m.gameObject.scene.IsValid());

        static void NotChecked(Action<string> log, string repair, string why) => log($"INFO {repair}: not checked: {why}");

        // ---------------------------------------------------------------- 600

        IEnumerator EventFilter600()
        {
            var tracker = Singleton<EventTracker>.I;
            var profiles = ContentLoadManager.GetAssetsOfType<SosigProfile>().Where(p => p != null).ToList();
            SosigProfile a = profiles.FirstOrDefault(), b = a == null ? null : profiles.FirstOrDefault(p => p != a && p.Family != a.Family);
            if (!Check("600 set-up: the EventTracker and two sosig profiles of different families", tracker != null && a != null && b != null,
                       $"tracker {tracker != null}, {profiles.Count} profiles loaded{(a != null ? $", '{a.name}' ({a.Family})" : "")}{(b != null ? $", '{b.name}' ({b.Family})" : "")}")) yield break;
            bool Ask(EventFilter.Preposition prep, SosigProfile found)
            {
                var f = new EventFilter { objectType = EventFilter.ObjectType.SosigProfile, preposition = prep, sosigProfile = a, sosigFamily = a.Family };
                var data = found != null ? new object[] { found } : new object[0];
                return tracker.IsEventValid(EventTracker.EventType.Kill, new List<EventFilter> { f }, null, false, data);
            }
            bool isMatch = Ask(EventFilter.Preposition.Is, a), isOther = Ask(EventFilter.Preposition.Is, b), isNone = Ask(EventFilter.Preposition.Is, null);
            bool notMatch = Ask(EventFilter.Preposition.IsNot, a), notOther = Ask(EventFilter.Preposition.IsNot, b), notNone = Ask(EventFilter.Preposition.IsNot, null);
            string detail = $"filter profile '{a.name}': Is -> matching {isMatch}, other {isOther}, none {isNone}; IsNot -> matching {notMatch}, other {notOther}, none {notNone}";
            Check("600 the sosig filter ignores whether the found sosig matches, as v200609 (Is and IsNot give the same answer for a matching and an other sosig)", isMatch == isOther && notMatch == notOther, detail);
            Check("600 a found sosig answers differently from none, and IsNot is the opposite of Is", isMatch != isNone && notMatch != notNone && isMatch != notMatch, detail);
        }

        // ---------------------------------------------------------------- 602

        IEnumerator BreakOpenSound602()
        {
            if (!PrepareHands()) { Check("602 set-up: both hands on the desktop rig", false, ""); yield break; }
            g = SpawnLoaded("CoachGun12g", null, Front());
            if (!Check("602 set-up: the coach gun spawns", g.fa != null, g.loadNote)) yield break;
            var bl = g.fa as BreachLoadingFirearm;
            var hinge = bl != null ? bl.breakActionHinge : null;
            if (!Check("602 set-up: a break action with its hinge", hinge != null, g.fa.GetType().Name)) yield break;
            yield return HoldRight(g);
            if (!Check("602 set-up: held in the right hand", HeldRight(g), "")) yield break;
            yield return Wait(0.5f);
            if (!hinge.Locked) { hinge.Lock(); yield return Wait(0.3f); }
            int from = logs.Count;
            string pressed = "";
            foreach (var primary in new[] { true, false })
            {
                if (primary) SetPrimary(Footlong.Input.XRHand.Right, true); else SetSecondary(Footlong.Input.XRHand.Right, true);
                float t0 = Time.realtimeSinceStartup;
                while (hinge.Locked && Time.realtimeSinceStartup - t0 < 0.6f) yield return null;
                yield return Wait(0.1f);
                if (primary) SetPrimary(Footlong.Input.XRHand.Right, false); else SetSecondary(Footlong.Input.XRHand.Right, false);
                yield return Wait(0.2f);
                if (!hinge.Locked) { pressed = primary ? "A/X" : "B/Y"; break; }
            }
            float t1 = Time.realtimeSinceStartup;
            while (!Get<bool>(hinge, "_passedOpenThreshold") && Time.realtimeSinceStartup - t1 < 2f) yield return null;
            yield return Wait(0.5f);
            bool passed = Get<bool>(hinge, "_passedOpenThreshold");
            var notFound = LogsSince(from, "Could not play sound");
            var zeroGuid = notFound.Where(l => l.Contains("00000000-0000")).ToList();
            Check("602 set-up: the release unlatches the hinge and the barrel swings past the open threshold", pressed.Length > 0 && passed,
                  $"release by {(pressed.Length > 0 ? pressed : "neither A/X nor B/Y")}, hinge latched {hinge.Locked}, at {hinge.HingePosNrm:F2}, past the open threshold {passed}");
            if (passed)
                Check("602 the break-open sound is played by its own event (no 'event was not found' with a GUID of zeros)", zeroGuid.Count == 0,
                      zeroGuid.Count > 0 ? string.Join(" | ", zeroGuid.Take(3)) : $"none; other sounds not found: {(notFound.Count == 0 ? "none" : string.Join(" | ", notFound.Take(3)))}");
            DropAll();
            yield return Wait(0.2f);
            yield return DestroyGunLeavesFirst(g); g = null;
            NotChecked(Log, "602 (other sites)", "BoltCatchInteraction.UpdateInteraction, FacilityScoreboard's Start, Input.MapInput, Player.ProjectileHit, the platform start, and HindiFixer.Fix have no step on the desktop rig whose result shows the lost reference");
        }

        // ---------------------------------------------------------------- 603

        IEnumerator InVentOPage603()
        {
            var inv = AllOf<InVentO>().FirstOrDefault(i => i.gameObject.scene.IsValid() && TryGet(i, "grid") != null);
            if (!Check("603 set-up: an InVentO with its grid in the Hub", inv != null, $"{AllOf<InVentO>().Count()} InVentO found")) yield break;
            if (Get(inv, "pageChangeState") is object st0 && Get<bool>(st0, "changingPage"))
            {
                float t0 = Time.realtimeSinceStartup;
                while (Get<bool>(Get(inv, "pageChangeState"), "changingPage") && Time.realtimeSinceStartup - t0 < 5f) yield return null;
            }
            var grid = Get(inv, "grid");
            object state = Get(inv, "pageChangeState");
            int shown = Get<int>(inv, "displayingPage"), target = Get<int>(inv, "targetPage");
            bool canAdd = Get<bool>(grid, "canPlayerAddItems"), canRemove = Get<bool>(grid, "canPlayerRemoveItems");
            int Direction(int from, int to)
            {
                try
                {
                    Set(inv, "pageChangeState", Activator.CreateInstance(state.GetType()));
                    Set(inv, "displayingPage", from);
                    Call(inv, "ChangePage", to, false);
                    return Get<int>(Get(inv, "pageChangeState"), "direction");
                }
                finally
                {
                    Set(inv, "pageChangeState", state);
                    Set(inv, "displayingPage", shown);
                    Set(inv, "targetPage", target);
                    Set(grid, "canPlayerAddItems", canAdd);
                    Set(grid, "canPlayerRemoveItems", canRemove);
                }
            }
            int down = Direction(2, 1), up = Direction(2, 3), same = Direction(2, 2);
            Check("603 a page change to an earlier page has direction -1, to a later one +1, to the same 0", down == -1 && up == 1 && same == 0,
                  $"2 -> 1: {down}, 2 -> 3: {up}, 2 -> 2: {same}; the InVentO's fields put back (page {shown}, target {target})");
        }

        // ---------------------------------------------------------------- 607

        IEnumerator WienRpedia607()
        {
            // the Hub has several VendOS machines and not every one holds the WienRpedia: those that hold one among their
            // children are tried first, then the rest, each switched on (with its inactive parents) until its apps are up
            var all = AllOf<Footlong.VendOS.VendOS>().Where(v => v.gameObject.scene.IsValid()).ToList();
            if (!Check("607 set-up: a VendOS in the Hub", all.Count > 0, "")) yield break;
            bool HoldsWiki(Footlong.VendOS.VendOS v) => v.GetComponentsInChildren<MonoBehaviour>(true).Any(m => m != null && m.GetType().Name == "WienRpedia");
            var order = all.OrderBy(v => HoldsWiki(v) ? 0 : 1).ToList();
            Footlong.VendOS.VendOS os = null;
            Footlong.VendOS.App app = null;
            var switched = new List<GameObject>();
            var tried = new List<string>();
            foreach (var cand in order)
            {
                var on = new List<GameObject>();
                for (var t = cand.transform; t != null; t = t.parent)
                    if (!t.gameObject.activeSelf) { on.Add(t.gameObject); t.gameObject.SetActive(true); }
                float t0 = Time.realtimeSinceStartup;
                while ((cand.AllApps.Count == 0 || cand.CurrentApp == null) && Time.realtimeSinceStartup - t0 < 10f) yield return null;
                var found = cand.AllApps.FirstOrDefault(x => x != null && x.GetType().Name == "WienRpedia");
                tried.Add($"'{cand.name}' ({cand.AllApps.Count} apps{(HoldsWiki(cand) ? ", holds a WienRpedia" : "")})");
                if (found != null) { os = cand; app = found; switched = on; break; }
                foreach (var s in on) if (s != null) s.SetActive(false);
            }
            if (!Check("607 set-up: a Hub VendOS with the WienRpedia", app != null, string.Join(", ", tried))) yield break;
            var keys = (TryGet(app, "_pageLookup") as IDictionary)?.Keys.Cast<string>().OrderBy(k => k, StringComparer.Ordinal).ToList() ?? new List<string>();
            var stateType = app.GetType().GetNestedType("WikiAppState", BindingFlags.Public | BindingFlags.NonPublic);
            var isVisible = app.GetType().GetMethod("IsLinkVisible", BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic);
            if (!Check("607 set-up: WienRpedia pages, its page state, and IsLinkVisible", keys.Count > 0 && stateType != null && isVisible != null, $"{keys.Count} pages")) { foreach (var s in switched) if (s != null) s.SetActive(false); yield break; }
            int from = logs.Count;
            int withLinks = 0, withVisible = 0, mismatches = 0;
            var notes = new List<string>();
            foreach (var key in keys.Take(60))
            {
                try { os.NavigateAppState(app, (Footlong.VendOS.App.IAppState)Activator.CreateInstance(stateType, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic, null, new object[] { key }, null)); }
                catch (Exception e) { notes.Add($"'{key}': navigate threw {Ex(e)}"); continue; }
                Footlong.VendOS.WienRpedia.WienRpediaPageView view = null;
                float tp = Time.realtimeSinceStartup;
                while (Time.realtimeSinceStartup - tp < 3f)
                {
                    yield return null;
                    view = AllOf<Footlong.VendOS.WienRpedia.WienRpediaPageView>().FirstOrDefault(v => v.isActiveAndEnabled);
                    var b = view != null ? TryGet(view, "_body") as TMPro.TMP_Text : null;
                    if (b != null && b.textInfo != null && b.textInfo.linkCount > 0 && Time.realtimeSinceStartup - tp > 0.6f) break;
                }
                yield return Wait(0.4f);
                var body = view != null ? TryGet(view, "_body") as TMPro.TMP_Text : null;
                if (body == null || body.textInfo == null) continue;
                int defLinks = 0, visible = 0;
                Rect viewport = (Rect)Call(view, "GetViewportRect");
                for (int i = 0; i < body.textInfo.linkCount; i++)
                {
                    var li = body.textInfo.linkInfo[i];
                    if (!li.GetLinkID().StartsWith("definition:")) continue;
                    defLinks++;
                    if ((bool)isVisible.Invoke(null, new object[] { body, li, viewport })) visible++;
                }
                if (defLinks == 0) continue;
                withLinks++;
                int shown = (TryGet(view, "_visibleDefs") as ICollection)?.Count ?? -1;
                if (visible > 0) withVisible++;
                if (shown != visible) mismatches++;
                if (notes.Count < 8) notes.Add($"'{key}': {defLinks} definition links, {visible} visible by the probe's count, the page view shows {shown}");
                if (withVisible >= 3) break;
            }
            var casts = LogsSince(from, "InvalidCastException").Where(l => l.Contains("WienRpedia")).ToList();
            try { os.NavigateHome(); } catch (Exception) { }
            foreach (var s in switched) if (s != null) s.SetActive(false);
            Check("607 no InvalidCastException from the WienRpedia page view while its pages open", casts.Count == 0, casts.Count > 0 ? string.Join(" | ", casts.Take(2)) : $"none over {withLinks} pages with definition links");
            Check("607 the page view's visible definitions are the definition links in its viewport, on pages that show some", withVisible > 0 && mismatches == 0,
                  $"pages with definition links {withLinks}, with visible ones {withVisible}, mismatches {mismatches}; {string.Join("; ", notes)}");
        }

        // ---------------------------------------------------------------- 609

        IEnumerator DropdownCaptions609()
        {
            var settings = Singleton<Settings>.I != null ? Singleton<Settings>.I.settings : null;
            var proto = AllOf<MenuDropdownInput>().FirstOrDefault(m => m.gameObject.scene.IsValid() && m.dropdown != null && m.label != null);
            if (!Check("609 set-up: the settings and a Hub settings dropdown", settings != null && proto != null, $"settings {settings != null}, dropdowns {AllOf<MenuDropdownInput>().Count()}")) yield break;
            var holder = new GameObject("PortTest.SweepRepairs.Dropdowns");
            holder.SetActive(false);
            var copy = Instantiate(proto.gameObject, holder.transform).GetComponent<MenuDropdownInput>();
            var rows = new List<string>();
            int wrong = 0, seen = 0;
            foreach (var kv in settings)
            {
                var s = kv.Value;
                if (s == null) continue;
                string expected; Type enumType;
                switch (s.settingType)
                {
                    case SettingsSO.Setting.SettingType.UnitSystem: expected = s.unitSystemValue.ToString(); enumType = typeof(UnitConversion.UnitSystem); break;
                    case SettingsSO.Setting.SettingType.TurnMode: expected = s.turnValue.ToString(); enumType = typeof(LocomotionController.TurnMode); break;
                    case SettingsSO.Setting.SettingType.TeleportMode: expected = s.teleportValue.ToString(); enumType = typeof(RaycastCharacterController.TeleportMode); break;
                    default: continue;
                }
                string caption;
                try { copy.Setup(kv.Key, kv.Key, Enum.GetNames(enumType)); caption = copy.dropdown.captionText != null ? copy.dropdown.captionText.text : "(no caption text)"; }
                catch (Exception e) { caption = "threw " + Ex(e); }
                seen++;
                if (caption != expected) wrong++;
                rows.Add($"'{kv.Key}' ({s.settingType}): caption '{caption}', value '{expected}'");
            }
            Destroy(holder);
            Check("609 each unit system, turn mode, and teleport mode dropdown's caption is its setting's own value name", seen > 0 && wrong == 0, $"{seen} settings, {wrong} wrong; {string.Join("; ", rows)}");
            yield break;
        }

        // ---------------------------------------------------------------- 610

        IEnumerator LessonSteps610()
        {
            SceneDef target = ContentLoadManager.GetAssetsOfType<SceneDef>().FirstOrDefault(d => d != null && ((d.name ?? "").Contains("Certification") || (d.Name ?? "").Contains("Certification")));
            if (!Check("610 set-up: the certification range's SceneDef in the content", target != null,
                       target != null ? $"'{target.name}'" : "scene defs: " + string.Join(", ", ContentLoadManager.GetAssetsOfType<SceneDef>().Where(d => d != null).Select(d => d.name)))) yield break;
            int loads = 0;
            UnityEngine.Events.UnityAction<Scene, LoadSceneMode> count = (s, m) => loads++;
            SceneManager.sceneLoaded += count;
            float t0 = Time.realtimeSinceStartup;
            try { _ = FLSceneManager.SceneTransitionAsync(target, keepPlayerState: false, keepPlayerHealth: false); }
            catch (Exception e) { SceneManager.sceneLoaded -= count; Check("610 set-up: the transition to the certification range starts", false, Ex(e)); yield break; }
            SL_Manager mgr = null;
            while (Time.realtimeSinceStartup - t0 < 240f)
            {
                yield return Wait(0.5f);
                if (loads > 0 && (mgr = FindAnyObjectByType<SL_Manager>()) != null) break;
            }
            SceneManager.sceneLoaded -= count;
            if (!Check("610 set-up: the certification range loads with its lesson manager", mgr != null, $"after {Time.realtimeSinceStartup - t0:0} s, scene '{SceneManager.GetActiveScene().name}'")) yield break;
            yield return WaitForGame();
            yield return Wait(3f);
            // a lesson selected as a player selects one: SelectLesson with the lesson's own id, as its button passes it. The
            // ids compare as the game compares them (LocalizedString to string, read by reflection), and the lesson is one
            // with steps whose definition names a bay this scene holds, so StartCurrentLesson has a bay to teleport to
            var defs = (TryGet(TryGet(mgr, "lessonDefinitions"), "Lessons") as Array)?.Cast<object>().Where(d => d != null).ToList() ?? new List<object>();
            string IdOf(object o) { try { return TryGet(o, "id")?.ToString() ?? ""; } catch (Exception) { return ""; } }
            SL_Lesson lesson = null; string lessonId = null; object bayName = null; Component bay = null;
            var seen = new List<string>();
            foreach (var l in mgr.lessons ?? new SL_Lesson[0])
            {
                if (l == null) continue;
                string id = IdOf(l);
                int n = l.steps != null ? l.steps.Count : 0;
                var def = id.Length > 0 ? defs.FirstOrDefault(d => IdOf(d) == id) : null;
                object b = def != null ? TryGet(def, "bay") : null;
                Component bc = null;
                if (b != null) { try { bc = Call(mgr, "GetBay", b) as Component; } catch (Exception) { } }
                if (seen.Count < 12) seen.Add($"'{l.name}' id '{id}' steps {n} definition {(def != null ? "found" : "missing")} bay {(b != null ? b.ToString() : "-")} {(bc != null ? "in the scene" : "absent")}");
                if (n > 1 && def != null && bc != null) { lesson = l; lessonId = id; bayName = b; bay = bc; break; }
            }
            if (!Check("610 set-up: a lesson with steps, a definition, and a bay in this scene", lesson != null,
                       $"{(mgr.lessons ?? new SL_Lesson[0]).Length} lessons, {defs.Count} definitions; {string.Join("; ", seen)}")) yield break;
            string selThrew = null;
            try { mgr.SelectLesson(lessonId, false, false, ""); } catch (Exception e) { selThrew = Ex(e); }
            float ts = Time.realtimeSinceStartup;
            while (!(mgr.currentLesson == lesson && mgr.selectedLessonID == lessonId && mgr.lessonInfoGO != null && mgr.lessonInfoGO.activeSelf) && Time.realtimeSinceStartup - ts < 5f) yield return null;
            bool selected = mgr.currentLesson == lesson && mgr.selectedLessonID == lessonId;
            string Present(object o) => o == null || (o is UnityEngine.Object uo && uo == null) ? "MISSING" : "present";
            Transform spawn = null;
            try { spawn = Get(bay, "PlayerSpawnPoint") as Transform; } catch (Exception) { }
            var running = mgr.lessonRunningGOs;
            string parts = $"endOfLessonButtonHolder {Present(mgr.endOfLessonButtonHolder)}, the bay {Present(bay)} ({bayName}), its PlayerSpawnPoint {Present(spawn)}, Player {Present(Singleton<Player>.I)}, lessonSelectionGO {Present(mgr.lessonSelectionGO)}, lessonInfoGO {Present(mgr.lessonInfoGO)}, lessonRunningGOs {(running == null ? "MISSING" : running.Length + (running.Any(x => x == null) ? " with a missing one" : " present"))}, currentLesson {Present(mgr.currentLesson)}, lessonStepHolder {Present(mgr.lessonStepHolder)}, lessonStepButtonPrefab {Present(mgr.lessonStepButtonPrefab)}";
            bool ready = selected && selThrew == null && bay != null && spawn != null && Singleton<Player>.I != null && mgr.endOfLessonButtonHolder != null && mgr.lessonSelectionGO != null && mgr.lessonInfoGO != null
                         && running != null && !running.Any(x => x == null) && mgr.lessonStepHolder != null && mgr.lessonStepButtonPrefab != null;
            if (!Check("610 set-up: the lesson selected as a player selects it, and what StartCurrentLesson reads is there", ready,
                       $"lesson '{lesson.name}' id '{lessonId}' ({lesson.steps.Count} steps), bay {bayName}; {(selThrew != null ? "SelectLesson threw " + selThrew + "; " : "")}selected {selected} (current '{(mgr.currentLesson != null ? mgr.currentLesson.name : "none")}', id '{mgr.selectedLessonID}', info view {(mgr.lessonInfoGO != null && mgr.lessonInfoGO.activeSelf)}); {parts}")) yield break;
            int from = logs.Count;
            string threw = null;
            try { mgr.StartCurrentLesson(); }
            catch (Exception e) { threw = Ex(e); }
            yield return Wait(0.5f);
            int steps = lesson.steps.Count;
            var holder = mgr.lessonStepHolder != null ? mgr.lessonStepHolder.transform : null;
            int children = holder != null ? holder.childCount : -1;
            int withComponent = 0;
            if (holder != null) for (int i = 0; i < holder.childCount; i++) if (holder.GetChild(i).GetComponent<SL_StepButton>() != null) withComponent++;
            int listed = mgr.lessonStepButtons != null ? mgr.lessonStepButtons.Count(b => b != null) : -1;
            var errors = LogsSince(from, "GetComponent");
            Check("610 a started lesson gets one step button per step, each with its SL_StepButton, all in the manager's list", threw == null && children == steps && withComponent == steps && listed == steps,
                  $"lesson '{lesson.name}' with {steps} steps: {(threw != null ? "StartCurrentLesson threw " + threw + "; " : "")}buttons {children}, with SL_StepButton {withComponent}, listed {listed}{(errors.Count > 0 ? "; " + string.Join(" | ", errors.Take(2)) : "")}");
        }

        // ---------------------------------------------------------------- 601 (Facility)

        static bool LevelReady()
        {
            var gen = FindFirstObjectByType<GridLevelGenerator>();
            return gen != null && gen.DoneGenerating;
        }

        IEnumerator FacilityMap601()
        {
            if (!Check("601 set-up: started with -porttest-facility (FacilityAutopilot starts the run)", HasArg("-porttest-facility"), "")) yield break;
            float t0 = Time.realtimeSinceStartup;
            while (!LevelReady() && Time.realtimeSinceStartup - t0 < 480f) yield return Wait(0.5f);
            if (!Check("601 set-up: the run's first level generated within 480 s", LevelReady(), "")) yield break;
            yield return Wait(3f);
            var map = AllOf<FacilityMap3D>().FirstOrDefault(m => m.gameObject.scene.IsValid());
            if (!Check("601 set-up: a FacilityMap3D and a mappable level", map != null && FacilityMap3D.MapAvailable(), $"map {map != null}, available {FacilityMap3D.MapAvailable()}")) yield break;
            float tw = Time.realtimeSinceStartup;
            while ((!map.IsMapConstructed || Get<bool>(map, "constructingMap")) && Time.realtimeSinceStartup - tw < 60f) yield return null;
            Log($"INFO 601: the map's own build done {map.IsMapConstructed} after {Time.realtimeSinceStartup - tw:0.0} s (active {map.isActiveAndEnabled})");
            int frame = Time.frameCount;
            string threw = null;
            try { Call(map, "ConstructMap", true); } catch (Exception e) { threw = Ex(e); }
            bool built = map.IsMapConstructed;
            int sameFrame = Time.frameCount - frame;
            yield return null;
            Check("601 ConstructMap(timeSlice) builds the whole map in one call (constructed when the call returns)", threw == null && built,
                  $"{(threw != null ? "threw " + threw + "; " : "")}constructed right after the call {built} (frames passed {sameFrame}), a frame later {map.IsMapConstructed}");
        }

        // ---------------------------------------------------------------- the quick part: the packages' pure-logic repairs

        static Type FindType(string fullName)
        {
            foreach (var asm in AppDomain.CurrentDomain.GetAssemblies())
            {
                Type t = null;
                try { t = asm.GetType(fullName, false); } catch (Exception) { }
                if (t != null) return t;
            }
            return null;
        }

        static object CallStatic(Type t, string name, params object[] args)
        {
            var m = t.GetMethods(BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic)
                     .FirstOrDefault(x => x.Name == name && x.GetParameters().Length == args.Length);
            if (m == null) throw new MissingMethodException(t.FullName, name);
            try { return m.Invoke(null, args); }
            catch (TargetInvocationException e) when (e.InnerException != null) { throw e.InnerException; }
        }

        static object CallInst(object o, string name, Type[] sig, params object[] args)
        {
            var m = o.GetType().GetMethod(name, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic, null, sig, null);
            if (m == null) throw new MissingMethodException(o.GetType().FullName, name);
            try { return m.Invoke(o, args); }
            catch (TargetInvocationException e) when (e.InnerException != null) { throw e.InnerException; }
        }

        // 787: I2's Polish plural rule (CLDR "pl": few for n % 10 of 2 to 4 unless n % 100 is 12 to 14, many (I2's
        // Plural) for the rest above one), a known constant
        void Plural787()
        {
            var gl = FindType("I2.Loc.GoogleLanguages");
            if (!Check("787 set-up: I2's GoogleLanguages", gl != null, "")) return;
            var cases = new[] { (12, "Plural"), (13, "Plural"), (14, "Plural"), (22, "Few"), (2, "Few"), (5, "Plural"), (112, "Plural"), (24, "Few") };
            var rows = new List<string>(); int wrong = 0;
            foreach (var (n, want) in cases)
            {
                string got;
                try { got = CallStatic(gl, "GetPluralType", "pl", n)?.ToString(); } catch (Exception e) { got = "threw " + Ex(e); }
                if (got != want) wrong++;
                rows.Add($"{n}: {got} (CLDR {want})");
            }
            Check("787 Polish plurals follow the CLDR rule (12, 13, 14, and 112 are Plural, 22 and 24 Few)", wrong == 0, string.Join(", ", rows));
        }

        // 790: an I2 spreadsheet import into a source of the probe's own (unloading never, so nothing is written)
        void ImportCsv790()
        {
            var lsd = FindType("I2.Loc.LanguageSourceData");
            if (!Check("790 set-up: I2's LanguageSourceData", lsd != null, "")) return;
            object NewSource()
            {
                var s = Activator.CreateInstance(lsd);
                var f = lsd.GetField("_AllowUnloadingLanguages", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                if (f != null) f.SetValue(s, Enum.Parse(f.FieldType, "Never"));
                return s;
            }
            var mode = FindType("I2.Loc.eSpreadsheetUpdateMode");
            object replace = mode != null ? Enum.Parse(mode, "Replace") : null;
            var sig = new[] { typeof(string), typeof(List<string[]>), mode };
            string Import(object src, List<string[]> csv)
            {
                try { return (string)CallInst(src, "Import_CSV", sig, "", csv, replace); } catch (Exception e) { return "threw " + Ex(e); }
            }
            var src1 = NewSource();
            string r1 = Import(src1, new List<string[]> { new[] { "Key", "English" }, new[] { "PORTTEST_790", "Hello" } });
            string text = null;
            // read back from the source's own term list
            foreach (var term in (TryGet(src1, "mTerms") as IEnumerable) ?? new object[0])
                if (term != null && TryGet(term, "Term") as string == "PORTTEST_790") text = (TryGet(term, "Languages") as string[])?.FirstOrDefault();
            Check("790 a two-column spreadsheet imports: string.Empty returned and the term's English text set", r1 == "" && text == "Hello", $"returned '{r1}', term text '{text}'");
            string r2 = Import(NewSource(), new List<string[]> { new[] { "Key" }, new[] { "PORTTEST_790" } });
            Check("790 a one-cell header returns I2's bad-format text", r2 != null && r2.StartsWith("Bad Spreadsheet Format"), $"returned '{r2}'");
        }

        // 788: a translation query with results gives its result (the length test only reads the sign bit)
        void QueryResult788()
        {
            var gt = FindType("I2.Loc.GoogleTranslation"); var tq = FindType("I2.Loc.TranslationQuery");
            if (!Check("788 set-up: I2's GoogleTranslation and TranslationQuery", gt != null && tq != null, "")) return;
            object q = Activator.CreateInstance(tq);
            tq.GetField("Results").SetValue(q, new[] { "Hallo" });
            tq.GetField("TargetLanguagesCode").SetValue(q, new[] { "de" });
            var dict = (IDictionary)Activator.CreateInstance(typeof(Dictionary<,>).MakeGenericType(typeof(string), tq));
            dict["Hello"] = q;
            string got;
            try { got = (string)CallStatic(gt, "GetQueryResult", "Hello", "de", dict); } catch (Exception e) { got = "threw " + Ex(e); }
            Check("788 a query with results returns its translation", got == "Hallo", $"returned '{got}'");
        }

        // 789: loading a missing file with logging on returns null (the catch logs the resolved name)
        void LoadFile789()
        {
            var cps = FindType("I2.Loc.I2CustomPersistentStorage"); var ft = FindType("I2.Loc.PersistentStorage+eFileType");
            if (!Check("789 set-up: I2's custom persistent storage", cps != null && ft != null, "")) return;
            var storage = Activator.CreateInstance(cps);
            string name = "porttest_missing_" + Guid.NewGuid().ToString("N") + ".txt";
            int from = logs.Count;
            string result; string threw = null;
            try { result = (string)CallInst(storage, "LoadFile", new[] { ft, typeof(string), typeof(bool) }, Enum.Parse(ft, "Persistent"), name, true); }
            catch (Exception e) { result = null; threw = Ex(e); }
            var logged = LogsSince(from, name);
            Check("789 loading a missing file with logging on returns null and logs the failure", threw == null && result == null && logged.Count > 0,
                  $"{(threw != null ? "threw " + threw : "returned " + (result == null ? "null" : "text"))}; logged: {(logged.Count > 0 ? logged[0].Split('\n')[0] : "nothing")}");
        }

        // 816 and 828: Odin's float and double equality comparer delegates (both copies) say two NaN values are equal
        void NanComparers816828()
        {
            foreach (var (repair, typeName) in new[] { ("816", "Sirenix.Serialization.Utilities.TypeExtensions"), ("828", "Sirenix.Utilities.TypeExtensions") })
            {
                var t = FindType(typeName);
                var m = t?.GetMethod("GetEqualityComparerDelegate", BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic);
                if (!Check($"{repair} set-up: {typeName}.GetEqualityComparerDelegate", m != null, "")) continue;
                string detail; bool ok;
                try
                {
                    var f = (Func<float, float, bool>)m.MakeGenericMethod(typeof(float)).Invoke(null, null);
                    var d = (Func<double, double, bool>)m.MakeGenericMethod(typeof(double)).Invoke(null, null);
                    bool fNan = f(float.NaN, float.NaN), dNan = d(double.NaN, double.NaN), fSame = f(1.5f, 1.5f), fDiff = f(1f, 2f), dDiff = d(1.0, double.NaN);
                    ok = fNan && dNan && fSame && !fDiff && !dDiff;
                    detail = $"float NaN==NaN {fNan}, double NaN==NaN {dNan}, 1.5==1.5 {fSame}, 1==2 {fDiff}, 1==NaN {dDiff}";
                }
                catch (Exception e) { ok = false; detail = "threw " + Ex(e); }
                Check($"{repair} the float and double equality comparer delegates treat two NaN values as equal", ok, detail);
            }
        }

        // 763: a NaN only in z of BaseVelocity (and of the attached rigidbody's velocity) is reset by UpdatePhase1, as one
        // in x is. A motor of the probe's own on an inactive object: no controller, so only the velocity tests run
        void MotorNan763()
        {
            var go = new GameObject("PortTest.SweepRepairs.Motor");
            go.SetActive(false);
            try
            {
                var motor = go.AddComponent<KinematicCharacterController.KinematicCharacterMotor>();
                string Run1(Vector3 v, bool attached)
                {
                    if (attached) { motor.BaseVelocity = Vector3.zero; Set(motor, "_attachedRigidbodyVelocity", v); }
                    else motor.BaseVelocity = v;
                    // the velocity tests come first; on a motor that never woke (no lists, no controller) the rest of the
                    // step throws, which does not matter here
                    string tail = "";
                    try { motor.UpdatePhase1(0.01f); } catch (Exception e) { tail = $" (the rest of the step threw {e.GetType().Name})"; }
                    var after = attached ? Get<Vector3>(motor, "_attachedRigidbodyVelocity") : motor.BaseVelocity;
                    return (after == Vector3.zero ? "reset" : $"kept {after}") + tail;
                }
                string x = Run1(new Vector3(float.NaN, 0f, 0f), false), z = Run1(new Vector3(0f, 0f, float.NaN), false), az = Run1(new Vector3(0f, 0f, float.NaN), true), fine = Run1(new Vector3(1f, 2f, 3f), false);
                Check("763 a NaN only in z of the base velocity and of the attached rigidbody's velocity is reset, as one in x", x.StartsWith("reset") && z.StartsWith("reset") && az.StartsWith("reset") && !fine.StartsWith("reset"),
                      $"NaN in x: {x}; NaN in z: {z}; attached NaN in z: {az}; (1, 2, 3): {fine}");
            }
            finally { Destroy(go); }
        }

        // 765: with no vignette, HandlePlayerHit throws before it resets the hit timer (the null check comes first)
        void HitVfx765()
        {
            var go = new GameObject("PortTest.SweepRepairs.HitVFX");
            go.SetActive(false);
            try
            {
                var c = go.AddComponent<PlayerHitVFXController>();
                c.HitVFXCurve = AnimationCurve.Linear(0f, 0f, 1f, 1f);
                c.Vignette = null;
                Set(c, "animTimer", 0.37f);
                var m = typeof(PlayerHitVFXController).GetMethod("HandlePlayerHit");
                string threw = null;
                try { m.Invoke(c, new[] { Activator.CreateInstance(m.GetParameters()[0].ParameterType) }); }
                catch (TargetInvocationException e) { threw = (e.InnerException ?? e).GetType().Name; }
                float after = Get<float>(c, "animTimer");
                Check("765 with no vignette the hit throws and leaves the hit timer as it was", threw != null && Mathf.Approximately(after, 0.37f),
                      $"threw {threw ?? "nothing"}, timer 0.37 -> {after:F2}");
            }
            finally { Destroy(go); }
        }

        // 630: plugging in a detachable plug starts one rotate tween with id plug2 (a plug and socket of the probe's own,
        // inactive, with a radial interaction object, so the progress step returns at once)
        void PlugTween630()
        {
            var plugGo = new GameObject("PortTest.SweepRepairs.Plug");
            var sockGo = new GameObject("PortTest.SweepRepairs.Socket");
            plugGo.SetActive(false); sockGo.SetActive(false);
            try
            {
                var rb = plugGo.AddComponent<Rigidbody>();
                var pio = plugGo.AddComponent<PhysicsInteractionObject>();
                var typeField = typeof(PhysicsInteractionObject).GetField("objectType", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                typeField.SetValue(pio, Enum.Parse(typeField.FieldType, "Radial"));
                var plug = plugGo.AddComponent<DetachablePlug>();
                plug.rb = rb; plug.interactionObject = pio;
                var socket = sockGo.AddComponent<DetachablePlugSocket>();
                string threw = null;
                try { plug.PluggedIn(socket); } catch (Exception e) { threw = Ex(e); }
                var tweens = DG.Tweening.DOTween.TweensById("plug2") ?? new List<DG.Tweening.Tween>();
                int mine = tweens.Count(tw => ReferenceEquals(tw.target, plug.transform));
                Check("630 a plug-in starts one rotate tween with id plug2", threw == null && mine == 1, $"{(threw != null ? "threw " + threw + "; " : "")}tweens with id plug2 on the plug: {mine}");
                DG.Tweening.DOTween.Kill(plug.transform);
                DG.Tweening.DOTween.Kill("plug1"); DG.Tweening.DOTween.Kill("plug2");
            }
            finally { Destroy(plugGo); Destroy(sockGo); }
        }

        IEnumerator Quick()
        {
            foreach (var (label, step) in new (string, Action)[] { ("787", Plural787), ("790", ImportCsv790), ("788", QueryResult788), ("789", LoadFile789),
                                                                  ("816/828", NanComparers816828), ("763", MotorNan763), ("765", HitVfx765), ("630", PlugTween630) })
            {
                try { step(); } catch (Exception e) { Check($"{label} ran", false, ExWhere(e)); }
                yield return null;
            }
            NotChecked(Log, "613", "ResolveHitsJob runs inside the ballistics ECS system: two hits in one step with known times need an entity world and buffers built around the job, not done here");
            NotChecked(Log, "629", "CompleteChallenge's score update must throw inside the challenge range's save component, which the desktop rig can only make by breaking the save");
            NotChecked(Log, "669", "an exception inside GenericLootSpawner.Spawn needs a broken loot entry in a generating level, which the desktop rig cannot place without changing content");
            NotChecked(Log, "768", "only the exception type differs (InvalidCastException for NullReferenceException) and it needs a lesson step whose condition is not an ICondition, which no shipped lesson has");
        }

        // ---------------------------------------------------------------- the run

        protected override IEnumerator Run()
        {
            Listen();
            yield return WaitForGame();
            yield return Wait(2f);
            if (HasArg("-porttest-sweeprepairs-facility"))
            {
                yield return Guarded("601", FacilityMap601());
                yield break;
            }
            ListenShots();
            yield return Guarded("quick", Quick());
            yield return Guarded("600", EventFilter600());
            yield return Guarded("603", InVentOPage603());
            yield return Guarded("609", DropdownCaptions609());
            yield return Guarded("607", WienRpedia607());
            yield return Guarded("602", BreakOpenSound602());
            NotChecked(Log, "604", "the desktop rig cannot palm a pair of magazines (the palm gesture of a hand that holds two), so a palmed pair cannot go into a gun");
            NotChecked(Log, "605, 606", "no bundle of v200609's footlong.base holds SosigLinkManagerVerticalSlice or SosigLinkVerticalSlice: no player meets them");
            NotChecked(Log, "608", "no bundle of v200609's footlong.base holds a GridShifterGraph: no player meets one");
            NotChecked(Log, "601", "in the Facility only: run sweeprepairsfacility");
            yield return Guarded("610", LessonSteps610());
        }
    }
}
