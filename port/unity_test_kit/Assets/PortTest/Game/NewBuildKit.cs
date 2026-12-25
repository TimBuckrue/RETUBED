using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using Footlong;
using Footlong.Content;
using Footlong.FirearmModules;
using Footlong.Serialization;
using UnityEngine;

namespace PortTest
{
    // The kit of the probes for a new game build (NewBuildProbe). What it guarantees, learned over the v200609 move;
    // the rules marked (code) are enforced here or by recomp/tests/test_probe_kit_rules.py, the rest by review:
    //   1. Firearms are readied as the game's own ItemConfigSpawner readies a configured one (SpawnLoaded): internal
    //      magazines and tubes by RoundContainerUtil, a separate magazine its well takes, safety off, hammer cocked,
    //      a break action latched by the hinge of its own breech type only (Latch: the modules a breech type does not use
    //      are not set up and throw). Hand steps are kept for the mechanisms an update changes, each named.
    //   2. Each chamber gets a round of its own (LoadEachChamber; code: LoadAllChambers is banned in kit probes): the
    //      game's LoadAllChambers puts ONE RoundData in every chamber, so the first shot marks them all spent.
    //   3. A breach loader's hammers are cocked from rest (RecockFromRest): the game fires a falling hammer only from
    //      its tracked drop height, which rises only when the hammer moves up.
    //   4. No CyclicBolt.SetPosDirect as a rack (code: banned): it only writes the position, so the carrier and
    //      chambering events, which fire when the bolt crosses their positions in its own update, never happen.
    //   5. A button press goes to the hand the interaction reads: the hand holding its grab point, accepted by its own
    //      handedness rule (CheckInput); PressBoltCatch tries each catch and says which hand each takes.
    //   6. Teardown is leaves first and never reads a root after a destroy (DestroyCompound, DestroyGunLeavesFirst,
    //      DestroyAllLeavesFirst): the game destroys an emptied compound root by itself, and destroying an object while
    //      two or more affixed items live on leaves a destroyed entry behind (the Quest game's own gap).
    //   7. The pause is held off for the whole run with every unpause logged (code: ProbePauseHold, ensured in Awake;
    //      kit probes do not touch Pause themselves).
    //   8. Every part of a probe runs Guarded: an exception fails that part with its first stack frames (the probe's
    //      own first) and the next part runs; nested steps run on the kit's own stack (code: kit probes do not call
    //      StartCoroutine or define Start).
    //   9. The summary line "[PortTest] <tag>: N passed, M failed" is always written (code), at the latest 20 s before
    //      the -porttest-auto time counted from the program's start, with a failed "time" check saying where it stopped.
    //  10. A step that falls back on a direct call says FALLBACK and the step it replaced fails (Fallback, code).
    //  11. A missing type or member fails loudly (Get, Set, Call throw; direct references are checked by the compiler).
    //  12. Subjects of a new build come from the new build's item list (NewItems, -porttest-new-items, written by
    //      recomp/dev/new_content.py), with fixed controls of older items through the same steps.
    // Nothing here is game code: it only calls the game's public members and reads its fields by name.
    public abstract class NewBuildProbe : MonoBehaviour
    {
        public const BindingFlags Any = BindingFlags.Instance | BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic;
        protected abstract string Tag { get; }
        protected int passed, failed;

        protected static bool HasArg(string a) => Array.IndexOf(Environment.GetCommandLineArgs(), a) >= 0;

        protected static T Install<T>(string flag) where T : NewBuildProbe
        {
            if (!HasArg(flag)) return null;
            var go = new GameObject("PortTest." + typeof(T).Name);
            DontDestroyOnLoad(go);
            return go.AddComponent<T>();
        }

        protected void Log(string s) => Debug.Log($"[PortTest] {Tag}: {s}");

        protected bool Check(string name, bool ok, string detail)
        {
            if (ok) passed++; else failed++;
            Log($"{name}: {(ok ? "PASS" : "FAIL")} ({detail})");
            return ok;
        }

        protected void Summary() => Log($"{passed} passed, {failed} failed");

        // rule 10: a step replaced by a direct call fails, and the log names the direct call that let the rest run
        protected void Fallback(string step, string detail, string directCall)
        {
            Check(step, false, detail);
            Log($"INFO {step}: FALLBACK {directCall}");
        }

        // a part of the run whose exception is its own failed check (Guarded): the runner unwinds to it and goes on
        protected sealed class GuardedPart
        {
            public string label; public IEnumerator part;
        }

        protected static GuardedPart Guarded(string label, IEnumerator part) => new GuardedPart { label = label, part = part };

        // the time the player gives the run (-porttest-auto, seconds, from selftest.py); the summary line comes 20 s
        // before it at the latest, with a failed check saying where the time ran out
        static float Deadline()
        {
            var a = Environment.GetCommandLineArgs();
            int i = Array.IndexOf(a, "-porttest-auto");
            return i >= 0 && i + 1 < a.Length && float.TryParse(a[i + 1], System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out var s) && s > 30f
                ? s - 20f : float.MaxValue;
        }

        // The run is stepped here, nested IEnumerators included (one stack, not Unity's nested coroutines), so an
        // exception anywhere is caught: inside a Guarded part it fails that part and the run goes on; elsewhere it fails
        // the run. The summary line is always written, also when the time runs out.
        IEnumerator Start()
        {
            float t0 = Time.realtimeSinceStartup, limit = Deadline();
            var stack = new List<object>();   // IEnumerator or GuardedPart markers
            try { stack.Add(Run()); } catch (Exception e) { Check("set-up", false, "threw " + Ex(e)); }
            string where = "start";
            while (stack.Count > 0)
            {
                // measured from the program's start, as the player's own -porttest-auto time is (so the line comes first)
                if (Time.realtimeSinceStartup > limit) { Check("time", false, $"the run's time ran out in '{where}' ({Time.realtimeSinceStartup - t0:F0} s into the probe)"); break; }
                var top = stack[stack.Count - 1];
                if (top is GuardedPart gpDone) { stack.RemoveAt(stack.Count - 1); continue; }
                var it = (IEnumerator)top;
                object cur = null; bool more; Exception ex = null;
                try { more = it.MoveNext(); if (more) cur = it.Current; }
                catch (Exception e) { more = false; ex = e; }
                if (ex != null)
                {
                    int g = stack.FindLastIndex(o => o is GuardedPart);
                    if (g < 0) { Check("run", false, "the probe threw " + ExWhere(ex)); break; }
                    var gp = (GuardedPart)stack[g];
                    Check($"{gp.label}: ran to its end", false, "the probe threw " + ExWhere(ex));
                    stack.RemoveRange(g, stack.Count - g);
                    try { ReleaseInputs(); } catch (Exception) { }
                    continue;
                }
                if (!more) { stack.RemoveAt(stack.Count - 1); continue; }
                if (cur is GuardedPart part) { where = part.label; stack.Add(part); stack.Add(part.part); continue; }
                if (cur is IEnumerator nested) { stack.Add(nested); continue; }
                yield return cur;
            }
            try { Cleanup(); } catch (Exception e) { Log("INFO cleanup threw " + Ex(e)); }
            Summary();
        }

