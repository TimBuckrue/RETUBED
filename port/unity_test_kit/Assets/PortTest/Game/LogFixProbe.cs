using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Runtime.Serialization;
using Footlong;
using Footlong.AI;
using Footlong.Content;
using UnityEngine;

namespace PortTest
{
    // -porttest-logfix (desktop, no headset; with -porttest-facility for steps C and B, which need sosigs / loose items):
    // the three exceptions and the audio error of boot_play_1208_112551.log, driven through the game's own code.
    // The game pauses (timeScale 0) when its window loses focus; the probe blocks that for its run
    // (Pause.BlockPauseUnpause, as the game does during scene loads) unless -porttest-logfix-allowpause.
    //
    //  A  Interactable.remove_OnGrab InvalidOperationException from Throwable.OnDestroy. A parent GameObject with an
    //     Interactable + Throwable (Throwable.Awake subscribes Grabbed to OnGrab), a child Interactable with 1 or 2
    //     OnParentGrab handlers; the game's private Interactable.AddedToCompound / RemovedFromCompound (0x4C83278 /
    //     0x4C83354: `parent.interactable.OnGrab += this.m_OnParentGrab`, the whole list) on a CompoundRigidbody whose
    //     interactable is the parent; then the parent is destroyed.
    //     Oracle: the runtime rule, read from the Quest build's MulticastDelegate.RemoveImpl (0x894F1AC; Mono's is the
    //     same): removing a multi-entry list that leaves one entry keeps a 1-entry list, and removing that last entry
    //     throws (0x894F2D4 `cmp w9,#1; b.le -> InvalidOperationException`). So: 1 handler -> no exception (PASS if
    //     none); 2 handlers -> the Quest build throws too (PASS if exactly that exception, from Throwable.OnDestroy).
    //     Two OnParentGrab handlers arise in the game (VirtualJoint.SubscribeToVRBEvents on a body that is both a
    //     joint's own body and another joint's connected body) and in the kit (HeldItemPerfProbe.HookItem adds one to
    //     every Interactable of a held item - the likely source of the two in the user's session).
    //     Game build v200609: AddedToCompound adds one forwarding method (Interactable.OnParentGrabbed, which invokes
    //     the child's list) instead of the list, so the parent's OnGrab gains exactly one entry and destroying the
    //     parent throws nothing with 1 or 2 handlers (the game's own fix; #570 retired). The checks follow the build.
    //  C  "[Audio] Could not play sound, event was not found. GUID={93bc7acc-8157-464b-ae6e-7d81ffffffff}":
    //     SosigLink.StartCut with a moving blade plays the blade profile's _slash (Slash cut) / _stab (Stab cut).
    //     The probe gives a MeleeBlade found in the level its own AudioProfileMeleeBlade holding the GUIDs serialized
    //     in footlong.base AudioProfileMeleeBlade/Knife (the Cleaver's profile; values read from the bundle:
    //     _slash {93bc7acc-8157-464b-ae6e-7d8176708f31}, _stab {55541d9e-a713-4e39-8991-6575bf91142c}), moves the
    //     weapon at 2 m/s, calls StartCut, and reads the PlayingSound stored in sosig.soundState.playingCutStartSound.
    //     Oracle: the machine code passes the profile field whole (0x5054BFC / 0x5054C00: ldr x1 / ldr x2 of the
    //     EventReference at +0x48 (_slash) or +0x38 (_stab)), so all four GUID words must equal the asset's
    //     (port/REPAIRS.md #430). Also: no "event was not found" error for either GUID within 2 s.
    //  B  Throwable.Throw / GetFinalThrowVelocity NullReferenceException from Throwable.OnDestroy ->
    //     MultiGrabInstance.RemoveChild -> Dissolve. Two loose Throwables of one MultiGrabProfile in the level are made
    //     a multi-grab (MultiGrabInstance.Create, no hand), then one is destroyed.
    //     Oracle: the machine code has no guard on this path: RemoveChild (0x4C8D444) dissolves a 2-item multi-grab
    //     with the dying child still in the list; Dissolve (0x4C8F870) calls Throw on every child; Throw (0x4C8F3D8)
    //     `get_Rigidbody; cbz x0 -> NullReferenceException`; VirtualRigidbody.CreateLocalRigidbody returns while
    //     IsBeingDestroyed, so the dying child has no Rigidbody. The Quest build throws the same NRE: PASS if the
    //     exception is exactly that (NRE, innermost game frame Throwable.Throw); FAIL for any other exception.
    // Logs "[PortTest] logfix: PASS|FAIL|INFO <check> | <detail>" and "[PortTest] logfix: N passed, M failed".
    public sealed class LogFixProbe : MonoBehaviour
    {
        const BindingFlags Any = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static;

