using System;
using System.Collections;
using System.Linq;
using Footlong;
using Footlong.Content;
using UnityEngine;

namespace PortTest
{
    // -porttest-gloves (desktop, Hub): the wearables a new game build adds, from the new build's item list
    // (-porttest-new-items, recomp/dev/new_content.py: the items whose probe is "gloves"; for v200609 Santa Gloves, Slime
    // Gloves, and the slime colors Gloves_Slime_Blue, _Orange, _Pink). Gloves are selected the way a player selects gloves: the glove item put in the
    // player's glove wearable slots (Player.wearableSlots.gloveLeft / gloveRight, WearableSlot.Store), which the
    // GloveSwitcher follows. For each item that is a glove wearable:
    //   item       it spawns with a Storable whose wearable is a Gloves-slot ItemWearableDef with a worn glove prefab
    //   worn       stored in both glove slots (each slot then holds it), within 1 s both hands' HandAnimator wear a new
    //              Gloves instance of that item's worn glove prefab (identified by the prefab's name, read through its
    //              content handle: the worn instances' Gloves.wearableDef is not relied on, it is reported, and it must
    //              be the same for the new gloves as for the controls)
    //   shown      each hand's glove has enabled renderers with a mesh and materials, active in the scene, inside the
    //              main camera's view volume when the hand is held in front of the head
    // The controls Leather Driving Gloves and Gloves_Tactical_1 (older gloves) go through the same steps first.
    // The slots are put back as they were at the end (the probe's save folder is a scratch one in selftest.py).
    // Logs "[PortTest] gloves: <check>: PASS|FAIL (...)" and "[PortTest] gloves: N passed, M failed".
    public sealed class NewGlovesProbe : NewBuildProbe
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void InstallMe() => Install<NewGlovesProbe>("-porttest-gloves");

        protected override string Tag => "gloves";
        string[] Names = new string[0];   // from the new build's item list (the items whose probe is "gloves")
        // controls: gloves that were in the game before v200609, through the same steps, so a probe fault and a new-glove
        // fault tell apart (a control that fails means the steps, not the new gloves)
        static readonly string[] Controls = { "Leather Driving Gloves", "Gloves_Tactical_1" };
        GameObject left, right;

        protected override void Cleanup()
        {
            DropAll();
            ClearSlots();
        }

        void ClearSlots()
        {
            foreach (var s in new[] { player.wearableSlots.gloveLeft, player.wearableSlots.gloveRight })
            {
                var st = s != null && s.Occupied ? s.GetMainStored() : null;
                if (st == null) continue;
                try { s.Remove(st); } catch (Exception e) { Log("INFO removing from a glove slot threw " + Ex(e)); }
                DestroyItem(st.gameObject);
            }
        }

        static string Shown(HandAnimator anim)
        {
            if (anim == null || anim.WearingGloves == null) return null;
            var root = anim.WearingGloves.GetRoot(anim.hand);
            if (root == null || !root.activeInHierarchy) return null;
            var rends = root.GetComponentsInChildren<Renderer>().Where(r => r.enabled && r.gameObject.activeInHierarchy).ToArray();
            int meshed = rends.Count(r => (r is SkinnedMeshRenderer sk && sk.sharedMesh != null) || (r is MeshRenderer && r.GetComponent<MeshFilter>()?.sharedMesh != null));
            int mats = rends.Count(r => r.sharedMaterials.Length > 0 && r.sharedMaterials.All(m => m != null));
            return meshed > 0 && mats > 0 ? $"{rends.Length} renderer(s), {meshed} with a mesh, {mats} with materials" : null;
        }