        // the pause is held off by ProbePauseHold (one hold for every automated probe run, every unpause logged); a kit
        // probe makes sure it is on even when started by hand
        void Awake() { ProbePauseHold.Ensure(); }

        protected abstract IEnumerator Run();
        protected virtual void Cleanup() { ReleaseInputs(); UnhookHammers(); }

        // ---------------------------------------------------------------- small helpers

        // the exception with the first frames of its stack (the probe's own frames first), so a probe fault names its line
        public static string ExWhere(Exception e)
        {
            while (e is TargetInvocationException && e.InnerException != null) e = e.InnerException;
            var frames = (e.StackTrace ?? "").Split('\n').Select(l => l.Trim()).Where(l => l.Length > 0).ToList();
            var mine = frames.Where(l => l.Contains("PortTest")).Take(3).ToList();
            var first = frames.Take(2).ToList();
            return e.GetType().Name + ": " + e.Message + " @ " + string.Join(" <- ", first.Concat(mine.Where(m => !first.Contains(m))));
        }

        public static string Ex(Exception e)
        {
            while (e is TargetInvocationException && e.InnerException != null) e = e.InnerException;
            return e.GetType().Name + ": " + e.Message;
        }

        // a field or property by name up the type chain; throws MissingMemberException (a failed check) when absent
        public static object Get(object o, string name)
        {
            if (o == null) throw new NullReferenceException("reading " + name + " of null");
            for (var t = o.GetType(); t != null; t = t.BaseType)
            {
                var f = t.GetField(name, Any | BindingFlags.DeclaredOnly);
                if (f != null) return f.GetValue(o);
                var p = t.GetProperty(name, Any | BindingFlags.DeclaredOnly);
                if (p != null && p.GetIndexParameters().Length == 0) return p.GetValue(o);
            }
            throw new MissingMemberException(o.GetType().Name, name);
        }

        public static T Get<T>(object o, string name) => (T)Get(o, name);

        public static void Set(object o, string name, object v)
        {
            for (var t = o.GetType(); t != null; t = t.BaseType)
            {
                var f = t.GetField(name, Any | BindingFlags.DeclaredOnly);
                if (f != null) { f.SetValue(o, v); return; }
            }
            throw new MissingMemberException(o.GetType().Name, name);
        }

        public static object Call(object o, string name, params object[] args)
        {
            for (var t = o.GetType(); t != null; t = t.BaseType)
                foreach (var m in t.GetMethods(Any | BindingFlags.DeclaredOnly))
                    if (m.Name == name && m.GetParameters().Length == args.Length) return m.Invoke(o, args);
            throw new MissingMethodException(o.GetType().Name, name);
        }

        protected static ItemDef FindItem(string name)
        {
            foreach (var d in ContentLoadManager.GetAssetsOfType<ItemDef>())
                if (d != null && d.name == name) return d;
            return null;
        }

        protected static IEnumerator Wait(float s)
        {
            float t = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t < s) yield return null;
        }

        protected static IEnumerator Steps(int n) { for (int i = 0; i < n; i++) yield return new WaitForFixedUpdate(); }

        protected IEnumerator WaitForGame(float limit = 120f)
        {
            float t0 = Time.realtimeSinceStartup;
            while ((Singleton<Player>.I == null || Singleton<Footlong.Input>.I == null || Singleton<EventTracker>.I == null || FindItem("M1911A1") == null)
                   && Time.realtimeSinceStartup - t0 < limit) yield return null;
            yield return Wait(3f);
        }

        protected Player player => Singleton<Player>.I;
        protected Footlong.Input input => Singleton<Footlong.Input>.I;

        // in front of the player, at chest height
        protected Vector3 Front(float dist = 0.45f, float down = 0.35f)
        {
            var head = player.Head != null ? player.Head : player.transform;
            var fwd = Vector3.ProjectOnPlane(head.forward, Vector3.up).normalized;
            if (fwd.sqrMagnitude < 0.5f) fwd = Vector3.forward;
            return head.position + fwd * dist + Vector3.down * down;
        }

        protected Vector3 Forward
        {
            get
            {
                var head = player.Head != null ? player.Head : player.transform;
                var fwd = Vector3.ProjectOnPlane(head.forward, Vector3.up).normalized;
                return fwd.sqrMagnitude < 0.5f ? Vector3.forward : fwd;
            }
        }

        // ---------------------------------------------------------------- hands on the desktop rig

        Transform rightCtrl, leftCtrl, ctrlParentR, ctrlParentL;
        bool setPoseOverride;

        protected InteractionHand Right => player.GetInteractionHand(Footlong.Input.XRHand.Right);
        protected InteractionHand Left => player.GetInteractionHand(Footlong.Input.XRHand.Left);

        protected bool PrepareHands()
        {
            if (rightCtrl != null && leftCtrl != null) return true;
            DesktopRig.Apply(player);
            var driver = FindFirstObjectByType<HandTrackingDriver>();
            if (driver == null) return false;
            rightCtrl = Get(driver, "rightController") as Transform;
            leftCtrl = Get(driver, "leftController") as Transform;
            if (rightCtrl == null || leftCtrl == null) return false;
            ctrlParentR = rightCtrl.parent; ctrlParentL = leftCtrl.parent;
            if (Footlong.Platforms.PCVRPlatform.ControllerPoseOverride == null)
            {
                Footlong.Platforms.PCVRPlatform.ControllerPoseOverride = h => DesktopRig.HandPoses.TryGetValue(h, out var pp) ? pp : (Pose?)null;
                setPoseOverride = true;
            }
            return true;
        }

        protected Transform Ctrl(Footlong.Input.XRHand h) => h == Footlong.Input.XRHand.Right ? rightCtrl : leftCtrl;

        protected void PutController(Footlong.Input.XRHand h, Vector3 worldPos, Quaternion worldRot)
        {
            var parent = h == Footlong.Input.XRHand.Right ? ctrlParentR : ctrlParentL;
            DesktopRig.HandPoses[h] = new Pose(
                parent != null ? parent.InverseTransformPoint(worldPos) : worldPos,
                parent != null ? Quaternion.Inverse(parent.rotation) * worldRot : worldRot);
        }

        protected void SetGrip(Footlong.Input.XRHand h, float v)
        {
            if (h == Footlong.Input.XRHand.Right) input.rightGrip_raw = v; else input.leftGrip_raw = v;
        }

        protected void SetTrigger(Footlong.Input.XRHand h, float v)
        {
            if (h == Footlong.Input.XRHand.Right) input.rightTrigger_raw = v; else input.leftTrigger_raw = v;
        }

        protected void SetSecondary(Footlong.Input.XRHand h, bool v)
        {
            if (h == Footlong.Input.XRHand.Right) input.rightSecondaryButton_raw = v; else input.leftSecondaryButton_raw = v;
        }

        protected void SetPrimary(Footlong.Input.XRHand h, bool v)
        {
            if (h == Footlong.Input.XRHand.Right) input.rightPrimaryButton_raw = v; else input.leftPrimaryButton_raw = v;
        }

        protected void ReleaseInputs()
        {
            var i = input;
            if (i == null) return;
            i.rightGrip_raw = 0f; i.leftGrip_raw = 0f; i.rightTrigger_raw = 0f; i.leftTrigger_raw = 0f;
            i.rightSecondaryButton_raw = false; i.leftSecondaryButton_raw = false;
            i.rightPrimaryButton_raw = false; i.leftPrimaryButton_raw = false;
        }