        static bool Has(string name) => Array.IndexOf(Environment.GetCommandLineArgs(), name) >= 0;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (!Has("-porttest-logfix")) return;
            var go = new GameObject("PortTest.LogFixProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<LogFixProbe>();
        }

        int passed, failed;
        static void Log(string s) => Debug.Log("[PortTest] logfix: " + s);
        void Info(string what, string detail = "") => Log("INFO " + what + (detail.Length > 0 ? " | " + detail : ""));
        void Check(string what, bool ok, string detail = "")
        {
            if (ok) passed++; else failed++;
            Log((ok ? "PASS " : "FAIL ") + what + (detail.Length > 0 ? " | " + detail : ""));
        }

        // ---- log capture ----------------------------------------------------------------------------------------
        struct Logged { public string message, stack; public LogType type; }
        readonly List<Logged> logged = new List<Logged>();
        void OnEnable() { Application.logMessageReceived += OnLog; }
        void OnDisable() { Application.logMessageReceived -= OnLog; }
        void OnLog(string message, string stack, LogType type)
        {
            if (message.StartsWith("[PortTest]")) return;
            if (type == LogType.Exception || type == LogType.Error)
                if (logged.Count < 500) logged.Add(new Logged { message = message, stack = stack ?? "", type = type });
        }
        List<Logged> Exceptions() => logged.Where(l => l.type == LogType.Exception).ToList();
        static string FirstGameFrame(string stack)
        {
            foreach (var line in stack.Split('\n'))
                if (line.Contains("Footlong.")) return line.Trim();
            return "";
        }
        static string Short(Logged l) => l.message + (FirstGameFrame(l.stack).Length > 0 ? " at " + FirstGameFrame(l.stack) : "");

        static object Get(object o, string field) => o.GetType().GetField(field, Any).GetValue(o);
        static void Set(object o, string field, object v) => o.GetType().GetField(field, Any).SetValue(o, v);
        static string Describe(Exception e)
        {
            while (e is TargetInvocationException && e.InnerException != null) e = e.InnerException;
            return e.GetType().Name + ": " + e.Message;
        }

        IEnumerator Start()
        {
            bool holdPause = !Has("-porttest-logfix-allowpause");
            bool blockBefore = Pause.BlockPauseUnpause;
            if (holdPause) { Pause.BlockPauseUnpause = true; Info("pausing on focus loss blocked for the run (Pause.BlockPauseUnpause)"); }
            for (int i = 0; i < 30; i++) yield return null;

            yield return DelegateStep(1);
            yield return DelegateStep(2);

            // C and B need a level with sosigs and loose items: wait for one (as CombatProbe does)
            float t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < 480f && FindLink() == null) yield return new WaitForSecondsRealtime(1f);
            for (float w = Time.realtimeSinceStartup + 8f; Time.realtimeSinceStartup < w;) yield return null;
            yield return BladeStep(MeleeBlade.Cut.Type.Slash);
            yield return BladeStep(MeleeBlade.Cut.Type.Stab);
            yield return MultiGrabStep();

            if (holdPause) { try { Pause.BlockPauseUnpause = blockBefore; } catch (Exception) { } }
            Log($"{passed} passed, {failed} failed");
        }