        // a wearable for another slot (head, face, chest, belt, backpack, ears, outfit): stored in the player's slot of
        // that kind (WearableSlots.GetSlot), the slot then holds it and wears it (WearableSlot.Worn), and it comes out
        // again; a listed item with no ItemWearableDef fails
        IEnumerator OtherWearable(string label, ItemDef def, ItemWearableDef wd)
        {
            if (!Check($"{label}: a wearable (an ItemWearableDef)", wd != null, "listed as a wearable")) yield break;
            var slot = player.wearableSlots.GetSlot(wd.slot);
            var go = Items.SpawnItem(def, Front(0.5f, 0.1f), Quaternion.identity);
            var st = go != null ? go.GetComponentInChildren<Storable>() : null;
            if (!Check($"{label}: spawns as a storable wearable for the {wd.slot} slot, which the player has", st != null && st.wearable != null && slot != null,
                       $"storable {st != null}, wearable {(st != null && st.wearable != null)}, the player's {wd.slot} slot {(slot != null)}")) { if (go != null) DestroyItem(go); yield break; }
            var held = slot.Occupied ? slot.GetMainStored() : null;
            if (held != null) slot.Remove(held);
            string threw = null;
            try { if (slot.CanStore(st, true)) slot.Store(st, false, true); else threw = "the slot refuses it"; } catch (Exception e) { threw = Ex(e); }
            yield return Wait(0.5f);
            bool worn = slot.Occupied && slot.GetMainStored() == st && slot.Worn != null;
            Check($"{label}: worn: stored in the player's {wd.slot} slot, the slot holds it and wears it", threw == null && worn,
                  $"{(threw ?? "stored")}; occupied {slot.Occupied}, holds it {(slot.Occupied && slot.GetMainStored() == st)}, worn {(slot.Worn != null)}");
            try { if (slot.Occupied) slot.Remove(slot.GetMainStored()); } catch (Exception e) { Log($"INFO {label}: removing threw {Ex(e)}"); }
            if (held != null) { try { slot.Store(held, false, true); } catch (Exception) { } }
            yield return Wait(0.2f);
            DestroyItem(go);
        }

