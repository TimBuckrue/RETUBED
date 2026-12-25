using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using Footlong;
using Footlong.Serialization;
using UnityEngine;

namespace PortTest
{
    // -porttest-adapters (desktop, Hub): the mounts a new game build adds, from the new build's item list
    // (-porttest-new-items, recomp/dev/new_content.py: the items whose probe is "adapters": adapters with a mount of
    // their own, muzzle devices, attachments, bayonets; for v200609 the four muzzle rail adapters MuzzleDevice_RailAdapter_
    // QuadMini, _QuadNormal, _TopMini, _TopNormal and the bayonet adapter Adapter_Bayonet1913Adapter). For each:
    //   mount      it fits a mount of one of the host firearms (the first fit found by the mount's own CanFit, over
    //              its slots, the adapter's attach points, and rail positions) and attaches there (Attachment.
    //              DirectAttach, the game's attach without a hand, as a restored save attaches; threaded mounts get
    //              their full thread)
    //   hold       an attachment for the adapter's own mount (a reflex sight, laser, or grip on a rail adapter; a
    //              bayonet on the bayonet adapter) fits it and attaches; after the firearm has fallen and settled
    //              for 1.5 s both are still attached and have not moved against the firearm (5 mm, 2 degrees)
    //   save       the firearm saved and restored (ObjectSerialization): the copy has the adapter and its attachment
    //              attached again
    // Logs "[PortTest] adapters: <check>: PASS|FAIL (...)" and "[PortTest] adapters: N passed, M failed".
    public sealed class RailAdaptersProbe : NewBuildProbe
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void InstallMe() => Install<RailAdaptersProbe>("-porttest-adapters");

        protected override string Tag => "adapters";
        static readonly string[] MuzzleHosts = { "CivFlattopAR15", "M4A1", "AKM", "AK74", "SPAS12", "Model37", "SCARL" };
        static readonly string[] RailHosts = { "M4A1", "CivFlattopAR15", "SCARL", "AKS74U" };
        static readonly string[] RailParts = { "Reflex_RMR", "Reflex_MicroT2", "Laser_Bask", "Laser_CTracer", "Foregrip_Mk46k", "Foregrip_KVertForegrip" };
        static readonly string[] Bayonets = { "M9Bayonet", "M7Bayonet", "USMCBayonet", "M9BayonetBlack" };
        readonly List<GameObject> spawned = new List<GameObject>();

        protected override void Cleanup()
        {
            DropAll();
            foreach (var o in spawned) if (o != null) DestroyItem(o);
        }

        GameObject Spawn(string name, Vector3 at)
        {
            var d = FindItem(name);
            if (d == null) return null;
            var go = Items.SpawnItem(d, at, Quaternion.LookRotation(Forward));
            if (go != null) spawned.Add(go);
            return go;
        }

        // the first fit over the mounts under host (not the attachment's own), their slots, its attach points, rail positions
        static string AttachAnywhere(Attachment att, GameObject host)
        {
            var own = new HashSet<AttachmentMount>(att.GetComponentsInChildren<AttachmentMount>(true));
            foreach (var m in host.GetComponentsInChildren<AttachmentMount>(true))
            {
                if (own.Contains(m) || m.Mounts == null) continue;
                for (int mi = 0; mi < m.Mounts.Length; mi++)
                {
                    var slot = m.Mounts[mi];
                    float half = slot.HalfRailLength;
                    var positions = half > 0f ? new[] { 0f, -half * 0.5f, half * 0.5f, -half * 0.9f, half * 0.9f } : new[] { 0f };
                    for (int ai = 0; ai < att.AttachPoints.Length; ai++)
                        foreach (var rp in positions)
                            foreach (var rev in new[] { false, true })
                            {
                                if (!m.CanFit(att, mi, ai, rp, rev, out var newPos)) continue;
                                float turns = slot.IsThreaded && slot.ThreadPitch > 0f ? slot.ThreadLength / slot.ThreadPitch : 0f;
                                if (att.DirectAttach(m, mi, ai, newPos, rev, turns))
                                    return $"on '{m.name}' slot {mi} ({slot.Shape}{(slot.IsThreaded ? $", {turns:F1} turns" : "")}), attach point {ai}, rail {newPos:F3}{(rev ? " reversed" : "")}";
                            }
                }
            }
            return null;
        }