        // ---- A ----------------------------------------------------------------------------------------------------
        IEnumerator DelegateStep(int handlers)
        {
            string tag = $"A ({handlers} OnParentGrab handler{(handlers == 1 ? "" : "s")} on the child)";
            GameObject parent = null, child = null;
            bool ready = false;
            int before = 0, during = 0, after = 0;
            bool forwarders = false;
            try
            {
                parent = new GameObject("PortTest.LogFix.Parent");
                parent.transform.position = new Vector3(0f, -500f, 0f);
                var rb = parent.AddComponent<Rigidbody>();
                rb.isKinematic = true;
                var pInt = parent.AddComponent<Interactable>();
                parent.AddComponent<Throwable>();     // Awake: OnFirstGrab/OnLastDrop/OnGrab/OnDrop subscribed
                child = new GameObject("PortTest.LogFix.Child");
                var cInt = child.AddComponent<Interactable>();
                for (int i = 0; i < handlers; i++) cInt.OnParentGrab += h => { };
                var crb = (CompoundRigidbody)FormatterServices.GetUninitializedObject(typeof(CompoundRigidbody));
                typeof(CompoundRigidbody).GetField("<interactable>k__BackingField", Any).SetValue(crb, pInt);
                FieldInfo onGrab = typeof(Interactable).GetField("m_OnGrab", Any);
                before = ((Delegate)onGrab.GetValue(pInt))?.GetInvocationList().Length ?? 0;
                typeof(Interactable).GetMethod("AddedToCompound", Any).Invoke(cInt, new object[] { crb });
                during = ((Delegate)onGrab.GetValue(pInt))?.GetInvocationList().Length ?? 0;
                typeof(Interactable).GetMethod("RemovedFromCompound", Any).Invoke(cInt, new object[] { crb });
                after = ((Delegate)onGrab.GetValue(pInt))?.GetInvocationList().Length ?? 0;
                forwarders = typeof(Interactable).GetMethod("OnParentGrabbed", Any, null, new[] { typeof(InteractionHand) }, null) != null;
                Check(tag + (forwarders ? ": AddedToCompound adds the child's forwarder (v200609) to the parent's OnGrab, RemovedFromCompound removes it"
                                        : ": AddedToCompound adds the child's whole OnParentGrab list to the parent's OnGrab, RemovedFromCompound removes it"),
                      during == before + (forwarders ? 1 : handlers) && after == before, $"parent OnGrab entries {before} -> {during} -> {after}");
                ready = true;
            }
            catch (Exception e) { Check(tag + ": setup", false, Describe(e)); }
            if (!ready) { if (parent != null) Destroy(parent); if (child != null) Destroy(child); yield break; }
            logged.Clear();
            Destroy(parent);
            yield return null;
            yield return null;
            var ex = Exceptions();
            var ioe = ex.Where(l => l.message.StartsWith("InvalidOperationException") && l.stack.Contains("Throwable.OnDestroy")).ToList();
            if (handlers == 1 || forwarders)
                Check(tag + ": destroying the parent's Throwable throws nothing" + (forwarders && handlers > 1 ? " (v200609: the game's forwarder)" : ""), ex.Count == 0, ex.Count == 0 ? "" : string.Join(" || ", ex.Select(Short)));
            else
                Check(tag + ": destroying the parent's Throwable throws InvalidOperationException in remove_OnGrab, as the Quest build's RemoveImpl does (game's own)",
                      ioe.Count == 1 && ex.Count == 1, ex.Count == 0 ? "no exception" : string.Join(" || ", ex.Select(Short)));
            Destroy(child);
        }

        // ---- C ----------------------------------------------------------------------------------------------------
        static SosigLink FindLink() => FindObjectsByType<SosigLink>(FindObjectsSortMode.None).FirstOrDefault(l =>
            l != null && l.body != null && l.body.sosig != null && l.virtualRigidbody != null && l.collider != null);

        // footlong.base AudioProfileMeleeBlade/Knife, as serialized (read with _analysis/work/logfix/tools/find_guid.py)
        static readonly int[] KnifeSlash = { -1816364340, 1179353431, -2122486098, 831484022 };  // {93bc7acc-8157-464b-ae6e-7d8176708f31}
        static readonly int[] KnifeStab = { 1431575966, 1312401171, 1969590665, 739545535 };      // {55541d9e-a713-4e39-8991-6575bf91142c}

