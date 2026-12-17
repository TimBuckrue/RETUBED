using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using Footlong;
using UnityEngine;
using ConfiguRApp = Footlong.VendOS.ConfiguR.ConfiguR;
using VendOSApp = Footlong.VendOS.VendOS;

namespace PortTest
{
    // -porttest-psvr2 (desktop, no headset, no PSVR2): RecompPsvr2 against a recording stand-in for the toolkit's library.
    //   absent    without a headset nothing is looked for and the settings tab does not exist
    //   command   the 56-byte trigger command of each effect
    //   model     the effect chosen through a pull of a semi-automatic, a blocked trigger, an uncocked one, a double
    //             action pull and automatic fire (RecompPsvr2Triggers.Choose)
    //   firearms  every firearm in the scene: its break and reset read from the game's data
    //   driver    with the stand-in connected: the tab appears; a made-up firearm in the right hand sends the right
    //             controller's commands as its trigger moves; strength follows the setting; a shot and a hit pulse the
    //             headset motor; the toggles switch each off
    //   loading   the first PSVR2 report (0.2.9): the effect of a pistol whose magazine goes in and chambers a round,
    //             and of a derringer whose breech closes on its cartridges, did not reach the trigger; the same command
    //             worked where it was sent anew between pulls. The stand-in passes a command on only when it differs
    //             from its last one (as the toolkit's driver does) and can lose the controller's effect the way the
    //             hardware did; the effect has to be back on the controller after the loading, after a while held
    //             unchanged, and not be sent again while the trigger is inside a wall
    //   compound  the second PSVR2 report (0.2.10): a pistol with its magazine locked in got no effect at all, because the
    //             game then joins firearm and magazine into one body (CompoundRigidbody) and the hand holds that body's
    //             Interactable, not the firearm's. Real M1911A1s on the desktop rig (DesktopRig, the right controller
    //             put on the main grip, the grip squeezed: the game's own hover and grab): A picked up empty, then its
    //             magazine locked in while held (MagazineWell's affix, VirtualRigidbody.TransferHolding); B magazine in
    //             first, then picked up. Each must end with the hand holding the compound, the firearm found through
    //             it, RETUBED 0.2.10's lookup (kept in the probe as the control) finding none, "magazine in", and the
    //             firearm's effect wanted for the right trigger
    // Logs "[PortTest] psvr2: <check>: PASS|FAIL ..." and "[PortTest] psvr2: N passed, M failed".
    public sealed class RecompPsvr2Probe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-psvr2") < 0) return;
            var go = new GameObject("PortTest.RecompPsvr2Probe");
            DontDestroyOnLoad(go);
            go.AddComponent<RecompPsvr2Probe>();
        }

        // The toolkit's library and driver, and the controller: "last" is the last command sent; "passed" the last one
        // the driver passed on (it ignores a command equal to it); "applied" what the controller's trigger does.
        sealed class Recorder : RecompPsvr2.IBackend
        {
            public readonly object gate = new object();
            public readonly List<string> log = new List<string>();
            public readonly byte[][] last = { new byte[RecompPsvr2.CommandBytes], new byte[RecompPsvr2.CommandBytes] };
            readonly byte[][] passed = { new byte[RecompPsvr2.CommandBytes], new byte[RecompPsvr2.CommandBytes] };
            readonly byte[][] applied = { new byte[RecompPsvr2.CommandBytes], new byte[RecompPsvr2.CommandBytes] };
            readonly byte[] off = new byte[RecompPsvr2.CommandBytes];
            public readonly int[] triggerCalls = new int[2];
            public readonly int[] againCalls = new int[2];
            readonly List<string>[] againWhy = { new List<string>(), new List<string>() };   // why each send again was made
            public int rumble = -1, rumbleOn, closed;

            public bool Connect(out string note) { note = "stand-in"; return true; }

            void Pass(int controller, byte[] command)
            {
                bool same = true;
                for (int i = 0; i < RecompPsvr2.CommandBytes; i++) if (command[i] != passed[controller][i]) same = false;
                if (same) return;   // the driver passes on changes only
                Array.Copy(command, passed[controller], RecompPsvr2.CommandBytes);
                Array.Copy(command, applied[controller], RecompPsvr2.CommandBytes);
            }

            public int SetTrigger(int controller, byte[] command)
            {
                lock (gate)
                {
                    Array.Copy(command, last[controller], RecompPsvr2.CommandBytes);
                    triggerCalls[controller]++;
                    Pass(controller, command);
                    log.Add($"{(controller == 0 ? "L" : "R")}:{command[0]}/{command[8]}/{command[9]}/{command[10]}/{command[11]}");
                }
                return 0;
            }

            public int SetTriggerAgain(int controller, byte[] command)
            {
                lock (gate)
                {
                    Array.Copy(command, last[controller], RecompPsvr2.CommandBytes);
                    againCalls[controller]++;
                    againWhy[controller].Add(RecompPsvr2.SentAgainWhy[controller] ?? "?");
                    Pass(controller, off);
                    Pass(controller, command);
                    log.Add($"{(controller == 0 ? "L" : "R")} again:{command[0]}/{command[8]}/{command[9]}/{command[10]}/{command[11]}");
                }
                return 0;
            }

            /// <summary>The controller's effect is replaced by something else (the driver still counts it as passed).</summary>
            public void Drop(int controller) { lock (gate) Array.Clear(applied[controller], 0, RecompPsvr2.CommandBytes); }

            public string Applied(int controller) { lock (gate) return $"{applied[controller][0]}/{applied[controller][8]}/{applied[controller][9]}/{applied[controller][10]}/{applied[controller][11]}"; }

            public int AgainCount(int controller) { lock (gate) return againCalls[controller]; }

            /// <summary>Why the send again number <paramref name="index"/> (counted from 0) was made; null: not made yet.</summary>
            public string AgainWhy(int controller, int index) { lock (gate) return index < againWhy[controller].Count ? againWhy[controller][index] : null; }

            public bool Logged(string entry) { lock (gate) return log.Contains(entry); }

            public int RumbleOn { get { lock (gate) return rumbleOn; } }
            public int Rumble { get { lock (gate) return rumble; } }

            public int SetRumble(byte hz)
            {
                lock (gate)
                {
                    if (hz != 0 && rumble <= 0) rumbleOn++;
                    rumble = hz;
                    log.Add("H:" + hz);
                }
                return 0;
            }

            public void Close() { lock (gate) closed++; }

            public string Last(int controller) { lock (gate) return $"{last[controller][0]}/{last[controller][8]}/{last[controller][9]}/{last[controller][10]}/{last[controller][11]}"; }
        }

        int passed, failed;

        static void Log(string s) => Debug.Log("[PortTest] psvr2: " + s);

        void Check(string name, bool ok, string detail)
        {
            if (ok) passed++; else failed++;
            Log($"{name}: {(ok ? "PASS" : "FAIL")} ({detail})");
        }

        static IEnumerator Wait(float seconds)
        {
            float t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < seconds) yield return null;
        }

        /// <summary>Seconds of real time a wanted state may take to arrive on a loaded machine (self-test runs side by side).</summary>
        const float Limit = 10f;

        // until the condition holds (looked at every frame), at most limit seconds of real time
        static IEnumerator Until(Func<bool> done, float limit = Limit)
        {
            float t0 = Time.realtimeSinceStartup;
            while (!done() && Time.realtimeSinceStartup - t0 < limit) yield return null;
        }

        // for a check that something does NOT happen: at least this long and at least this many frames, so the game's
        // tick has run on the new state however slow the frames are
        static IEnumerator Quiet(float seconds, int frames)
        {
            float t0 = Time.realtimeSinceStartup;
            for (int i = 0; i < frames || Time.realtimeSinceStartup - t0 < seconds; i++) yield return null;
        }

        // A game window without focus pauses the game (Pause.OnApplicationFocus(false)), and side by side in a self-test
        // run the focus goes to another game's window: while paused the trigger effects are off (RecompPsvr2Triggers.Tick)
        // and the hand does not take hold of anything, so every trigger check read "0/0/0/0/0". The pause is held off
        // while the probe runs, as RecompProbe and the other probes do.
        bool holdPause, blockBefore;

        void LateUpdate()
        {
            if (!holdPause) return;
            try
            {
                if (Pause.IsPaused) { Pause.BlockPauseUnpause = false; Pause.ForceUnpauseGame(); Log("game was paused - unpaused"); }
                Pause.BlockPauseUnpause = true;   // the game unblocks 2 s after a load; keep it held
            }
            catch (Exception) { }
        }

        static Footlong.Content.ItemDef FindItem(string name)
        {
            foreach (var d in Footlong.Content.ContentLoadManager.GetAssetsOfType<Footlong.Content.ItemDef>())
                if (d != null && d.name == name) return d;
            return null;
        }

        static GameObject CompoundObject(Interactable held)
        {
            if (held == null) return null;
            if (held.compound != null) return held.compound.gameObject;
            var root = held.Root;
            return root != null && root.compound != null ? root.compound.gameObject : null;
        }

        static string MagText(int m) => m == 2 ? "magazine in" : m == 1 ? "magazine well empty" : "no magazine well";

        // RETUBED 0.2.10's lookup, kept as the control: the firearm on the held Interactable itself, by its main grip
        static FirearmBase OldLookup(InteractionHand ih)
        {
            var held = ih != null ? ih.HoldingInteractable : null;
            if (held == null || !held.TryGetComponent(out FirearmBase f)) return null;
            return f.mainGrip != null && f.mainGrip.MainHoldingHand == ih ? f : null;
        }

        // the right controller (no headset: PCVRPlatform's pose override, as ChallengeProbe and GunAutopilot do)
        Transform rightCtrl, ctrlParent;
        bool setPoseOverride;

        bool PrepareRightHand()
        {
            if (rightCtrl != null) return true;
            var player = Singleton<Player>.I;
            if (player == null) return false;
            DesktopRig.Apply(player);
            var driver = FindFirstObjectByType<HandTrackingDriver>();
            rightCtrl = driver == null ? null : typeof(HandTrackingDriver).GetField("rightController", BindingFlags.NonPublic | BindingFlags.Instance)?.GetValue(driver) as Transform;
            if (rightCtrl == null) return false;
            ctrlParent = rightCtrl.parent;
            if (Footlong.Platforms.PCVRPlatform.ControllerPoseOverride == null)
            {
                Footlong.Platforms.PCVRPlatform.ControllerPoseOverride = h => DesktopRig.HandPoses.TryGetValue(h, out var pp) ? pp : (Pose?)null;
                setPoseOverride = true;
            }
            return true;
        }

        void PutRightController(Vector3 worldPos, Quaternion worldRot)
        {
            DesktopRig.HandPoses[Footlong.Input.XRHand.Right] = new Pose(
                ctrlParent != null ? ctrlParent.InverseTransformPoint(worldPos) : worldPos,
                ctrlParent != null ? Quaternion.Inverse(ctrlParent.rotation) * worldRot : worldRot);
        }

        // the right controller on a grab point, then the grip squeezed: the game's own hover and grab (no ForceGrab call
        // from here; ForceGrab from outside threw on the desktop rig)
        // (hovering at least 90 frames and 1 s before the squeeze; then until the hand holds something, at most 5 s and
        // 60 frames)
        IEnumerator GrabWithRightHand(InteractionHand right, Footlong.Input input, Transform grip)
        {
            input.rightGrip_raw = 0f;
            float t0 = Time.realtimeSinceStartup, squeezedAt = -1f;
            int squeezedFrame = 0;
            for (int i = 0; ; i++)
            {
                float t = Time.realtimeSinceStartup - t0;
                if (squeezedAt < 0f)
                {
                    if (i >= 90 && t >= 1f) { input.rightGrip_raw = 1f; squeezedAt = t; squeezedFrame = i; }
                }
                else if (right.IsHoldingSomething || (i - squeezedFrame >= 60 && t - squeezedAt >= 5f)) break;
                PutRightController(grip.position - (right.transform.position - rightCtrl.position), grip.rotation);
                yield return null;
            }
        }

        static GameObject Spawn(Footlong.Content.ItemDef def, Vector3 pos, Quaternion rot)
        {
            try { return Items.SpawnItem(def, pos, rot); }
            catch (Exception ex) { Log($"compound: spawning {def.name} threw {ex}"); return null; }
        }

        static string Insert(FirearmBase gun, Footlong.Content.ItemDef magDef, Footlong.Content.ItemDef roundDef, Vector3 pos, out GameObject magGo)
        {
            magGo = Spawn(magDef, pos, Quaternion.identity);
            try
            {
                var mag = magGo != null ? magGo.GetComponentInChildren<Magazine>() : null;
                if (mag == null) return "no Magazine on the spawned magazine";
                if (roundDef != null) mag.LoadWithRound(roundDef);
                var well = gun.GetMagazineWell(0);
                if (well == null) return "no magazine well";
                return well.TryInsertMagazine(mag, 1f, skipAudio: true) ? null : "TryInsertMagazine answered false";
            }
            catch (Exception ex) { return "threw " + ex; }
        }

        static Dictionary<Rigidbody, bool> Hold(GameObject root)
        {
            var d = new Dictionary<Rigidbody, bool>();
            if (root != null) foreach (var rb in root.GetComponentsInChildren<Rigidbody>(true)) { d[rb] = rb.isKinematic; rb.isKinematic = true; }
            return d;
        }

        static void Unhold(Dictionary<Rigidbody, bool> d)
        {
            foreach (var kv in d) if (kv.Key != null) kv.Key.isKinematic = kv.Value;
        }

        // what the right hand holds, and what the new and the 0.2.10 lookups find there
        string Held(InteractionHand right, FirearmBase gun, out bool compound, out bool newFinds, out bool oldMisses)
        {
            var held = right.HoldingInteractable;
            var cgo = CompoundObject(held);
            compound = cgo != null && held != null && !held.TryGetComponent(out FirearmBase _);
            var found = RecompPsvr2Triggers.FirearmInHand(right, out string route);
            var old = OldLookup(right);
            newFinds = found == gun;
            oldMisses = old == null;
            return $"the hand holds {(held == null ? "nothing" : $"'{held.name}'")}{(cgo != null ? $" (the compound '{cgo.name}' of {held.compound?.ChildCount() ?? held.Root?.compound?.ChildCount() ?? 0} parts)" : " (no compound)")}; " +
                   $"found {(found != null ? $"'{found.name}' held {route ?? "as the held Interactable itself"}" : "none")}; 0.2.10's lookup finds {(old != null ? $"'{old.name}'" : "none")}";
        }

        void Effect(Recorder rec, out bool ok, out string text)
        {
            var g = RecompPsvr2Triggers.LastRight;
            var latch = default(RecompPsvr2Triggers.Latch);
            var expected = RecompPsvr2Triggers.Choose(g, 0f, ref latch, RecompPsvr2Triggers.Strength(RecompSettings.Current.psvr2TriggerStrength / 100f), Time.unscaledTime);
            var wanted = RecompPsvr2.WantedRight;
            ok = g.held && g.magazine == 2 && wanted.Equals(expected);
            text = $"read: held {g.held}, {MagText(g.magazine)}, {(g.loaded ? "loaded" : "empty")}; wanted [{wanted}], expected [{expected}]; right controller {rec.Last(1)}";
        }

        void Release(Footlong.Input input, InteractionHand right, params GameObject[] objects)
        {
            input.rightGrip_raw = 0f;
            try { if (right.IsHoldingSomething) right.ForceDrop(); } catch (Exception ex) { Log("compound: dropping threw " + ex); }
            foreach (var o in objects) if (o != null) Destroy(o);
        }

        // Real M1911A1s in the right hand, taken with the game's own grab on the desktop rig:
        //   A  picked up without a magazine (read: "magazine well empty"), then its magazine locked in while held: the
        //      game's MagazineWell affix makes the compound and VirtualRigidbody.TransferHolding moves the hand onto it
        //   B  its magazine locked in first (the compound exists), then picked up: the hand takes the compound
        // Both must end with the hand holding the compound, the firearm found through it, 0.2.10's lookup finding none
        // (the control), "magazine in", and its effect wanted for the right trigger.
        IEnumerator Compound(Recorder rec)
        {
            var player = Singleton<Player>.I;
            var right = player != null ? player.GetInteractionHand(Footlong.Input.XRHand.Right) : null;
            var input = Singleton<Footlong.Input>.I;
            Footlong.Content.ItemDef gunDef = null, magDef = null, roundDef = null;
            try { gunDef = FindItem("M1911A1"); magDef = FindItem("M1911A1_7rd_Magazine"); roundDef = FindItem("Round_45ACP_FMJ_M1911"); }
            catch (Exception ex) { Log("compound: the item list threw " + ex); }
            if (right == null || input == null || gunDef == null || magDef == null || !PrepareRightHand())
            {
                Check("compound: set-up (right hand, input, controller, M1911A1 and its magazine)", false,
                    $"right hand {right != null}, input {input != null}, controller {rightCtrl != null}, M1911A1 {gunDef != null}, its magazine {magDef != null}");
                yield break;
            }
            if (right.IsHoldingSomething) { try { right.ForceDrop(); } catch (Exception) { } yield return null; }
            yield return Wait(0.5f);   // the rig settles
            var head = player.Head != null ? player.Head : Camera.main.transform;
            var fwd = Vector3.ProjectOnPlane(head.forward, Vector3.up).normalized;
            if (fwd.sqrMagnitude < 0.5f) fwd = Vector3.forward;
            var pos = head.position + fwd * 0.45f + Vector3.down * 0.35f;

            // ---- A: held first, then the magazine
            var gunGoA = Spawn(gunDef, pos, Quaternion.LookRotation(fwd));
            var gunA = gunGoA != null ? gunGoA.GetComponentInChildren<FirearmBase>() : null;
            GameObject magGoA = null, compoundA = null;
            if (gunA != null && gunA.mainGrip != null)
            {
                var kin = Hold(gunGoA);
                yield return GrabWithRightHand(right, input, gunA.mainGrip.transform);
                Unhold(kin);
                yield return Wait(0.4f);
                yield return Until(() => gunA.mainGrip.MainHoldingHand == right && RecompPsvr2Triggers.LastRight.held && RecompPsvr2Triggers.LastRight.magazine == 1);
                var before = RecompPsvr2Triggers.LastRight;
                bool grabbed = gunA.mainGrip.MainHoldingHand == right;
                Check("compound: a pistol picked up by its main grip, its magazine well empty: the right hand's firearm", grabbed && before.held && before.magazine == 1,
                    $"main grip held by the right hand {grabbed}; the hand holds '{(right.HoldingInteractable != null ? right.HoldingInteractable.name : "nothing")}'; read: held {before.held}, {MagText(before.magazine)}");
                string why = grabbed ? Insert(gunA, magDef, roundDef, pos, out magGoA) : "not held";
                yield return Wait(0.5f);
                string heldA = null, effA = null;
                bool cA = false, nA = false, oA = false, eA = false;
                yield return Until(() =>
                {
                    heldA = Held(right, gunA, out cA, out nA, out oA);
                    Effect(rec, out eA, out effA);
                    return why != null || (cA && nA && oA && eA);
                });
                compoundA = CompoundObject(right.HoldingInteractable);
                if (why != null && why.StartsWith("threw")) Log($"compound A: locking the magazine in while held {why}");
                Check("compound A: magazine locked in while held (TransferHolding): the hand holds the compound, the firearm is found through it, 0.2.10's lookup finds none, its effect is the right trigger's",
                    why == null && cA && nA && oA && eA, $"inserted {(why == null ? "yes" : why.Split('\n')[0])}; {heldA}; {effA}");
            }
            else Check("compound A: the M1911A1 spawned with a main grip", false, gunA == null ? "no firearm" : "no main grip");
            Release(input, right, compoundA, gunGoA, magGoA);
            yield return Wait(0.3f);

            // ---- B: the magazine first, then picked up
            var gunGoB = Spawn(gunDef, pos, Quaternion.LookRotation(fwd));
            var gunB = gunGoB != null ? gunGoB.GetComponentInChildren<FirearmBase>() : null;
            GameObject magGoB = null, compoundB = null;
            if (gunB != null && gunB.mainGrip != null)
            {
                var kinGun = Hold(gunGoB);
                string why = Insert(gunB, magDef, roundDef, pos, out magGoB);
                yield return Wait(0.2f);
                var cgo = gunB.interactable != null ? CompoundObject(gunB.interactable) : null;
                var kin = Hold(cgo != null ? cgo : gunGoB);
                yield return GrabWithRightHand(right, input, gunB.mainGrip.transform);
                Unhold(kin);
                Unhold(kinGun);
                yield return Wait(0.5f);
                string heldB = null, effB = null;
                bool cB = false, nB = false, oB = false, eB = false;
                yield return Until(() =>
                {
                    heldB = Held(right, gunB, out cB, out nB, out oB);
                    Effect(rec, out eB, out effB);
                    return why != null || (cB && nB && oB && eB);
                });
                compoundB = CompoundObject(right.HoldingInteractable) ?? cgo;
                Check("compound B: magazine locked in, then picked up: the hand holds the compound, the firearm is found through it, 0.2.10's lookup finds none, its effect is the right trigger's",
                    why == null && cB && nB && oB && eB, $"inserted {(why == null ? "yes" : why.Split('\n')[0])}; {heldB}; {effB}");
                if (why != null && why.StartsWith("threw")) Log("compound B: locking the magazine in " + why);
            }
            else Check("compound B: the M1911A1 spawned with a main grip", false, gunB == null ? "no firearm" : "no main grip");
            Release(input, right, compoundB, gunGoB, magGoB);
            DesktopRig.HandPoses[Footlong.Input.XRHand.Right] = new Pose(new Vector3(0.22f, 1.0f, 0.3f), Quaternion.identity);
            if (setPoseOverride) { Footlong.Platforms.PCVRPlatform.ControllerPoseOverride = null; setPoseOverride = false; }
            yield return Wait(0.3f);
        }

        VendOSApp vendOS;
        ConfiguRApp conf;

        // the settings menu, brought up the way RecompProbe does (the Vendo's VendOS, its Configure app, the Recomp tab)
        IEnumerator BringUpMenu()
        {
            float t0 = Time.realtimeSinceStartup;
            while (vendOS == null && Time.realtimeSinceStartup - t0 < 20f)
            {
                foreach (var v in FindObjectsByType<VendOSApp>(FindObjectsInactive.Include, FindObjectsSortMode.None))
                    if (v != null && v.gameObject.scene.IsValid() && (vendOS == null || (v.gameObject.activeInHierarchy && !vendOS.gameObject.activeInHierarchy))) vendOS = v;
                if (vendOS == null) yield return null;
            }
            if (vendOS == null) yield break;
            for (var t = vendOS.transform; t != null; t = t.parent) if (!t.gameObject.activeSelf) t.gameObject.SetActive(true);
            if (!vendOS.enabled) vendOS.enabled = true;
            t0 = Time.realtimeSinceStartup;
            while ((vendOS.AllApps.Count == 0 || vendOS.CurrentApp == null) && Time.realtimeSinceStartup - t0 < 10f) yield return null;
            if (vendOS.AllApps.Count == 0)
            {
                try { typeof(VendOSApp).GetMethod("Start", System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic)?.Invoke(vendOS, null); }
                catch (Exception ex) { Log("VendOS.Start threw: " + (ex.InnerException ?? ex).Message); }
                yield return null;
                yield return null;
            }
            if (vendOS.CurrentApp == null && vendOS.AllApps.Count > 0)
            {
                try { vendOS.NavigateHome(); } catch (Exception ex) { Log("NavigateHome threw: " + ex.Message); }
                yield return null;
                yield return null;
            }
            foreach (var a in vendOS.AllApps) if (a is ConfiguRApp c) conf = c;
            if (conf == null) yield break;
            try { vendOS.NavigateAppState(conf, null); }
            catch (Exception ex) { Log("opening Configure threw: " + ex.Message); }
            t0 = Time.realtimeSinceStartup;
            while (!conf.PortInitialized && Time.realtimeSinceStartup - t0 < 30f) yield return null;
            yield return null;
            yield return null;
            yield return null;
        }

        IEnumerator Start()
        {
            float t0 = Time.realtimeSinceStartup;
            while (Camera.main == null && Time.realtimeSinceStartup - t0 < 60f) yield return null;
            // the level itself (the first scene with a camera is the loading scene): the player with gloves on
            t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < 60f)
            {
                var pl = Singleton<Player>.I;
                var rh = pl != null ? pl.GetInteractionHand(Footlong.Input.XRHand.Right) : null;
                if (rh != null && rh.animator != null && rh.animator.WearingGloves != null) break;
                yield return null;
            }
            blockBefore = Pause.BlockPauseUnpause;
            holdPause = true;
            yield return Wait(4f);
            yield return BringUpMenu();
            Log($"menu: VendOS {(vendOS != null)}, Configure app {(conf != null)}, Recomp pages {RecompPage.Pages.Count}");

            // ---- absent
            Check("absent: nothing connected without a headset", !RecompPsvr2.Available, RecompPsvr2.Status);
            bool anyTab = false;
            foreach (var p in RecompPage.Pages) if (p.Key == RecompPage.Psvr2Key) anyTab = true;
            Check("absent: no PSVR2 tab", !anyTab, $"{RecompPage.Pages.Count} Recomp pages");

            // ---- command
            var cmd = new byte[RecompPsvr2.CommandBytes];
            for (int i = 0; i < cmd.Length; i++) cmd[i] = 0xEE;
            RecompPsvr2.Effect.Weapon(5, 7, 6).Encode(cmd);
            bool rest = true;
            for (int i = 0; i < cmd.Length; i++) if (i != 0 && i != 8 && i != 9 && i != 10 && cmd[i] != 0) rest = false;
            Check("command: weapon 5-7 strength 6", cmd[0] == 2 && cmd[8] == 5 && cmd[9] == 7 && cmd[10] == 6 && rest, $"mode {cmd[0]}, parameters {cmd[8]} {cmd[9]} {cmd[10]} {cmd[11]}, other bytes zero {rest}, {cmd.Length} bytes");
            var w = RecompPsvr2.Effect.Weapon(0, 9, 20);
            Check("command: weapon stays inside the motor's limits", w.a == 2 && w.b == 8 && w.c == 8, w.ToString());
            Check("command: strength 0 is off", RecompPsvr2.Effect.Weapon(3, 6, 0).mode == 0 && RecompPsvr2.Effect.Feedback(1, 0).mode == 0, "weapon and feedback");
            Check("command: break positions", RecompPsvr2Triggers.BreakZone(1f) == 8 && RecompPsvr2Triggers.BreakZone(0.9f) == 8 && RecompPsvr2Triggers.BreakZone(0.6f) == 5 && RecompPsvr2Triggers.BreakZone(0.1f) == 3,
                $"1.0 -> {RecompPsvr2Triggers.BreakZone(1f)}, 0.9 -> {RecompPsvr2Triggers.BreakZone(0.9f)}, 0.6 -> {RecompPsvr2Triggers.BreakZone(0.6f)}, 0.1 -> {RecompPsvr2Triggers.BreakZone(0.1f)}");

            // ---- model
            var semi = new RecompPsvr2Triggers.Gun { held = true, live = true, breakRaw = 0.7f, resetRaw = 0.3f };
            var latch = default(RecompPsvr2Triggers.Latch);
            var e1 = RecompPsvr2Triggers.Choose(semi, 0.2f, ref latch, 6, 0f);
            var e2 = RecompPsvr2Triggers.Choose(semi, 0.75f, ref latch, 6, 0.1f);
            var e3 = RecompPsvr2Triggers.Choose(semi, 0.5f, ref latch, 6, 0.2f);
            var e4 = RecompPsvr2Triggers.Choose(semi, 0.25f, ref latch, 6, 0.3f);
            var e5 = RecompPsvr2Triggers.Choose(semi, 0.1f, ref latch, 6, 0.3f + RecompPsvr2Triggers.TickSeconds + 0.01f);
            Check("model: semi-automatic pull", e1.mode == 2 && e1.b == 6 && e1.a == 4 && e1.c == 6 && e2.mode == 0 && e3.mode == 0 && e4.mode == 3 && e5.Equals(e1),
                $"ready [{e1}]; past the break [{e2}]; easing off, above the reset [{e3}]; at the reset [{e4}]; after it [{e5}]");
            latch = default;
            var blocked = semi; blocked.blocked = true;
            var dead = semi; dead.live = false;
            var da = semi; da.doubleAction = true;
            var eb = RecompPsvr2Triggers.Choose(blocked, 0.1f, ref latch, 8, 0f);
            var ed = RecompPsvr2Triggers.Choose(dead, 0.9f, ref latch, 8, 0f);
            bool deadLatched = latch.broke;
            var eda = RecompPsvr2Triggers.Choose(da, 0.1f, ref latch, 8, 0f);
            var none = RecompPsvr2Triggers.Choose(default, 0.9f, ref latch, 8, 0f);
            Check("model: blocked, uncocked, double action, no firearm", eb.mode == 1 && eb.b == 8 && ed.mode == 0 && !deadLatched && eda.mode == 5 && eda.b == 6 && eda.d == 8 && none.mode == 0,
                $"blocked [{eb}]; uncocked [{ed}]; double action [{eda}]; empty hand [{none}]");
            latch = default;
            var auto = semi; auto.automatic = true;
            RecompPsvr2Triggers.Choose(auto, 0.8f, ref latch, 5, 1f);
            latch.lastShot = 1.0f; latch.shotInterval = 0.1f;   // 600 rounds a minute
            var ea = RecompPsvr2Triggers.Choose(auto, 0.8f, ref latch, 5, 1.05f);
            var eaLater = RecompPsvr2Triggers.Choose(auto, 0.8f, ref latch, 5, 1.6f);
            Check("model: automatic fire buzzes at the rate of fire, and stops with it", ea.mode == 3 && ea.c == 10 && ea.b == 5 && eaLater.mode == 0, $"firing [{ea}]; held after the last shot [{eaLater}]");

            // ---- firearms in the scene
            var guns = FindObjectsByType<FirearmBase>(FindObjectsInactive.Include, FindObjectsSortMode.None);
            int read = 0, odd = 0;
            string sample = "";
            foreach (var f in guns)
            {
                if (!RecompPsvr2Triggers.Read(f, out var g)) continue;
                read++;
                if (!(g.breakRaw > g.resetRaw) || g.breakRaw <= 0f || g.breakRaw > 1f) odd++;
                if (read <= 14) sample += $"{f.GetType().Name} '{f.name}' break {g.breakRaw:F2} (position {RecompPsvr2Triggers.BreakZone(g.breakRaw)}) reset {g.resetRaw:F2}{(g.doubleAction ? " DA" : "")}{(g.blocked ? " blocked" : "")}{(g.live ? "" : " uncocked")}; ";
            }
            if (guns.Length == 0) Log("firearms: GAP (no firearm in this scene)");
            else Check("firearms: break and reset read from the game's data", read > 0 && odd == 0, $"{read} of {guns.Length} read, {odd} with a reset at or past the break: {sample}");

            // ---- driver (stand-in)
            var s = RecompSettings.Current;
            bool t0On = s.psvr2Triggers, r0On = s.psvr2Rumble;
            float t0Strength = s.psvr2TriggerStrength, r0Strength = s.psvr2RumbleStrength;
            s.psvr2Triggers = true; s.psvr2Rumble = true; s.psvr2TriggerStrength = 100f; s.psvr2RumbleStrength = 100f;
            var rec = new Recorder();
            RecompPsvr2.TestBackend = rec;
            float raw = 0f;
            RecompPsvr2Triggers.Gun? rightGun = semi;
            RecompPsvr2Triggers.TestGun = h => h == Footlong.Input.XRHand.Right ? rightGun : new RecompPsvr2Triggers.Gun?(default(RecompPsvr2Triggers.Gun));
            RecompPsvr2Triggers.TestRaw = h => h == Footlong.Input.XRHand.Right ? raw : 0f;
            RecompPsvr2.Restart();
            // connected, and the tab added to the menu (when there is one)
            yield return Until(() => RecompPsvr2.Available && (!HasPage(RecompPage.Key) || HasPage(RecompPage.Psvr2Key)), 15f);
            Check("driver: connected", RecompPsvr2.Available, RecompPsvr2.Status);
            bool anyMenu = false, tab = false;
            foreach (var p in RecompPage.Pages) { if (p.Key == RecompPage.Key) anyMenu = true; if (p.Key == RecompPage.Psvr2Key) tab = true; }
            if (!anyMenu) Log("driver: tab: GAP (no settings menu in this scene)");
            else
            {
                RecompPage.Page page = null;
                foreach (var p in RecompPage.Pages) if (p.Key == RecompPage.Psvr2Key) page = p;
                string rows = "";
                if (page != null) foreach (var kv in page.Rows) rows += kv.Key + "; ";
                bool order = page != null && page.Rows.Count == RecompPage.Psvr2RowOrder.Length;
                if (order) for (int i = 0; i < page.Rows.Count; i++) if (page.Rows[i].Key != RecompPage.Psvr2RowOrder[i] || page.Rows[i].Value == null) order = false;
                Check("driver: the experimental tab appears in the open menu with its four rows", tab && order, $"'{RecompPage.Psvr2Title}': {rows}");
                string opened = "not tried";
                if (page != null && vendOS != null && conf != null)
                {
                    try { vendOS.NavigateAppState(conf, new ConfiguRApp.SettingsAppState(RecompPage.Psvr2Key)); opened = "opened"; }
                    catch (Exception ex) { opened = "threw " + ex.Message; }
                }
                int shown = 0;
                yield return Until(() =>
                {
                    shown = 0;
                    if (page != null) foreach (var kv in page.Rows) if (kv.Value != null && kv.Value.gameObject.activeInHierarchy) shown++;
                    return opened != "opened" || page == null || shown == page.Rows.Count;
                });
                Check("driver: the tab opens and shows its rows", opened == "opened" && page != null && shown == page.Rows.Count, $"{opened}; {shown} rows visible");
            }
            // Each step below waits for the state it checks (at most Limit seconds of real time), not a fixed time.
            yield return Until(() => rec.Last(1) == "2/4/6/8/0");
            string ready = rec.Last(1), leftReady = rec.Last(0);
            Check("driver: ready firearm in the right hand", ready == "2/4/6/8/0" && leftReady == "0/0/0/0/0", $"right {ready} (weapon 4-6 strength 8), left {leftReady}");
            s.psvr2TriggerStrength = 50f;
            RecompSettings.NotifyChanged(saveNow: false);
            yield return Until(() => rec.Last(1) == "2/4/6/4/0");
            Check("driver: strength follows the setting", rec.Last(1) == "2/4/6/4/0", $"at 50%: {rec.Last(1)}");
            raw = 0.9f;
            yield return Until(() => rec.Last(1) == "0/0/0/0/0");
            string broke = rec.Last(1);
            raw = 0f;
            yield return Until(() => rec.Logged("R:3/0/4/80/0") && rec.Last(1) == "2/4/6/4/0");
            string again = rec.Last(1);
            bool ticked = rec.Logged("R:3/0/4/80/0");
            Check("driver: break, reset tick, ready again", broke == "0/0/0/0/0" && ticked && again == "2/4/6/4/0", $"past the break {broke}; tick sent {ticked}; released {again}");

            // ---- loading (strength 50%: 4). The pistol as psvr2_log.txt showed the G17: break 0.91 (position 8), reset 0.19
            // A firearm taken into the hand gets its effect, then the same effect sent again 0.15 s later ("picked up" or
            // the changes); that send again is waited for before the controller loses the effect, so the one that puts it
            // back is the loading's own. Which send again put it back is told by its reason: a change of the firearm
            // ("after: ...") or the safety net every 2 s ("held unchanged ...").
            var pistol = new RecompPsvr2Triggers.Gun { held = true, live = true, breakRaw = 0.91f, resetRaw = 0.19f, magazine = 1 };
            int sends = rec.AgainCount(1);
            rightGun = pistol;
            yield return Until(() => rec.Applied(1) == "2/6/8/4/0" && rec.AgainCount(1) > sends);
            string pistolEmpty = rec.Applied(1);
            int dropAt = rec.AgainCount(1);
            rec.Drop(1);
            var pistolLoaded = pistol; pistolLoaded.magazine = 2; pistolLoaded.loaded = true;   // magazine in, a round chambered
            rightGun = pistolLoaded;
            yield return Until(() => rec.Applied(1) == "2/6/8/4/0");
            string by = rec.AgainWhy(1, dropAt);
            Check("loading: pistol, magazine in and a round chambered: the wall is back on the trigger", pistolEmpty == "2/6/8/4/0" && rec.Applied(1) == "2/6/8/4/0" && by != null && by.Contains("magazine in"),
                $"without a magazine {pistolEmpty}; lost on the controller while loading, then {rec.Applied(1)} (weapon 6-8 strength 4 wanted); sent again {rec.AgainCount(1)} time(s), put back by '{by ?? "none"}'");

            // the derringer as the log showed it: double action, break 0.90, reset 0.10; the breech closed on its cartridges
            var derringer = new RecompPsvr2Triggers.Gun { held = true, live = true, doubleAction = true, breakRaw = 0.9f, resetRaw = 0.1f, actionOpen = true };
            sends = rec.AgainCount(1);
            rightGun = derringer;
            yield return Until(() => rec.Applied(1) == "5/1/8/1/4" && rec.AgainCount(1) > sends);
            string derringerOpen = rec.Applied(1);
            dropAt = rec.AgainCount(1);
            rec.Drop(1);
            var derringerClosed = derringer; derringerClosed.actionOpen = false; derringerClosed.loaded = true;
            rightGun = derringerClosed;
            yield return Until(() => rec.Applied(1) == "5/1/8/1/4");
            by = rec.AgainWhy(1, dropAt);
            Check("loading: derringer, breech closed and loaded: the double-action pull is back on the trigger", derringerOpen == "5/1/8/1/4" && rec.Applied(1) == "5/1/8/1/4" && by != null && by.Contains("action closed"),
                $"breech open {derringerOpen}; lost on the controller while closing it, then {rec.Applied(1)} (slope 1-8 strength 1-4 wanted), put back by '{by ?? "none"}'");

            // not sent again while the finger is in the wall (sending it again there would reset the wall's break)
            rightGun = pistolLoaded;
            raw = 0.65f;
            yield return Until(() => rec.Last(1) == "2/6/8/4/0");
            yield return Quiet(0.6f, 10);
            int againBefore = rec.AgainCount(1);
            rec.Drop(1);
            var pistolFired = pistolLoaded; pistolFired.loaded = false;
            rightGun = pistolFired;
            yield return Quiet(0.6f, 10);   // well past the 0.15 s after the change, with the game's tick run on it
            string inWall = rec.Applied(1);
            int againInWall = rec.AgainCount(1) - againBefore;
            dropAt = rec.AgainCount(1);
            raw = 0f;
            yield return Until(() => rec.Applied(1) == "2/6/8/4/0");
            by = rec.AgainWhy(1, dropAt);
            Check("loading: not sent again inside the wall, sent once the trigger is back", inWall == "0/0/0/0/0" && againInWall == 0 && rec.Applied(1) == "2/6/8/4/0" && by != null && by.StartsWith("after:"),
                $"trigger at 0.65 (wall 0.6-0.8): {inWall}, sent again {againInWall} time(s); released: {rec.Applied(1)}, put back by '{by ?? "none"}'");

            // held unchanged: sent again every few seconds
            sends = rec.AgainCount(1);
            rightGun = pistolLoaded;
            yield return Until(() => rec.AgainCount(1) > sends);   // the send again after "loaded"
            dropAt = rec.AgainCount(1);
            rec.Drop(1);
            float lostAt = Time.realtimeSinceStartup;
            yield return Until(() => rec.Applied(1) == "2/6/8/4/0", RecompPsvr2Triggers.AgainEvery + 5f);
            float backAfter = Time.realtimeSinceStartup - lostAt;
            by = rec.AgainWhy(1, dropAt);
            Check("loading: an unchanged firearm in the hand gets its effect again within a few seconds", rec.Applied(1) == "2/6/8/4/0" && by != null && by.StartsWith("held unchanged"),
                $"lost on the controller with nothing changing in the game, then {rec.Applied(1)} after {backAfter:F1} s, put back by '{by ?? "none"}'");

            // ---- compound: the right hand's firearm read from the game (TestGun answers null for it)
            rightGun = null;
            raw = 0f;
            yield return Compound(rec);
            rightGun = semi;
            yield return Wait(0.3f);

            // the pulse is looked for every frame while it lasts (0.12 s for a shot at full strength)
            int on0 = rec.RumbleOn, during = 0;
            RecompPsvr2Triggers.TestShots++;
            yield return Until(() => (during = RecompPsvr2.WantedRumbleHz) != 0);
            yield return Until(() => rec.RumbleOn > on0 && rec.Rumble == 0 && RecompPsvr2.WantedRumbleHz == 0);
            yield return Quiet(0.3f, 10);
            Check("driver: a shot pulses the headset motor", during == 20 && rec.RumbleOn == on0 + 1 && rec.Rumble == 0, $"wanted {during} Hz during the pulse; motor switched on {rec.RumbleOn - on0} time(s); now {rec.Rumble}");
            on0 = rec.RumbleOn;
            during = 0;
            RecompPsvr2Triggers.TestDamage(10f);
            yield return Until(() => (during = RecompPsvr2.WantedRumbleHz) != 0);
            yield return Until(() => rec.RumbleOn > on0 && rec.Rumble == 0 && RecompPsvr2.WantedRumbleHz == 0);
            yield return Quiet(0.3f, 10);
            Check("driver: a hit pulses the headset motor", during == 12 && rec.RumbleOn == on0 + 1 && rec.Rumble == 0, $"wanted {during} Hz; switched on {rec.RumbleOn - on0} time(s); now {rec.Rumble}");

            s.psvr2Rumble = false;
            RecompSettings.NotifyChanged(saveNow: false);
            on0 = rec.RumbleOn;
            RecompPsvr2Triggers.TestShots++;
            yield return Quiet(0.6f, 10);
            Check("driver: Headset Vibration off", rec.RumbleOn == on0, $"switched on {rec.RumbleOn - on0} time(s)");
            s.psvr2Triggers = false;
            RecompSettings.NotifyChanged(saveNow: false);
            yield return Until(() => rec.Last(1) == "0/0/0/0/0" && rec.Last(0) == "0/0/0/0/0");
            Check("driver: Adaptive Triggers off", rec.Last(1) == "0/0/0/0/0" && rec.Last(0) == "0/0/0/0/0", $"right {rec.Last(1)}, left {rec.Last(0)}");

            // back as found
            RecompPsvr2Triggers.TestGun = null;
            RecompPsvr2Triggers.TestRaw = null;
            RecompPsvr2.TestBackend = null;
            RecompPsvr2.Restart();
            yield return Until(() => { lock (rec.gate) return rec.closed >= 1; }, 5f);
            int closed;
            lock (rec.gate) closed = rec.closed;
            Check("driver: released on closing", closed >= 1, $"closed {closed} time(s)");
            s.psvr2Triggers = t0On; s.psvr2Rumble = r0On; s.psvr2TriggerStrength = t0Strength; s.psvr2RumbleStrength = r0Strength;
            RecompSettings.NotifyChanged(saveNow: false);
            holdPause = false;
            try { Pause.BlockPauseUnpause = blockBefore; } catch (Exception) { }
            Log($"{passed} passed, {failed} failed");
        }

        static bool HasPage(string key)
        {
            foreach (var p in RecompPage.Pages) if (p.Key == key) return true;
            return false;
        }
    }
}
