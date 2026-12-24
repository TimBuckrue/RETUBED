using System;
using System.Collections;
using System.Reflection;
using System.Runtime.Serialization;
using System.Text;
using UnityEngine;

namespace PortTest
{
    // -porttest-weapons: weapon-handling repairs (port/REPAIRS.md #232, #241, #242, #244, #247) on pure code paths.
    // Each expected value is computed here from the rule read in the machine code (cited per check), not by calling
    // the recovered source, so a wrong lift fails the check:
    //  1. StripperClip.FixedUpdate (#232, 0x4EA3658): the round collider's z size moves toward its original size by
    //     exactly 0.0025 per call (table 0x19AD0B8 = {0.0025, -0.0025}, threshold 0x19AE868 = 0.0025), center z =
    //     original center + (new size - original) * 0.5, and snaps to the original inside 0.0025.
    //  2. Revolver.KeyframeAnimation.GetValue (#241, 0x4E8C940): past the last keyframe -> keyframes[Length - 1].value;
    //     before the first -> keyframes[0].value.
    //  3. RETIRED with repair #242 in game build v200609: MagazineCarrierLifter.ReadAnimation and its Animation / Keyframe
    //     types left the game (the lifter reads FireControlGroup.KnownComponentRelativePositioning). The check now
    //     proves that premise: no ReadAnimation, and _rearwardAnimation / _forwardAnimation of the new type. If
    //     ReadAnimation comes back, it fails and the old check (git history) has to return with the repair.
    //  4. Attachment.ThreadingDeadzoneTurns (#244, 0x4C98468): ThreadedTurns == 0 ? 0.2 : 0.05.
    //  5. CyclicBolt.GetBoltPose (#247, 0x4EE21C4): z = boltUnlockDistance * clamp01(pos / clamp01(unlockDistance /
    //     cycleLength)) for FlapperLock, RotatingBolt and TiltingBolt; rotation Euler(0, 0, a) (rotating) or
    //     Euler(a, 0, 0) (tilting), a = clamp01((n - start) / (end - start)) * boltUnlockRotation degrees.
    // The per-frame gaps of #230 / #231 (magazine release interactions) are checked by the boot logs instead: their
    // NotSupportedException count must be 0 in any level with magazines (boot_w1_stilts had 295,769 and 59,075).
    // Objects that are MonoBehaviours are created uninitialized (no native object): the methods tested only read
    // fields and call Unity on other, real objects. Logs "[PortTest] Weapons: N passed, M failed".
    public sealed class WeaponsProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-weapons") < 0) return;
            var go = new GameObject("PortTest.WeaponsProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<WeaponsProbe>();
        }

        const BindingFlags All = BindingFlags.Instance | BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic;
        int passed, failed;
        readonly StringBuilder failures = new StringBuilder();

        void Check(string what, bool ok, object got = null)
        {
            if (ok) { passed++; return; }
            failed++;
            failures.Append("\n  FAIL ").Append(what).Append(got != null ? " (got " + got + ")" : "");
        }

        static Type T(string name) => Type.GetType(name + ", Footlong");
        static void Set(object o, string field, object v) => o.GetType().GetField(field, All).SetValue(o, v);
        static object Get(object o, string field) => o.GetType().GetField(field, All).GetValue(o);
        static bool Near(float a, float b, float eps = 1e-5f) => Math.Abs(a - b) <= eps;
        static float Clamp01(float x) => x < 0f ? 0f : (x > 1f ? 1f : x);

        void Run(string what, Action a)
        {
            try { a(); }
            catch (Exception e)
            {
                if (e is TargetInvocationException t && t.InnerException != null) e = t.InnerException;
                Check(what, false, e.GetType().Name + ": " + e.Message);
            }
        }

        IEnumerator Start()
        {
            yield return null;
            Run("StripperClip.FixedUpdate", StripperClipStep);
            Run("KeyframeAnimation.GetValue", KeyframeAnimation);
            Run("MagazineCarrierLifter.ReadAnimation retired (#242)", CarrierAnimation);
            Run("Attachment.ThreadingDeadzoneTurns", ThreadingDeadzone);
            Run("CyclicBolt.GetBoltPose", BoltPose);
            Debug.Log("[PortTest] Weapons: " + passed + " passed, " + failed + " failed" + failures);
        }

        void StripperClipStep()
        {
            Type clip = T("Footlong.StripperClip");
            Check("StripperClip type", clip != null);
            if (clip == null) return;
            var holder = new GameObject("PortTest.ClipCollider");
            var box = holder.AddComponent<BoxCollider>();
            object c = FormatterServices.GetUninitializedObject(clip);
            Set(c, "_roundCollider", box);
            Set(c, "_roundColliderOriginalZSize", 0.05f);
            Set(c, "_roundColliderOriginalZCenter", 0.01f);
            MethodInfo fu = clip.GetMethod("FixedUpdate", All);
            float[] starts = { 0.06f, 0.04f, 0.051f };
            foreach (float z0 in starts)
            {
                box.size = new Vector3(0.02f, 0.03f, z0);
                box.center = new Vector3(0.001f, 0.002f, 0.003f);
                fu.Invoke(c, null);
                float d = 0.05f - z0;
                float want = Math.Abs(d) <= 0.0025f ? 0.05f : z0 + (d >= 0f ? 0.0025f : -0.0025f);
                Check("clip z " + z0 + " -> " + want, Near(box.size.z, want) && Near(box.size.x, 0.02f) && Near(box.size.y, 0.03f), box.size.z);
                Check("clip center z " + z0, Near(box.center.z, 0.01f + (want - 0.05f) * 0.5f) && Near(box.center.x, 0.001f), box.center.z);
            }
            Destroy(holder);
        }

