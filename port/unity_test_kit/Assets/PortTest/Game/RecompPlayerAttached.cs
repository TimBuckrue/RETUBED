using System;
using System.Collections.Generic;
using Footlong;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace PortTest
{
    // PORT (wp-recomp) - NOT recovered code: what moves with the player, found by POLLING (no game delegates):
    //   the Player hierarchy (Playspace, head, hands / gloves, body, wearables, anything parented under it),
    //   Player.Head, Player.LeftHand / RightHand, the two InteractionHands,
    //   each hand's held item (InteractionHand.HoldingInteractable) as a whole: its compound root (CompoundRigidbody,
    //   e.g. the "Affixment Root" the game makes when a magazine or attachment is affixed - the parts are parented under
    //   it) or, failing that, the topmost parent that is still part of an item (Interactable / VirtualRigidbody /
    //   CompoundRigidbody / FirearmBase / Rigidbody),
    //   the wrist menu (WristMenuManager objects, looked up at most once a second).
    // Used by the object motion vectors (RecompObjectMotionCounter) and by the depth-of-field aiming rule (held item).
    public static class RecompPlayerAttached
    {
        static WristMenuManager[] wristMenus = new WristMenuManager[0];
        static float wristAt = -10f;

        static RecompPlayerAttached()
        {
            SceneManager.sceneLoaded += (_, __) => wristAt = -10f;
        }

        static bool IsItemPart(Transform t) =>
            t.GetComponent<Interactable>() != null || t.GetComponent<CompoundRigidbody>() != null || t.GetComponent<VirtualRigidbody>() != null
            || t.GetComponent<FirearmBase>() != null || t.GetComponent<Rigidbody>() != null;

        // the whole of a held item (with its magazine, attachments, optic)
        public static Transform ItemRoot(Interactable it)
        {
            if (it == null) return null;
            Transform t = it.transform;
            try
            {
                var root = it.Root;
                if (root != null) t = root.transform;
                if (it.compound != null) t = it.compound.transform;
                else if (root != null && root.compound != null) t = root.compound.transform;
                var vr = it.virtualRigidbody;
                if (vr != null && vr.parent != null) t = vr.parent.transform;
            }
            catch (Exception) { }
            // stop below the player: a held item parented under a hand belongs to the hand's item, not to the Player
            while (t.parent != null && IsItemPart(t.parent) && t.parent.GetComponent<Player>() == null && t.parent.GetComponent<InteractionHand>() == null) t = t.parent;
            return t;
        }

        public static Interactable Held(InteractionHand h)
        {
            try { return h != null && h.IsHoldingSomething ? h.HoldingInteractable : null; }
            catch (Exception) { return null; }
        }

        public static Player CurrentPlayer()
        {
            try { return Singleton<Player>.I; } catch (Exception) { return null; }
        }

        static void Add(List<Transform> roots, Transform t)
        {
            if (t != null && !roots.Contains(t)) roots.Add(t);
        }

        // every root whose renderers move with the player, in a fixed order (the caller compares lists to see changes)
        public static void CollectRoots(List<Transform> roots)
        {
            roots.Clear();
            var p = CurrentPlayer();
            if (p == null) return;
            Add(roots, p.transform);
            try
            {
                Add(roots, p.Head);
                Add(roots, p.LeftHand);
                Add(roots, p.RightHand);
                if (p.LeftInteractionHand != null) Add(roots, p.LeftInteractionHand.transform);
                if (p.RightInteractionHand != null) Add(roots, p.RightInteractionHand.transform);
                Add(roots, ItemRoot(Held(p.LeftInteractionHand)));
                Add(roots, ItemRoot(Held(p.RightInteractionHand)));
            }
            catch (Exception) { }
            float now = Time.realtimeSinceStartup;
            if (now - wristAt > 5f)
            {
                wristAt = now;
                wristMenus = UnityEngine.Object.FindObjectsByType<WristMenuManager>(FindObjectsInactive.Exclude, FindObjectsSortMode.None);
            }
            foreach (var w in wristMenus) if (w != null) Add(roots, w.transform);
        }
    }
}