        // the controller kept on a grab point; grip pressed at frame 90; ends once the hand holds something
        protected IEnumerator Grab(Footlong.Input.XRHand h, Transform grip)
        {
            var hand = player.GetInteractionHand(h);
            var ctrl = Ctrl(h);
            SetGrip(h, 0f);
            for (int i = 0; i < 150; i++)
            {
                if (i == 90) SetGrip(h, 1f);
                if (i > 90 && hand.IsHoldingSomething) break;
                PutController(h, grip.position - (hand.transform.position - ctrl.position), grip.rotation);
                yield return null;
            }
        }

        // the controller moved by a world offset over a time, the hand's grip kept
        protected IEnumerator MoveController(Footlong.Input.XRHand h, Vector3 offset, float seconds)
        {
            var ctrl = Ctrl(h);
            Vector3 from = ctrl.position; Quaternion rot = ctrl.rotation;
            float t0 = Time.realtimeSinceStartup;
            while (true)
            {
                float k = Mathf.Clamp01((Time.realtimeSinceStartup - t0) / Mathf.Max(0.01f, seconds));
                PutController(h, from + offset * k, rot);
                yield return null;
                if (k >= 1f) break;
            }
            yield return null;
        }

        protected void Drop(Footlong.Input.XRHand h)
        {
            SetGrip(h, 0f);
            var hand = player.GetInteractionHand(h);
            try { if (hand != null && hand.IsHoldingSomething) hand.ForceDrop(); } catch (Exception e) { Log("INFO ForceDrop threw " + Ex(e)); }
        }

        protected void DropAll() { Drop(Footlong.Input.XRHand.Left); Drop(Footlong.Input.XRHand.Right); ReleaseInputs(); }

        protected void DestroyItem(GameObject go)
        {
            if (go == null) return;
            var root = go.transform.root.gameObject;
            if (root.GetComponentInChildren<Player>() == null) Destroy(root);
            else Destroy(go);
        }

        // ---------------------------------------------------------------- firearms

        protected sealed class Gun
        {
            public string name;
            public ItemDef def, magDef, roundDef;
            public GameObject go, magGo;
            public FirearmBase fa;
            public string loadNote = "";
        }

        // the firearm, loaded as the game's own spawners load an item (RoundContainerUtil: internal magazines and
        // tubes), a separate magazine of its default round inserted, the chambers loaded, and (ready) readied as the
        // game's ItemConfigSpawner readies a configured firearm: safety off, hammer cocked, a break action latched
        protected Gun SpawnLoaded(string gunName, string magName, Vector3 pos, bool chamber = true, int magRounds = -1, bool ready = true)
        {
            var g = new Gun { name = gunName, def = FindItem(gunName) };
            if (g.def == null) { g.loadNote = "not in the content"; return g; }
            g.go = Items.SpawnItem(g.def, pos, Quaternion.LookRotation(Forward));
            g.fa = g.go != null ? g.go.GetComponentInChildren<FirearmBase>() : null;
            if (g.fa == null) { g.loadNote = "no FirearmBase on the spawned item"; return g; }
            var notes = new List<string>();
            g.roundDef = DefaultRoundFor(g.def, g.fa);
            bool internalLoaded = RoundContainerUtil.TryLoadRoundContainerWithDefaultRound(g.go, g.def);
            foreach (var m in g.go.GetComponentsInChildren<Magazine>(true))
                if (m.RoundCount() == 0) { if (m.LoadWithDefaultRound(g.def)) internalLoaded = true; }
            notes.Add($"internal containers loaded {internalLoaded}");
            if (magName == AnyMagazine)
            {
                g.magDef = FindMagazineFor(g.fa, g.def);
                magName = g.magDef != null ? g.magDef.name : null;
                notes.Add(g.magDef != null ? $"magazine chosen by its well: {magName}" : "no separate magazine fits its well (an internal magazine, a tube, or none)");
            }
            if (magName != null)
            {
                g.magDef = FindItem(magName);
                if (g.magDef == null) notes.Add($"magazine {magName} NOT in the content");
                else
                {
                    if (g.roundDef == null && g.magDef.TryGetProperty<ItemRoundContainerDef>(out var mp)) g.roundDef = mp.DefaultRound;
                    g.magGo = Items.SpawnItem(g.magDef, pos + Vector3.up * 0.2f, Quaternion.identity);
                    var mag = g.magGo != null ? g.magGo.GetComponentInChildren<Magazine>() : null;
                    if (mag == null) notes.Add("magazine spawned without a Magazine");
                    else
                    {
                        bool loaded = magRounds == 0 || (magRounds > 0 && g.roundDef != null ? mag.LoadWithRound(g.roundDef, magRounds) : mag.LoadWithDefaultRound(g.magDef));
                        var well = g.fa.GetMagazineWell(0);
                        bool inserted = well != null && well.TryInsertMagazine(mag, 1f, skipAudio: true);
                        notes.Add($"magazine {magName}: {mag.RoundCount()} rounds (loaded {loaded}), inserted {inserted}");
                        if (inserted) g.magGo = null;
                    }
                }
            }
            if (chamber && g.roundDef != null) notes.Add($"chambers loaded each with its own round: {LoadEachChamber(g.fa, g.roundDef)}");
            notes.Add($"round {(g.roundDef != null ? g.roundDef.name : "none")}");
            notes.Add($"safety {g.fa.IsSafetyEngaged()}, cocked {g.fa.IsCocked()} as spawned");
            if (ready)
            {
                // ready to fire as the game's own ItemConfigSpawner leaves a configured firearm, and as the existing
                // hapticclips probe readies the firearms it fires every run: safety off, hammer cocked, breech latched
                try
                {
                    g.fa.SetSafetyEngaged(false);
                    // every hammer of a breach loader or revolver (a double gun's second hammer too); a self-loader only
                    // when it is not cocked already (the four self-loaders cycled and fired twice that way in runs 1 and 2)
                    if (g.fa is BreachLoadingFirearm) notes.Add(RecockFromRest(g.fa));
                    else if (!(g.fa is SelfLoadingFirearm) || !g.fa.IsCocked()) g.fa.SetHammerCocked(true);
                    string l = Latch(g.fa); if (l.Length > 0) notes.Add(l);
                }
                catch (Exception e) { notes.Add("readying threw " + Ex(e)); }
                notes.Add($"readied as the game's spawner readies one: safety {g.fa.IsSafetyEngaged()}, cocked {g.fa.IsCocked()}");
            }
            g.loadNote = string.Join(", ", notes);
            return g;
        }