        static object MakeEventReference(Type evType, int[] w)
        {
            object ev = Activator.CreateInstance(evType);
            FieldInfo gf = evType.GetField("Guid", Any);
            object g = Activator.CreateInstance(gf.FieldType);
            for (int i = 0; i < 4; i++) g.GetType().GetField("Data" + (i + 1), Any).SetValue(g, w[i]);
            gf.SetValue(ev, g);
            return ev;
        }

        static int[] Words(object eventReference)
        {
            object g = eventReference.GetType().GetField("Guid", Any).GetValue(eventReference);
            return Enumerable.Range(1, 4).Select(i => (int)g.GetType().GetField("Data" + i, Any).GetValue(g)).ToArray();
        }

        static string Hex(int[] w) => string.Join("-", w.Select(x => ((uint)x).ToString("x8")));

        IEnumerator BladeStep(MeleeBlade.Cut.Type type)
        {
            string tag = $"C ({type} cut)";
            var link = FindLink();
            var blade = FindObjectsByType<MeleeBlade>(FindObjectsSortMode.None).FirstOrDefault(b => b != null && b.weapon != null && b.weapon.Rigidbody != null);
            if (link == null || blade == null) { Info(tag + ": not driven", $"sosig link {(link != null)}, MeleeBlade with a weapon {(blade != null)} (run with -porttest-facility)"); yield break; }
            int[] want = type == MeleeBlade.Cut.Type.Slash ? KnifeSlash : KnifeStab;
            PropertyInfo apProp = typeof(MeleeBlade).GetProperty("AudioProfile", Any);
            FieldInfo apField = typeof(MeleeBlade).GetField("<AudioProfile>k__BackingField", Any);
            object oldProfile = apProp.GetValue(blade);
            Rigidbody rb = blade.weapon.Rigidbody;
            bool kin = rb.isKinematic; Vector3 v0 = rb.linearVelocity;
            MeleeBlade.Cut cut = null;
            int[] got = null; string how = "";
            logged.Clear();
            try
            {
                var profile = ScriptableObject.CreateInstance<AudioProfileMeleeBlade>();
                profile.name = "PortTest.LogFix.Knife";
                Type evType = typeof(AudioProfileMeleeBlade).GetField("_slash", Any).FieldType;
                Set(profile, "_slash", MakeEventReference(evType, KnifeSlash));
                Set(profile, "_stab", MakeEventReference(evType, KnifeStab));
                apField.SetValue(blade, profile);
                // the sosig's sound gates in StartCut (0.3 s since the last cut-start sound, 1 s since the last sever)
                Sosig sosig = link.body.sosig;
                FieldInfo ssf = typeof(Sosig).GetField("soundState", Any);
                object ss = ssf.GetValue(sosig);
                Set(ss, "lastCutStartSoundTime", -1000f);
                Set(ss, "lastSeverSoundTime", -1000f);
                Set(ss, "playingCutStartSound", null);
                ssf.SetValue(sosig, ss);
                if (kin) rb.isKinematic = false;
                rb.linearVelocity = blade.transform.forward * 2f;   // > 0.4 m/s: the blade's own sound (not the sosig's)
                cut = new MeleeBlade.Cut
                {
                    type = type, blade = blade, cuttingBody = link.virtualRigidbody,
                    cuttingColliders = new Collider[] { link.collider }, cuttables = new ICuttable[0],
                    enterDepth = blade.length * 0.5f, exitDepth = blade.length * 0.5f, exits = false,
                };
                link.StartCut(cut);
                object ps = Get(ssf.GetValue(sosig), "playingCutStartSound");
                if (ps == null) how = "no sound started (the blade path was not taken)";
                else
                {
                    FieldInfo er = ps.GetType().GetField("FmodEventReference", Any);
                    got = er != null ? Words(er.GetValue(ps)) : null;
                    how = got != null ? "{" + Hex(got) + "}" : "PlayingSound has no FmodEventReference";
                }
            }
            catch (Exception e) { how = "threw " + Describe(e); }
            try
            {
                rb.linearVelocity = v0; if (kin) rb.isKinematic = true;
                if (cut != null) link.EndCut(cut);
                apField.SetValue(blade, oldProfile);
            }
            catch (Exception e) { Info(tag + ": restore", Describe(e)); }
            Check(tag + ": the blade sound reaches Audio.PlaySound with all four GUID words of the profile field (#430)",
                  got != null && got.SequenceEqual(want), $"want {{{Hex(want)}}}, got {how}");
            for (float w = Time.realtimeSinceStartup + 2f; Time.realtimeSinceStartup < w;) yield return null;   // deferred sounds start later
            string w1 = ((uint)want[0]).ToString("x8");
            var notFound = logged.Where(l => l.message.Contains("Could not play sound, event was not found") && l.message.Contains(w1)).ToList();
            Check(tag + ": FMOD finds the event (no 'event was not found' for it)", notFound.Count == 0, notFound.Count == 0 ? "" : notFound[0].message);
            var ex = Exceptions();
            if (ex.Count > 0) Info(tag + ": exceptions while the cut ran", string.Join(" || ", ex.Select(Short)));
        }