        static Footlong.Content.ItemDef DefOf(Component c)
        {
            var s = c != null ? c.GetComponentInParent<SerializableObjectRoot>() : null;
            return s != null && s.ItemDef.TryGetAsset(out var d) ? d : null;
        }

        static Attachment cAdOf(GameObject[] copy, Attachment adapter) =>
            copy?.Where(o => o != null).SelectMany(o => o.GetComponentsInChildren<Attachment>()).FirstOrDefault(a => a != null && DefOf(a) == DefOf(adapter));

        static Pose Rel(Transform host, Transform t) => new Pose(host.InverseTransformPoint(t.position), Quaternion.Inverse(host.rotation) * t.rotation);

        protected override IEnumerator Run()
        {
            yield return WaitForGame();
            if (!Check("set-up: the player", player != null, "")) yield break;
            var mine = ItemsFor(NewItems(), "adapters");
            Log($"INFO the new build's mounts for this probe: {(mine.Count > 0 ? string.Join(", ", mine.Select(x => $"{x.name} ({x.kind})")) : "none")}");
            foreach (var it in mine) yield return Guarded(it.name, OneMount(it));
            yield return DestroyAllLeavesFirst(spawned);
        }

        // one listed mount: an adapter (an attachment with a mount of its own) is mounted on a host and given an
        // attachment of its own; a muzzle device, an attachment, or a bayonet is mounted on a host. Muzzle devices try the
        // muzzle hosts first, the rest the rail hosts first (then the other list)
        IEnumerator OneMount(NewItem it)
        {
            string an = it.name;
            bool adapterKind = it.kind == "mount.adapter";
            bool muzzle = it.classes != null && it.classes.Contains("MuzzleDevice");
            var hosts = (muzzle ? MuzzleHosts.Concat(RailHosts) : RailHosts.Concat(MuzzleHosts)).Distinct().ToArray();
            var parts = RailParts.Concat(Bayonets).ToArray();
            var at = Front(0.7f, 0.0f);
            var ago = Spawn(an, at + Vector3.up * 0.3f);
            var adapter = ago != null ? ago.GetComponentInChildren<Attachment>() : null;
            int ownMounts = ago != null ? ago.GetComponentsInChildren<AttachmentMount>(true).Length : 0;
            if (!Check($"{an}: spawns as an attachment{(adapterKind ? " with a mount of its own" : "")} ({it.kind})", adapter != null && (!adapterKind || ownMounts > 0),
                       ago == null ? "not in the content" : $"Attachment {adapter != null}, mounts {ownMounts}")) { yield return DestroyAllLeavesFirst(spawned); yield break; }
            foreach (var rb in ago.GetComponentsInChildren<Rigidbody>()) rb.isKinematic = true;

            GameObject host = null; string where = null; string hostName = null;
            foreach (var h in hosts)
            {
                var hgo = Spawn(h, at);
                if (hgo == null) continue;
                foreach (var rb in hgo.GetComponentsInChildren<Rigidbody>()) rb.isKinematic = true;
                yield return Wait(0.2f);
                try { where = AttachAnywhere(adapter, hgo); } catch (Exception e) { where = null; Log($"INFO {an} on {h}: threw {Ex(e)}"); }
                if (where != null) { host = hgo; hostName = h; break; }
                spawned.Remove(hgo);
                yield return DestroyCompound(hgo);
            }
            if (!Check($"{an}: mounts on a host firearm", host != null && adapter.Attached, host != null ? $"{hostName}, {where}" : $"no fit on any of {string.Join(", ", hosts)}")) { yield return DestroyAllLeavesFirst(spawned); yield break; }
            yield return Wait(0.2f);

            Attachment part = null; string partWhere = null; string partName = null;
            if (adapterKind)
            {
                foreach (var pn in parts)
                {
                    var pgo = Spawn(pn, at + Vector3.up * 0.5f);
                    var p = pgo != null ? pgo.GetComponentInChildren<Attachment>() : null;
                    if (p == null) { if (pgo != null) { spawned.Remove(pgo); yield return DestroyCompound(pgo); } continue; }
                    foreach (var rb in pgo.GetComponentsInChildren<Rigidbody>()) rb.isKinematic = true;
                    yield return null;
                    try { partWhere = AttachAnywhere(p, adapter.gameObject); } catch (Exception e) { partWhere = null; Log($"INFO {pn} on {an}: threw {Ex(e)}"); }
                    if (partWhere != null) { part = p; partName = pn; break; }
                    spawned.Remove(pgo);
                    yield return DestroyCompound(pgo);
                }
                if (!Check($"{an}: an attachment mounts on the adapter", part != null && part.Attached, part != null ? $"{partName}, {partWhere}" : $"no fit for any of {string.Join(", ", parts)}")) { yield return DestroyAllLeavesFirst(spawned); yield break; }
            }

            // let the whole thing fall and settle
            var hostFa = host.GetComponentInChildren<FirearmBase>();
            var hostT = hostFa != null ? hostFa.transform : host.transform;
            var relA = Rel(hostT, adapter.transform); var relP = part != null ? Rel(hostT, part.transform) : default;
            var root = hostT.root.gameObject;
            foreach (var rb in root.GetComponentsInChildren<Rigidbody>()) { rb.isKinematic = false; rb.useGravity = true; }
            yield return Wait(1.5f);
            var nowA = Rel(hostT, adapter.transform);
            float dA = Vector3.Distance(nowA.position, relA.position), rA = Quaternion.Angle(nowA.rotation, relA.rotation);
            float dP = 0f, rP = 0f;
            if (part != null) { var nowP = Rel(hostT, part.transform); dP = Vector3.Distance(nowP.position, relP.position); rP = Quaternion.Angle(nowP.rotation, relP.rotation); }
            bool partOk = part == null || (part.Attached && part.AttachedMount != null && part.AttachedMount.GetComponentInParent<Attachment>() == adapter && dP < 0.005f && rP < 2f);
            Check($"{an}: hold: after falling and settling {(part != null ? "both are" : "it is")} attached and {(part != null ? "have" : "has")} not moved against the firearm",
                  adapter.Attached && dA < 0.005f && rA < 2f && partOk,
                  $"attached {adapter.Attached}{(part != null ? $" / {part.Attached}" : "")}; moved {dA * 1000f:F1} mm {rA:F1} deg{(part != null ? $" / {dP * 1000f:F1} mm {rP:F1} deg" : "")}; the firearm fell {(hostT.position - at).y:F2} m");

            // saved and restored
            GameObject[] copy = null; string note;
            try
            {
                var state = ObjectSerialization.SaveObjectState(root);
                copy = ObjectSerialization.RestoreObjects(state, at + Forward * 0.6f + Vector3.up * 0.3f, Quaternion.identity);
                note = $"{state.Objects.Count} object(s), {state.Affixments.Count} affixment(s) saved, {(copy != null ? copy.Length : 0)} restored";
            }
            catch (Exception e) { note = "threw " + Ex(e); }
            yield return Wait(0.5f);
            if (copy != null) spawned.AddRange(copy);
            var cAd = cAdOf(copy, adapter);
            var cPart = part == null ? null : copy?.Where(o => o != null).SelectMany(o => o.GetComponentsInChildren<Attachment>()).FirstOrDefault(a => a != null && a != cAdOf(copy, adapter) && DefOf(a) == DefOf(part));
            Check($"{an}: save: the restored copy has {(part != null ? "the adapter and its attachment" : "it")} attached", cAd != null && cAd.Attached && (part == null || (cPart != null && cPart.Attached)),
                  $"{note}; {an} {(cAd != null ? (cAd.Attached ? "attached" : "loose") : "missing")}{(part != null ? $", attachment {(cPart != null ? (cPart.Attached ? "attached" : "loose") : "missing")}" : "")}");
            yield return DestroyAllLeavesFirst(spawned);
            yield return Wait(0.3f);
        }
    }
}