        // A breach loader's hammers cocked as a thumb or the opening action cocks them: each from rest up to its cocked
        // position (Hammer.SetPosition 0, then its CockedPos). The game fires a falling hammer only if it fell from its
        // fire threshold or higher, and it tracks that height (_droppedFromPosNrm) only when the hammer moves UP or the
        // sear holds it during an update. A hammer already standing cocked (from its prefab) that SetHammerCocked leaves
        // where it is keeps a drop height of 0, so its first fall fires nothing: the "first hammer drop without a shot"
        // seen on the Cortari here and on the old build's Coach Gun in hapticclips. Returns each hammer's drop height.
        // (liveOnly: only the hammers whose barrel holds a live round, for a double gun's next barrel; the game's
        // HammerImpact strikes barrel i with hammer i when there are several hammers)
        protected static string RecockFromRest(FirearmBase fa, bool liveOnly = false)
        {
            if (!(fa is BreachLoadingFirearm bl) || bl.hammers == null) return "";
            var parts = new List<string>();
            var barrels = fa.GetBarrels();
            for (int i = 0; i < bl.hammers.Count; i++)
            {
                var h = bl.hammers[i];
                if (liveOnly && bl.hammers.Count > 1)
                {
                    var rd = barrels != null && i < barrels.Length ? barrels[i]?.chamber?.LoadedRound() : null;
                    if (rd == null || rd.fired) { parts.Add($"hammer {i} left (its barrel is spent)"); continue; }
                }
                object before = TryGet(h, "_droppedFromPosNrm");
                h.SetPosition(0f);
                h.SetPosition(h.CockedPos);
                parts.Add($"hammer {i} drop height {before:0.00} -> {TryGet(h, "_droppedFromPosNrm"):0.00} (fires from {TryGet(h, "_thresholdToFire"):0.00})");
            }
            return "hammers cocked from rest: " + string.Join(", ", parts);
        }

        // Every chamber loaded with a round of its own, as a player's hand loads them one by one: the game's
        // FirearmBase.LoadAllChambers (and Revolver's), which ItemConfigSpawner calls with ONE new RoundData, puts that
        // same RoundData object in every chamber (RoundHolder.TryLoadRound keeps the reference), so the first shot
        // marks all of them spent. Returns how many chambers took a round.
        protected static int LoadEachChamber(FirearmBase fa, ItemDef round)
        {
            var chambers = new List<Chamber>();
            if (fa is Revolver rev) chambers.AddRange(rev.Cylinder.chambers);
            else foreach (var b in fa.GetBarrels() ?? new Barrel[0]) if (b?.chamber != null) chambers.Add(b.chamber);
            int n = 0;
            foreach (var ch in chambers)
            {
                if (ch == null || ch.LoadedRound() != null) continue;
                ch.LoadRound(new RoundData(round), skipAudio: true);
                if (ch.LoadedRound() != null) n++;
            }
            return n;
        }

        // SpawnLoaded's magazine argument for "the magazine its well takes": FindMagazineFor
        public const string AnyMagazine = "*";

        // a magazine item the firearm's magazine well takes (MagazineWell.CompatibleType of the item's round container
        // type), the 30-round ones first, then by name; null when the firearm has no well or its well holds an internal
        // magazine (it is loaded with the firearm)
        protected static ItemDef FindMagazineFor(FirearmBase fa, ItemDef gunDef)
        {
            var well = fa.GetMagazineWell(0);
            if (well == null || (well.CurrentMagazine != null && well.CurrentMagazine.IsInternal)) return null;
            var c = new List<ItemDef>();
            foreach (var d in ContentLoadManager.GetAssetsOfType<ItemDef>())
            {
                if (d == null || d == gunDef || d.HasProperty<ItemFirearmDef>()) continue;
                if (!d.TryGetProperty<ItemRoundContainerDef>(out var p) || p.Type == null) continue;
                bool ok;
                try { ok = well.CompatibleType(p.Type); } catch (Exception) { ok = false; }
                if (ok) c.Add(d);
            }
            return c.OrderBy(d => d.name.Contains("30rd") ? 0 : 1).ThenBy(d => d.name, StringComparer.Ordinal).FirstOrDefault();
        }

        // ---------------------------------------------------------------- the new build's item list
        // recomp/dev/new_content.py writes it from the two builds' content (recomp/player/new_items.json); selftest.py
        // passes it as -porttest-new-items <file>. A probe takes the items whose probe is its own.
        [Serializable] public sealed class NewItem { public string name, bundle, kind, probe; public string[] claimed_by, classes; public int unresolved_scripts; }
        [Serializable] public sealed class NewItemList { public string old; public NewItem[] items; public string[] added_classes, added_classes_not_claimed, not_covered; }

        // the list, or a MissingMemberException-style failure: a data-driven probe never runs on a list it does not have
        protected static NewItemList NewItems()
        {
            var a = Environment.GetCommandLineArgs();
            int i = Array.IndexOf(a, "-porttest-new-items");
            if (i < 0 || i + 1 >= a.Length) throw new InvalidOperationException("no -porttest-new-items <file> (selftest.py passes recomp/player/new_items.json)");
            var list = JsonUtility.FromJson<NewItemList>(System.IO.File.ReadAllText(a[i + 1]));
            if (list == null || list.items == null) throw new InvalidOperationException("the new-items list has no items: " + a[i + 1]);
            return list;
        }

        protected static List<NewItem> ItemsFor(NewItemList list, string probe) =>
            list.items.Where(x => x != null && x.probe == probe).ToList();

        // the firearm's default round as the game's own loader picks it (Magazine.LoadWithDefaultRound: the firearm
        // definition's ItemFirearmDef.DefaultRounds first, then an ItemRoundContainerDef's DefaultRound), the first one
        // its chambers accept
        protected static ItemDef DefaultRoundFor(ItemDef def, FirearmBase fa)
        {
            var candidates = new List<ItemDef>();
            if (def.TryGetProperty<ItemFirearmDef>(out var fd) && fd.DefaultRounds != null) candidates.AddRange(fd.DefaultRounds.Where(r => r != null));
            if (def.TryGetProperty<ItemRoundContainerDef>(out var rc) && rc.DefaultRound != null) candidates.Add(rc.DefaultRound);
            var barrels = fa != null ? fa.GetBarrels() : null;
            foreach (var r in candidates)
            {
                if (barrels == null || barrels.Length == 0) return r;
                var rd = new RoundData(r);
                if (barrels.Any(b => b?.chamber != null && b.chamber.CanLoadRound(rd))) return r;
            }
            return candidates.FirstOrDefault();
        }