        // ---- B ----------------------------------------------------------------------------------------------------
        IEnumerator MultiGrabStep()
        {
            const string tag = "B (2-item multi-grab, one child destroyed)";
            List<Throwable> pair = null;
            try
            {
                pair = FindObjectsByType<Throwable>(FindObjectsSortMode.None)
                    .Where(t => t != null && t.multiGrabProfile != null && !t.IsMultiGrab && !t.IsMultiGrabChild && t.VirtualRigidbody != null
                                && t.interactable != null && !t.interactable.IsBeingHeld && (t.Storable == null || !t.Storable.IsInStorage))
                    .GroupBy(t => t.multiGrabProfile).Where(g => g.Count() >= 2).Select(g => g.Take(2).ToList()).FirstOrDefault();
            }
            catch (Exception e) { Info(tag + ": search", Describe(e)); }
            if (pair == null) { Info(tag + ": not driven - no two loose Throwables with one MultiGrabProfile in the level"); yield break; }
            MultiGrabInstance mgi = null;
            logged.Clear();
            try { mgi = MultiGrabInstance.Create(pair[0].multiGrabProfile, new List<Throwable>(pair), null, false); }
            catch (Exception e) { Info(tag + ": MultiGrabInstance.Create threw", Describe(e)); }
            yield return null;
            var setupEx = Exceptions();
            if (mgi == null || setupEx.Count > 0 || !pair[0].IsMultiGrabChild || !pair[1].IsMultiGrabChild)
            {
                Info(tag + ": not driven - the multi-grab did not form", $"instance {(mgi != null)}, children {pair[0].IsMultiGrabChild}/{pair[1].IsMultiGrabChild}; " + string.Join(" || ", setupEx.Select(Short)));
                yield break;
            }
            Info(tag + ": formed", $"'{pair[0].name}' + '{pair[1].name}' ({pair[0].multiGrabProfile.name})");
            logged.Clear();
            Destroy(pair[0].gameObject);
            yield return null;
            yield return null;
            var ex = Exceptions();
            bool asQuest = ex.Count >= 1 && ex.All(l => l.message.StartsWith("NullReferenceException")
                                                     && FirstGameFrame(l.stack).Contains("Footlong.Throwable.Throw")
                                                     && l.stack.Contains("MultiGrabInstance.Dissolve"));
            if (ex.Count == 0)
                Info(tag + ": no exception (the dying child still had a Rigidbody)", "the NRE needs the child's VirtualRigidbody destroyed first; component order decides, on Quest too");
            else
                Check(tag + ": the exception is the Quest build's own NRE in Throwable.Throw (no guard at 0x4C8F3D8), nothing else",
                      asQuest, string.Join(" || ", ex.Select(Short)));
            // Dissolve's first loop (RemovedFromMultiGrab for every child, 0x4C8F7D8) runs before the loop that throws
            Check(tag + ": the surviving item left the multi-grab (Dissolve's first loop runs before the throwing Throw loop)",
                  pair[1] != null && !pair[1].IsMultiGrabChild, pair[1] != null ? $"IsMultiGrabChild {pair[1].IsMultiGrabChild}" : "destroyed");
        }
    }
}