        protected override IEnumerator Run()
        {
            yield return WaitForGame();
            if (!Check("set-up: both hands on the desktop rig", player != null && PrepareHands(), "player and HandTrackingDriver's controllers")) yield break;
            var slotL = player.wearableSlots.gloveLeft;
            var slotR = player.wearableSlots.gloveRight;
            if (!Check("set-up: the player's glove slots", slotL != null && slotR != null, "")) yield break;
            var startL = slotL.Occupied ? slotL.GetMainStored()?.wearable?.Def : null;
            var startR = slotR.Occupied ? slotR.GetMainStored()?.wearable?.Def : null;
            Log($"INFO worn at the start: {(startL != null ? startL.name : "none")} / {(startR != null ? startR.name : "none")}");
            var animL = Left.animator; var animR = Right.animator;
            Names = ItemsFor(NewItems(), "gloves").Select(x => x.name).ToArray();
            Log($"INFO the new build's wearables for this probe: {(Names.Length > 0 ? string.Join(", ", Names) : "none")}");
            int tested = 0, controlsOk = 0;
            string controlDefNote = null;
            foreach (var n in Controls.Concat(Names))
            {
                bool control = Controls.Contains(n);
                string label = control ? $"control {n}" : n;
                var def = FindItem(n);
                if (control && def == null) { Log($"INFO {label}: not in the content"); continue; }
                if (!Check($"{label}: in the content", def != null, "")) continue;
                bool isGlove = def.TryGetProperty<ItemWearableDef>(out var wd) && wd.slot == ItemWearableDef.Slot.Gloves;
                if (!isGlove)
                {
                    if (control) { Log($"INFO {label}: not a Gloves-slot wearable"); continue; }
                    tested++;
                    yield return OtherWearable(label, def, wd);
                    continue;
                }
                if (!control) tested++;
                ClearSlots();
                yield return Wait(0.3f);
                left = Items.SpawnItem(def, Front(0.5f, 0.2f), Quaternion.identity);
                right = Items.SpawnItem(def, Front(0.5f, 0.1f), Quaternion.identity);
                var sl = left != null ? left.GetComponentInChildren<Storable>() : null;
                var sr = right != null ? right.GetComponentInChildren<Storable>() : null;
                if (!Check($"{label}: spawns as a storable glove wearable with a worn glove prefab", sl != null && sr != null && sl.wearable != null && wd.gloveWornPrefab != null,
                           $"storable {sl != null}, wearable {(sl != null && sl.wearable != null)}")) { DestroyItem(left); DestroyItem(right); continue; }
                string prefabName = null;
                try { var h = wd.gloveWornPrefab.GetHandle(); prefabName = h?.Object != null ? h.Object.name : null; h?.Release(); }
                catch (Exception e) { Log($"INFO {label}: the worn prefab's handle threw {Ex(e)}"); }
                var before = new System.Collections.Generic.HashSet<Gloves>(FindObjectsByType<Gloves>(FindObjectsInactive.Include, FindObjectsSortMode.None));
                string threw = null;
                try
                {
                    if (slotL.CanStore(sl, true)) slotL.Store(sl, false, true); else threw = "the left slot refuses it";
                    if (slotR.CanStore(sr, true)) slotR.Store(sr, false, true); else threw = (threw != null ? threw + "; " : "") + "the right slot refuses it";
                }
                catch (Exception e) { threw = Ex(e); }
                bool inSlots = slotL.Occupied && slotL.GetMainStored() == sl && slotR.Occupied && slotR.GetMainStored() == sr;
                Func<HandAnimator, bool> wears = a => a.WearingGloves != null && !before.Contains(a.WearingGloves) && prefabName != null && a.WearingGloves.gameObject.name.StartsWith(prefabName);
                float t0 = Time.realtimeSinceStartup;
                while (Time.realtimeSinceStartup - t0 < 1f && !(wears(animL) && wears(animR))) yield return null;
                bool worn = wears(animL) && wears(animR);
                Func<HandAnimator, string> who = a => a.WearingGloves == null ? "nothing" : $"'{a.WearingGloves.gameObject.name}' ({(before.Contains(a.WearingGloves) ? "worn before" : "new")}, wearableDef {(a.WearingGloves.wearableDef == null ? "null" : a.WearingGloves.wearableDef == wd ? "this item's" : "another")})";
                if (control && worn) controlsOk++;
                Check($"{label}: worn: in both glove slots, both hands wear a new instance of its worn glove prefab", threw == null && inSlots && worn,
                      $"{(threw ?? "stored")}, in both slots {inSlots}; prefab '{prefabName ?? "?"}'; left wears {who(animL)}; right wears {who(animR)}");
                string defNote = animR.WearingGloves == null ? null : animR.WearingGloves.wearableDef == null ? "null" : animR.WearingGloves.wearableDef == wd ? "this item's" : "another";
                if (control && worn && controlDefNote == null) controlDefNote = defNote;
                else if (!control && worn && controlDefNote != null)
                    Check($"{label}: the worn gloves name their wearable (Gloves.wearableDef) as the older gloves do", defNote == controlDefNote, $"new {defNote}, control {controlDefNote}");
                // the right hand in front of the head, then the drawing state
                var cam = Camera.main;
                PutController(Footlong.Input.XRHand.Right, cam.transform.position + cam.transform.forward * 0.35f, cam.transform.rotation);
                yield return Wait(0.3f);
                string shownL = Shown(animL), shownR = Shown(animR);
                bool inView = false;
                if (animR.WearingGloves != null && cam != null)
                {
                    var planes = GeometryUtility.CalculateFrustumPlanes(cam);
                    inView = animR.WearingGloves.GetRoot(animR.hand).GetComponentsInChildren<Renderer>().Any(r => r.enabled && GeometryUtility.TestPlanesAABB(planes, r.bounds));
                }
                Check($"{label}: shown: both gloves draw (renderers with a mesh and materials), the right one in the camera's view",
                      worn && shownL != null && shownR != null && inView, $"worn {worn}; left {shownL ?? "NOT drawn"}; right {shownR ?? "NOT drawn"}; in view {inView}");
            }
            Check("controls: at least one older glove goes through the same steps (else the steps are at fault, not the new gloves)", controlsOk > 0, $"{controlsOk} of {Controls.Length}");
            Check("wearables: every listed wearable was tested", tested == Names.Length, $"{tested} of {Names.Length}");
            ClearSlots();
            yield return Wait(0.3f);
        }
    }
}