        // the firearm's own firing state, read from the game's objects, for a failed pull: safety, action, every hammer
        // (position, cocked), the trigger, the fire control group (a self-loader's: class, cocked, firing mode), the
        // breech latch, the chambers
        protected static string FireState(FirearmBase g)
        {
            var sb = new System.Text.StringBuilder();
            try
            {
                sb.Append($"{g.GetType().Name}: safety {g.IsSafetyEngaged()}, action open {g.IsActionOpen()}, cocked {g.IsCocked()}, can pull {g.CanPullTrigger()}, chambers {Chambers(g)}");
                string type = TryGet(g, "breachLoadingType")?.ToString();
                if (type != null) sb.Append($", breech {type}");
                if (g is BreachLoadingFirearm bl)
                {
                    sb.Append($", hand-cockable hammer {bl.HasCockableHammer}, multiple hammers {bl.hammers?.HasMultipleHammers}, multi-barrel fire {TryGet(bl, "multiBarrelFireType")} index {TryGet(bl, "multiBarrelFireIndex")}, barrels as several {(TryGet(bl, "barrels") is object bc ? TryGet(bc, "hasMultipleBarrels") : null)}, safety module {TryGet(bl, "hasSafety")}, disconnector engaged {TryGet(bl, "_disconnectorEngaged")}");
                    if (bl.breakActionHinge != null) sb.Append($", hinge latched {bl.breakActionHinge.Locked} at {bl.breakActionHinge.HingePosNrm:F2}, cock on open {TryGet(bl.breakActionHinge, "_cockOnOpen")}");
                }
                sb.Append($", active hammer {TryGet(g, "<ActiveHammerIndex>k__BackingField") ?? TryGet(g, "ActiveHammerIndex")}");
                var hs = TryGet(g, "hammers");
                int n = hs != null && hs.GetType().GetProperty("Count")?.GetValue(hs) is int c ? c : 0;
                for (int i = 0; i < n; i++)
                {
                    var h = hs.GetType().GetProperty("Item").GetValue(hs, new object[] { i });
                    sb.Append($", hammer {i} at {TryGet(h, "PosNrm"):0.00} cocked {TryGet(h, "IsCocked")} drop height {TryGet(h, "_droppedFromPosNrm"):0.00} (fires from {TryGet(h, "_thresholdToFire"):0.00})");
                }
                var tr = TryGet(g, "trigger");
                if (tr != null) sb.Append($", trigger at {TryGet(tr, "PosNrm"):0.00} past break {TryGet(tr, "IsPulledPastBreak")}");
                if (g is SelfLoadingFirearm s && s.FireControlGroup != null)
                {
                    var fcg = s.FireControlGroup;
                    sb.Append($", fire control group cocked {TryGet(fcg, "Cocked")}");
                    for (int i = 0; i < fcg.Selectors.Length; i++) sb.Append($", selector '{fcg.Selectors[i].Name}' at {fcg.Selectors[i].PosNrm:F2}");
                    sb.Append($", bolt at {s.GetCyclicBolt(0)?.PosNrm:F2}");
                }
                sb.Append($", first-grab trigger lock {TryGet(g, "_triggerInputLockedFromFirstGrab")}");
            }
            catch (Exception e) { sb.Append("; reading threw " + Ex(e)); }
            return sb.ToString();
        }

        IEnumerator PressButton(Footlong.Input.XRHand h, bool primary, float hold = 0.15f)
        {
            if (primary) SetPrimary(h, true); else SetSecondary(h, true);
            yield return Wait(hold);
            if (primary) SetPrimary(h, false); else SetSecondary(h, false);
            yield return Wait(0.4f);
        }

        static bool IsSafe(FireControlGroup.FCGSelector s)
        {
            try { return s.CurPosition.Type == FireControlGroup.SelectorPositionType.Safe; } catch (Exception) { return false; }
        }

        protected static string Selectors(FirearmBase g)
        {
            if (!(g is SelfLoadingFirearm s) || s.FireControlGroup == null) return "no fire control group selectors";
            var fcg = s.FireControlGroup;
            var parts = new List<string>();
            for (int i = 0; i < fcg.Selectors.Length; i++) parts.Add($"'{fcg.Selectors[i].Name}' at {fcg.Selectors[i].PosNrm:F2} ({(IsSafe(fcg.Selectors[i]) ? "safe" : "not safe")})");
            return string.Join(", ", parts);
        }

        // The safety set as a player sets it, through the firearm's own selector interactions: B/Y, or A/X for one on
        // the alternative input, on the hand that holds each one's grab point. The game's safety is engaged while ANY
        // selector stands at a Safe position (SelfLoadingFirearm.IsSafetyEngaged), so a firearm with two safeties (the
        // SPAS-12's crossbolt and quick safety) has both set: for "off", each interaction whose selector is at Safe is
        // pressed until it is not; for "on", the first is pressed until it is. A firearm with no selector interaction
        // whose safety already reads as wanted (no safety) is reported, not failed. If the presses do not get there,
        // the check fails and SetSafetyEngaged sets it (named), so the rest still runs.
        protected IEnumerator SafetyByHand(Gun g, string label, bool wantSafe)
        {
            var notes = new List<string>();
            var inters = g.go.GetComponentsInChildren<FCGSelectorInteraction>(true);
            if (inters.Length == 0 && g.fa.IsSafetyEngaged() == wantSafe)
            {
                Log($"INFO {label}: no selector interaction, and the safety already reads {(wantSafe ? "on" : "off")} (a firearm without a safety)");
                yield break;
            }
            foreach (var s in inters)
            {
                if (g.fa.IsSafetyEngaged() == wantSafe) break;
                if (!wantSafe && !IsSafe(s.Selector)) continue;
                bool alt = Get<bool>(s, "_usesAlternativeInput");
                var gp = s.GetGrabPoint();
                var hand = gp != null && gp.MainHoldingHand != null ? gp.MainHoldingHand.xrHand : Footlong.Input.XRHand.Right;
                int max = System.Math.Max(2, s.Selector.SelectorPositions.Length * 2);
                int presses = 0;
                for (; presses < max && IsSafe(s.Selector) != wantSafe; presses++) yield return PressButton(hand, alt);
                notes.Add($"'{s.Selector.Name}' by '{(gp != null ? gp.name : "?")}' ({(alt ? "A/X" : "B/Y")}, {hand}, accepts {s.CheckInput(hand, alt, !alt)}, priority {s.InteractionPriority()}) x{presses} -> {(IsSafe(s.Selector) ? "safe" : "not safe")}");
            }
            bool ok = g.fa.IsSafetyEngaged() == wantSafe;
            string step = $"{label}: safety {(wantSafe ? "on" : "off")} through the firearm's own selectors";
            string detail = (notes.Count == 0 ? (ok ? "already so" : "no selector interaction moved it") : string.Join("; ", notes)) + $"; {Selectors(g.fa)}";
            if (ok) Check(step, true, detail);
            else
            {
                try { g.fa.SetSafetyEngaged(wantSafe); } catch (Exception e) { Log($"INFO {label}: SetSafetyEngaged threw {Ex(e)}"); }
                Fallback(step, detail, $"SetSafetyEngaged({wantSafe}): safety now {g.fa.IsSafetyEngaged()}; {Selectors(g.fa)}");
            }
        }