        void KeyframeAnimation()
        {
            Type ka = T("Footlong.Revolver+KeyframeAnimation"), kf = T("Footlong.Revolver+KeyframeAnimation+Keyframe");
            Check("KeyframeAnimation types", ka != null && kf != null);
            if (ka == null || kf == null) return;
            Array keys = Array.CreateInstance(kf, 3);
            float[,] kv = { { 0f, 0.1f }, { 0.5f, 0.4f }, { 0.8f, 0.7f } };
            for (int i = 0; i < 3; i++) keys.SetValue(Activator.CreateInstance(kf, kv[i, 0], kv[i, 1]), i);
            object anim = Activator.CreateInstance(ka, keys);
            MethodInfo gv = ka.GetMethod("GetValue", All);
            float past = (float)gv.Invoke(anim, new object[] { 0.9f });
            Check("GetValue past last = last value 0.7", Near(past, 0.7f), past);
            float before = (float)gv.Invoke(anim, new object[] { 0f });
            Check("GetValue before first = first value 0.1", Near(before, 0.1f), before);
        }

        void CarrierAnimation()
        {
            Type lifter = T("Footlong.MagazineCarrierLifter");
            Type known = T("Footlong.FirearmModules.FireControlGroup+KnownComponentRelativePositioning");
            Check("MagazineCarrierLifter and KnownComponentRelativePositioning types", lifter != null && known != null);
            if (lifter == null || known == null) return;
            Check("MagazineCarrierLifter.ReadAnimation is gone (v200609)", lifter.GetMethod("ReadAnimation", All) == null);
            FieldInfo rw = lifter.GetField("_rearwardAnimation", All), fw = lifter.GetField("_forwardAnimation", All);
            Check("_rearwardAnimation / _forwardAnimation are KnownComponentRelativePositioning",
                rw != null && fw != null && rw.FieldType == known && fw.FieldType == known,
                (rw == null ? "null" : rw.FieldType.Name) + " / " + (fw == null ? "null" : fw.FieldType.Name));
        }

        void ThreadingDeadzone()
        {
            Type att = T("Footlong.Attachment");
            Check("Attachment type", att != null);
            if (att == null) return;
            object o = FormatterServices.GetUninitializedObject(att);
            FieldInfo ms = att.GetField("_mountState", All);
            PropertyInfo dz = att.GetProperty("ThreadingDeadzoneTurns", All);
            foreach (float turns in new[] { 0f, 0.3f })
            {
                object state = ms.GetValue(o);
                state.GetType().GetField("ThreadedTurns", All).SetValue(state, turns);
                ms.SetValue(o, state);
                float got = (float)dz.GetValue(o);
                Check("ThreadingDeadzoneTurns(" + turns + ")", Near(got, turns == 0f ? 0.2f : 0.05f, 0f), got);
            }
        }

        void BoltPose()
        {
            Type cb = T("Footlong.FirearmModules.CyclicBolt"), bt = T("Footlong.FirearmModules.CyclicBolt+BoltType");
            Check("CyclicBolt types", cb != null && bt != null);
            if (cb == null || bt == null) return;
            MethodInfo gp = cb.GetMethod("GetBoltPose", All);
            const float unlock = 0.02f, cycle = 0.1f, rot = 10f, start = 0.2f, end = 0.8f, pos = 0.1f;
            float n6 = Clamp01(pos / Clamp01(unlock / cycle));                 // 0.5
            float ang = Clamp01((n6 - start) / (end - start)) * rot;           // 5 degrees
            foreach (string name in new[] { "FlapperLock", "RotatingBolt", "TiltingBolt", "Simple" })
            {
                object b = Activator.CreateInstance(cb);
                Set(b, "type", Enum.Parse(bt, name));
                Set(b, "boltUnlockDistance", unlock); Set(b, "cycleLength", cycle);
                Set(b, "boltUnlockRotation", rot); Set(b, "boltUnlockRotationStart", start); Set(b, "boltUnlockRotationEnd", end);
                var p = (Pose)gp.Invoke(b, new object[] { pos });
                bool moves = name != "Simple";
                Check(name + " z travel", Near(p.position.z, moves ? unlock * n6 : 0f) && Near(p.position.x, 0f) && Near(p.position.y, 0f), p.position);
                Quaternion want = name == "RotatingBolt" ? Quaternion.Euler(0f, 0f, ang)
                                : name == "TiltingBolt" ? Quaternion.Euler(ang, 0f, 0f) : Quaternion.identity;
                Check(name + " rotation", Quaternion.Angle(p.rotation, want) < 0.01f, p.rotation.eulerAngles);
            }
        }
    }
}