        // A bolt catch pressed as the game reads it: FirearmInteractionManager takes the button from the hand that
        // holds the interaction's grab point (GetGrabPoint: the main grip, or a grab point of its own, which the left
        // hand takes first). The bolt-catch kind the game gives input priority now is pressed with B/Y for 0.3 s.
        protected IEnumerator PressBoltCatch(Gun g, Action<string> result)
        {
            // each bolt-catch interaction states which hand may press it (engage / disengage handedness, checked by its
            // CheckInput against the hand that holds its grab point): the one that accepts B/Y from the hand holding its
            // grab point is pressed; one whose grab point is not the main grip is taken by the left hand first
            var catches = new List<BoltCatchInteraction>();
            foreach (var b in g.go.GetComponentsInChildren<BoltCatchInteraction>(true))
                if (Get<BoltCatchInteraction.InteractionType>(b, "_type") == BoltCatchInteraction.InteractionType.BoltCatch) catches.Add(b);
            if (catches.Count == 0) { result("no bolt-catch interaction"); yield break; }
            var seen = new List<string>();
            BoltCatchInteraction c = null; Footlong.Input.XRHand hand = Footlong.Input.XRHand.Right; bool tookLeft = false;
            foreach (var cand in catches)
            {
                var gp = cand.GetGrabPoint();
                bool took = false;
                if (gp != null && !gp.IsBeingHeld) { yield return Grab(Footlong.Input.XRHand.Left, gp.transform); yield return Wait(0.3f); took = true; }
                var holder = gp != null ? gp.MainHoldingHand : null;
                var h = holder != null ? holder.xrHand : Footlong.Input.XRHand.Right;
                bool accepts = holder != null && cand.CheckInput(h, false, true);
                string leftHolds = took ? $" (the left hand reached for it and holds '{(Left.HoldingInteractable != null ? Left.HoldingInteractable.name : "nothing")}' by '{(Left.grabInfo.grabPoint != null ? Left.grabInfo.grabPoint.name : "-")}'; hand {Vector3.Distance(Left.transform.position, gp.transform.position):F2} m from the grab point, grab point active {gp.isActiveAndEnabled})" : "";
                seen.Add($"'{cand.name}': grab type {TryGet(cand, "grabType")}, grab point '{(gp != null ? gp.name : "none")}' held by {(holder != null ? holder.xrHand.ToString() : "nobody")}, engage {TryGet(cand, "engageHandedness")}, disengage {TryGet(cand, "disengageHandedness")}, accepts B/Y from that hand {accepts}, input priority {cand.IsBoltCatchInputPriority()}{leftHolds}");
                if (accepts && cand.IsBoltCatchInputPriority()) { c = cand; hand = h; tookLeft = took; break; }
                if (took) { Drop(Footlong.Input.XRHand.Left); yield return Wait(0.2f); }
            }
            if (c == null) { result("NONE accepted: " + string.Join(" | ", seen)); yield break; }
            float press = 0f;
            SetSecondary(hand, true);
            float t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < 0.3f) { press = Mathf.Max(press, c.PressPositionNrm); yield return null; }
            SetSecondary(hand, false);
            yield return Wait(0.4f);
            if (tookLeft) { Drop(Footlong.Input.XRHand.Left); yield return Wait(0.2f); }
            result($"pressed '{c.name}' with {hand} B/Y, press reached {press:F2}; {string.Join(" | ", seen)}");
        }

        // a break action's breech latched as the game's spawners leave it (the hinge's own Lock when it is not
        // latched): only for the breech type the firearm uses (every breach loader carries all the modules, and one its
        // type does not use is not set up: its Lock or Unlock throws)
        protected static string Latch(FirearmBase g)
        {
            try
            {
                if (!(g is BreachLoadingFirearm bl) || TryGet(g, "breachLoadingType")?.ToString() != "BreakAction" || bl.breakActionHinge == null) return "";
                if (bl.breakActionHinge.Locked) return "";
                bl.breakActionHinge.Lock();
                return "breech latched (the hinge's Lock)";
            }
            catch (Exception e) { return "latching threw " + Ex(e); }
        }

        // A firearm's whole compound destroyed the way the game takes items apart for a player: the affixed items
        // (magazines, attachments: every other saveable object in the compound) first, then, a frame later, the firearm
        // and the compound root. Destroying an object while two or more items affixed to it live on leaves a destroyed
        // entry in their affixed or jointed lists (the Quest game's own gap: the Hub's loose-item autosave then throws
        // in ObjectSerialization.CollectObjectsRecursively), and a RoundLoadTrigger destroyed before the object it
        // subscribed to throws on that object's next impact. Destroying leaves first leaves neither behind.
        protected IEnumerator DestroyCompound(GameObject any)
        {
            if (any == null) yield break;
            var root = any.transform.root.gameObject;
            if (root.GetComponentInChildren<Player>() != null) { Destroy(any); yield break; }
            // one snapshot up front: the game reparents the pieces and destroys an emptied compound root itself while
            // the leaves go, so nothing is read from the root after the first destroy (a destroyed object's members
            // throw NullReferenceException in this Unity)
            var all = root.GetComponentsInChildren<SerializableObjectRoot>(true).Where(x => x != null).ToList();
            var fa = root.GetComponentInChildren<FirearmBase>();
            SerializableObjectRoot mainSor = fa != null ? fa.GetComponentInParent<SerializableObjectRoot>() : null;
            if (mainSor == null) mainSor = any.GetComponentInParent<SerializableObjectRoot>() ?? all.FirstOrDefault();
            var leaves = all.Where(x => x != mainSor).ToList();
            // leaves first, pass by pass: an item that still has live attachments on its own mounts waits a pass
            for (int pass = 0; pass < 6 && leaves.Count > 0; pass++)
            {
                foreach (var leaf in leaves.ToList())
                {
                    if (leaf == null) { leaves.Remove(leaf); continue; }
                    bool hasLiveChildren = false;
                    foreach (var mt in leaf.GetComponentsInChildren<AttachmentMount>(true))
                    {
                        if (mt == null || mt.MountedAttachments == null) continue;
                        foreach (var at in mt.MountedAttachments)
                            if (at != null && at.GetComponentInParent<SerializableObjectRoot>() != leaf) hasLiveChildren = true;
                    }
                    if (!hasLiveChildren || pass == 5) { Destroy(leaf.gameObject); leaves.Remove(leaf); }
                }
                yield return null;
                yield return null;
            }
            // then the firearm (or the item itself) and whatever root still holds it
            if (mainSor != null)
            {
                var r2 = mainSor.transform.root.gameObject;
                Destroy(mainSor.gameObject);
                if (r2 != null && r2 != mainSor.gameObject && r2.GetComponentInChildren<Player>() == null) Destroy(r2);
            }
            yield return null;
            if (root != null && root.GetComponentInChildren<Player>() == null) Destroy(root);
            yield return null;
        }

        // many items destroyed one compound at a time, leaves first (DestroyCompound); the list is emptied
        protected IEnumerator DestroyAllLeavesFirst(List<GameObject> items)
        {
            var roots = items.Where(o => o != null).Select(o => o.transform.root.gameObject).Distinct().ToList();
            items.Clear();
            foreach (var r in roots) if (r != null) yield return DestroyCompound(r);
        }

        // the firearm's compound and a loose magazine destroyed leaves first (DestroyCompound)
        protected IEnumerator DestroyGunLeavesFirst(Gun g)
        {
            if (g == null) yield break;
            if (g.magGo != null) yield return DestroyCompound(g.magGo);
            if (g.fa != null) yield return DestroyCompound(g.fa.gameObject);
            else if (g.go != null) yield return DestroyCompound(g.go);
        }

        protected void DestroyGun(Gun g)
        {
            if (g == null) return;
            if (g.fa != null) DestroyItem(g.fa.gameObject);
            if (g.go != null) DestroyItem(g.go);
            if (g.magGo != null) DestroyItem(g.magGo);
        }

        // held in the right hand by its main grip (kinematic during the grab, as the other firearm probes do)
        protected IEnumerator HoldRight(Gun g)
        {
            var kin = g.go.GetComponentsInChildren<Rigidbody>(true).ToDictionary(rb => rb, rb => rb.isKinematic);
            for (int attempt = 0; attempt < 2 && g.fa.mainGrip != null && g.fa.mainGrip.MainHoldingHand != Right; attempt++)
            {
                if (attempt > 0) { Drop(Footlong.Input.XRHand.Right); yield return Wait(0.1f); }
                foreach (var rb in kin.Keys) if (rb != null) rb.isKinematic = true;
                yield return Grab(Footlong.Input.XRHand.Right, g.fa.mainGrip.transform);
                foreach (var kv in kin) if (kv.Key != null) kv.Key.isKinematic = kv.Value;
            }
            yield return Wait(0.3f);
        }

        protected bool HeldRight(Gun g) => g?.fa != null && g.fa.mainGrip != null && g.fa.mainGrip.MainHoldingHand == Right;

        // shots by one source, counted from the game's EventTracker (the shot event every firearm raises)
        readonly Dictionary<object, int> shotsBy = new Dictionary<object, int>();
        UnityEngine.Events.UnityAction<EventTracker.EventType, object, object[]> onShot;

        protected void ListenShots()
        {
            if (onShot != null) return;
            onShot = (type, src, data) =>
            {
                if (type != EventTracker.EventType.Shoot || src == null) return;
                shotsBy[src] = shotsBy.TryGetValue(src, out var n) ? n + 1 : 1;
            };
            Singleton<EventTracker>.I.OnEventTracked.AddListener(onShot);
        }

        protected void StopShots()
        {
            if (onShot != null && Singleton<EventTracker>.I != null) Singleton<EventTracker>.I.OnEventTracked.RemoveListener(onShot);
            onShot = null;
        }

        protected int Shots(object src) => src != null && shotsBy.TryGetValue(src, out var n) ? n : 0;

        // closes a break action's latch and cocks a hand-cocked hammer, as RecompHapticClipsProbe readies a firearm
        protected static string Ready(FirearmBase g)
        {
            var did = new List<string>();
            try
            {
                bool needsHammer = g is BreachLoadingFirearm bl ? bl.HasCockableHammer : g is Revolver;
                string type = TryGet(g, "breachLoadingType")?.ToString();
                object part = type == "BreakAction" || type == "Derringer" ? TryGet(g, "breakActionHinge") : type == "DerringerLinearBarrel" ? TryGet(g, "derringerLinearBarrel") : null;
                var lockM = part?.GetType().GetMethod("Lock", Type.EmptyTypes);
                var locked = part?.GetType().GetProperty("Locked")?.GetValue(part);
                if (part != null && lockM != null && locked is bool l && !l) { lockM.Invoke(part, null); did.Add($"breech latched ({type})"); }
                if (needsHammer && !g.IsCocked()) { g.SetHammerCocked(true); did.Add("hammer cocked"); }
            }
            catch (Exception ex) { did.Add("readying threw " + Ex(ex)); }
            return string.Join(", ", did);
        }

        protected static object TryGet(object o, string name)
        {
            try { return Get(o, name); } catch (MissingMemberException) { return null; }
        }

        // every hammer drop of a breach loader during a pull, with the game's own fire flag (Hammer.OnDropped(fire):
        // fire is "dropped from its fire threshold or higher"), so a pull that drops a hammer without a shot names why
        protected readonly List<string> hammerDrops = new List<string>();
        readonly List<KeyValuePair<Hammer, Action<bool>>> dropHooks = new List<KeyValuePair<Hammer, Action<bool>>>();

        protected void HookHammers(FirearmBase fa)
        {
            UnhookHammers();
            hammerDrops.Clear();
            if (!(fa is BreachLoadingFirearm bl) || bl.hammers == null) return;
            for (int i = 0; i < bl.hammers.Count; i++)
            {
                int idx = i; var h = bl.hammers[i];
                Action<bool> a = fire => hammerDrops.Add($"hammer {idx} dropped (fire {fire}, frame {Time.frameCount}, chambers then {Chambers(fa)})");
                h.OnDropped += a;
                dropHooks.Add(new KeyValuePair<Hammer, Action<bool>>(h, a));
            }
        }

        protected void UnhookHammers()
        {
            foreach (var kv in dropHooks) if (kv.Key != null) kv.Key.OnDropped -= kv.Value;
            dropHooks.Clear();
        }

        // the trigger pulled as a finger does (0 to 1 over 0.1 s) until the firearm fires or the time is up; let go
        protected IEnumerator PullTrigger(FirearmBase g, float seconds, Action<int> result)
        {
            int before = Shots(g);
            float t0 = Time.realtimeSinceStartup;
            while (Shots(g) == before && Time.realtimeSinceStartup - t0 < seconds)
            {
                input.rightTrigger_raw = Mathf.Clamp01((Time.realtimeSinceStartup - t0) / 0.1f);
                yield return null;
            }
            input.rightTrigger_raw = 0f;
            yield return Wait(0.35f);
            result(Shots(g) - before);
        }

        // a live (unfired) round in any chamber
        protected static bool LiveChambered(FirearmBase g)
        {
            var bs = g.GetBarrels();
            if (bs == null) return false;
            foreach (var b in bs)
            {
                var r = b?.chamber?.LoadedRound();
                if (r != null && !r.fired) return true;
            }
            return false;
        }

        protected static string Chambers(FirearmBase g)
        {
            var bs = g.GetBarrels();
            if (bs == null) return "no barrels";
            return string.Join(" ", bs.Select(b => { var r = b?.chamber?.LoadedRound(); return r == null ? "[empty]" : r.fired ? "[spent]" : "[live]"; }));
        }

        protected static int RoundsInMagazines(GameObject root) =>
            root == null ? 0 : root.GetComponentsInChildren<Magazine>(true).Sum(m => m.RoundCount());

        // the firearm's whole compound (a magazine inside makes one): every Magazine under the topmost root
        protected static int RoundsLoaded(Gun g) => g.fa == null ? 0 : RoundsInMagazines(g.fa.transform.root.gameObject);

        // the bolt worked by the left hand on a bolt handle's grab point (as a player racks a pump or a charging handle):
        // grabbed, pulled back along the handle's cycle direction over the bolt's length, held, pushed forward. With
        // trace, every frame of the stroke logs the bolt's previous and current position and each carrier's
        // magazineGrabDisconnected and HighestCarrierPosNrm and its hold-open, so one run shows why a stroke did not
        // chamber (the shell not on the carrier, the return not full, or the carrier's hold-open engaged)
        // The SPAS-12's pump slid by the left hand with its button (Secondary), waiting on the pump's own state at each
        // step rather than on time, so a loaded PC's long frames do not cut a step short: the grab is seen by the pump
        // (its LateUpdate ignores a button already held when the hand arrives), the button press has fully reached
        // (the pump follows the hand only while the press is at 0.5 or more), the hand moves, the pump arrives (it
        // chases the hand at a limited speed), and only then is the button let go. toPumpMode: slid back into pump mode
        // (position 1 or more), else forward into semi-automatic (position 0). Each wait at most 1.5 s; the result names
        // what was reached.
        protected IEnumerator SlidePump(SPASPumpHandle pump, GrabPoint grip, Vector3 dirWorld, float dist, bool toPumpMode, Action<string> result)
        {
            Func<float> pos = () => Get<float>(pump, "_posNrm");
            Func<float> press = () => Get<float>(pump, "_buttonPressPosNrm");
            yield return Grab(Footlong.Input.XRHand.Left, grip.transform);
            float t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < 1.5f && !(grip.MainHoldingHand == Left && ReferenceEquals(Get(pump, "_holdingHandPrev"), Left))) yield return null;
            bool seen = grip.MainHoldingHand == Left && ReferenceEquals(Get(pump, "_holdingHandPrev"), Left);
            yield return null;
            SetSecondary(Footlong.Input.XRHand.Left, true);
            t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < 1.5f && press() < 0.99f) yield return null;
            float pressed = press();
            yield return MoveController(Footlong.Input.XRHand.Left, dirWorld.normalized * dist, 0.4f);
            Func<bool> arrived = () => toPumpMode ? pos() >= 0.99f : pos() <= 0.01f;
            t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < 1.5f && !arrived()) yield return null;
            // a pump that stopped short (seen 0.94 of the way on a quiet PC): the hand pushes on a little further, as a
            // player's hand does, up to three times, each time waiting on the pump again
            int pushes = 0; float shortAt = pos(); bool heldThen = grip.MainHoldingHand == Left;
            while (!arrived() && pushes < 3)
            {
                pushes++;
                if (grip.MainHoldingHand != Left) { yield return Grab(Footlong.Input.XRHand.Left, grip.transform); yield return null; }
                yield return MoveController(Footlong.Input.XRHand.Left, dirWorld.normalized * (dist * 0.3f + 0.01f), 0.15f);
                t0 = Time.realtimeSinceStartup;
                while (Time.realtimeSinceStartup - t0 < 0.6f && !arrived()) yield return null;
            }
            float during = pos();
            SetSecondary(Footlong.Input.XRHand.Left, false);
            t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < 1.5f && press() > 0.01f) yield return null;
            yield return Wait(0.1f);
            result($"grab seen by the pump {seen}, button press reached {pressed:F2}, pump {during:F2} with the button{(pushes > 0 ? $" (stopped at {shortAt:F2} with the grip held {heldThen}; {pushes} push(es) further)" : "")}, {pos():F2} after (waited {Time.realtimeSinceStartup - t0:F2} s for the release)");
        }

        protected IEnumerator CycleBoltByHand(FirearmBase g, Action<string> result, int boltIndex = 0, CyclicBoltHandle handleOverride = null, GrabPoint gripOverride = null, string trace = null)
        {
            var bolt = g.GetCyclicBolt(boltIndex);
            CyclicBoltHandle handle = handleOverride ?? (bolt != null && bolt.BoltHandles != null && bolt.BoltHandles.Count > 0 ? bolt.BoltHandles[0] : null);
            if (handle == null) { result("no bolt handle"); yield break; }
            GrabPoint gp = gripOverride;
            if (gp == null)
                foreach (var bgp in (Array)Get(handle, "grabPoints"))
                    if (bgp != null && (gp = Get(bgp, "grabPoint") as GrabPoint) != null) break;
            if (gp == null) { result("the bolt handle has no grab point"); yield break; }
            yield return Grab(Footlong.Input.XRHand.Left, gp.transform);
            bool held = gp.MainHoldingHand == Left || Left.IsHoldingSomething;
            var dir = handle.transform.parent.TransformDirection(handle.CycleDirection).normalized;
            float len = bolt.CycleLengthMeters * 1.15f + 0.01f;
            var carriers = g.GetComponentsInChildren<MagazineCarrierLifter>(true);
            Action<string> frame = phase =>
            {
                if (trace == null) return;
                var c = string.Join(" | ", carriers.Select(cr =>
                {
                    var rc = (Array)TryGet(cr, "roundCarriers");
                    string rcs = rc == null ? "?" : string.Join(",", rc.Cast<object>().Select(x => $"grab disconnected {TryGet(x, "magazineGrabDisconnected")} round {(x != null && x.GetType().GetMethod("HasRound")?.Invoke(x, null) is bool hr ? hr : false)}"));
                    return $"carrier at {cr.CarrierPosNrm:F2} highest {cr.HighestCarrierPosNrm:F2} hold-open {cr.HoldOpenMechanicallyEngaged()} ({rcs})";
                }));
                Log($"INFO {trace} stroke {phase}: bolt prev {bolt.PosNrmPrev:F3} now {bolt.PosNrm:F3}; {c}; chambers {Chambers(g)}; in magazines {RoundsInMagazines(g.transform.root.gameObject)}");
            };
            float maxPos = 0f;
            var move = MoveController(Footlong.Input.XRHand.Left, dir * len, 0.35f);
            while (move.MoveNext()) { maxPos = Mathf.Max(maxPos, bolt.PosNrm); frame("back"); yield return move.Current; }
            // held back until the bolt has come fully back (waits on the bolt, not on time: a loaded PC gives fewer,
            // longer frames and the bolt follows the hand late), at least 0.1 s, at most 1 s
            float tw = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - tw < 1f && (Time.realtimeSinceStartup - tw < 0.1f || bolt.PosNrm < 0.99f)) { maxPos = Mathf.Max(maxPos, bolt.PosNrm); frame("held back"); yield return null; }
            // a stroke that stopped short of fully back (seen at 0.96, where the carrier does not lift): the hand pulls a
            // little further, up to three times, each time waiting on the bolt again; the forward stroke covers it all
            int extra = 0; float shortAt = bolt.PosNrm;
            while (bolt.PosNrm < 0.99f && extra < 3)
            {
                extra++;
                var more = MoveController(Footlong.Input.XRHand.Left, dir * 0.02f, 0.1f);
                while (more.MoveNext()) { maxPos = Mathf.Max(maxPos, bolt.PosNrm); frame("further back"); yield return more.Current; }
                tw = Time.realtimeSinceStartup;
                while (Time.realtimeSinceStartup - tw < 0.4f && bolt.PosNrm < 0.99f) { maxPos = Mathf.Max(maxPos, bolt.PosNrm); frame("held back"); yield return null; }
            }
            len += extra * 0.02f;
            maxPos = Mathf.Max(maxPos, bolt.PosNrm);
            var back = MoveController(Footlong.Input.XRHand.Left, -dir * len, 0.35f);
            float minPos = 1f;
            while (back.MoveNext()) { minPos = Mathf.Min(minPos, bolt.PosNrm); frame("forward"); yield return back.Current; }
            // carried fully forward into battery, as a player's hand pushes a pump home: a little past the start, held
            // until the bolt is closed (or 0.8 s)
            var home = MoveController(Footlong.Input.XRHand.Left, -dir * 0.05f, 0.15f);
            while (home.MoveNext()) { minPos = Mathf.Min(minPos, bolt.PosNrm); frame("home"); yield return home.Current; }
            tw = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - tw < 0.8f && bolt.PosNrm > 0.01f) { minPos = Mathf.Min(minPos, bolt.PosNrm); frame("settle"); yield return null; }
            minPos = Mathf.Min(minPos, bolt.PosNrm);
            Drop(Footlong.Input.XRHand.Left);
            yield return Wait(0.2f);
            result($"left hand on '{gp.name}' held {held}, the bolt reached {maxPos:F2}{(extra > 0 ? $" (stopped at {shortAt:F2}; pulled {extra} time(s) further)" : "")} and came back to {minPos:F2}, now {bolt.PosNrm:F2}");
        }
    }
}
