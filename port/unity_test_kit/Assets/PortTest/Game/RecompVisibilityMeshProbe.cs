using System;
using System.Collections;
using System.Reflection;
using UnityEngine;
using UnityEngine.Rendering;

namespace PortTest
{
    // -porttest-vismesh (desktop): RecompVisibilityMesh (port/REPAIRS.md #578) and the URP code it relies on.
    //   switch          -pcvr-visibility-mesh on keeps URP's lens mesh, anything else turns it off
    //   URP gate        XRSystem.SetUseVisibilityMesh(bool) and GetUseVisibilityMesh(), XRPass.hasValidVisibleMesh, and
    //                   XRSRPSettings.useVisibilityMesh are where this code expects them
    //   this start      URP's flag is off from boot (on with the switch)
    //   round trip      the flag set on and off again reads back each time, and ends as this start wants it
    //   shaders         the uber post and final post shaders in the build have their lens mesh passes (UberPostXR,
    //                   FinalPostXR), so the draw this turns off was not a missing pass
    //   no headset      without an XR display the eye line says so and nothing else is logged
    // Logs "[PortTest] vismesh: <check>: PASS|FAIL ..." and "[PortTest] vismesh: N passed, M failed".
    public sealed class RecompVisibilityMeshProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-vismesh") < 0) return;
            var go = new GameObject("PortTest.RecompVisibilityMeshProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<RecompVisibilityMeshProbe>();
        }

        int passed, failed;

        void Check(string name, bool ok, string detail)
        {
            if (ok) passed++; else failed++;
            Debug.Log($"[PortTest] vismesh: {name}: {(ok ? "PASS" : "FAIL")} ({detail})");
        }

        static IEnumerator Seconds(float s)
        {
            float t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < s) yield return null;
        }

        static string PassText(string shaderName, string pass)
        {
            var sh = Shader.Find(shaderName);
            if (sh == null) return null;
            var m = new Material(sh);
            try { return m.FindPass(pass) >= 0 ? $"{pass} at {m.FindPass(pass)} of {m.passCount}" : null; }
            finally { Destroy(m); }
        }

        IEnumerator Start()
        {
            yield return Seconds(3f);   // the Hub settles

            Check("switch: on keeps URP's lens mesh, anything else turns it off",
                !RecompVisibilityMesh.ParseSwitch(new[] { "game.exe", "-pcvr-visibility-mesh", "on" }) && !RecompVisibilityMesh.ParseSwitch(new[] { "-PCVR-Visibility-Mesh", "ON" })
                && RecompVisibilityMesh.ParseSwitch(new[] { "game.exe" }) && RecompVisibilityMesh.ParseSwitch(new[] { "-pcvr-visibility-mesh", "off" })
                && RecompVisibilityMesh.ParseSwitch(new[] { "-pcvr-visibility-mesh" }) && RecompVisibilityMesh.ParseSwitch(null),
                $"this run: enabled {RecompVisibilityMesh.Enabled}");

            const BindingFlags S = BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic;
            var core = typeof(XRSRPSettings).Assembly;
            var sys = core.GetType("UnityEngine.Experimental.Rendering.XRSystem", false);
            var pass = core.GetType("UnityEngine.Experimental.Rendering.XRPass", false);
            bool gate = sys?.GetMethod("SetUseVisibilityMesh", S, null, new[] { typeof(bool) }, null) != null
                && sys.GetMethod("GetUseVisibilityMesh", S, null, Type.EmptyTypes, null)?.ReturnType == typeof(bool)
                && pass?.GetProperty("hasValidVisibleMesh", BindingFlags.Instance | BindingFlags.Public) != null
                && typeof(XRSRPSettings).GetProperty("useVisibilityMesh", BindingFlags.Static | BindingFlags.Public)?.CanWrite == true;
            Check("URP gate: the methods and properties are where this code expects them", gate,
                $"XRSystem {(sys != null)}, XRPass {(pass != null)}, assembly {core.GetName().Name} {core.GetName().Version}");

            bool? now = RecompVisibilityMesh.ReadInternal();
            bool want = !RecompVisibilityMesh.Enabled;
            Check("this start: URP's flag as the switch wants it from boot", now == want && RecompVisibilityMesh.Applied == RecompVisibilityMesh.Enabled,
                $"flag {now?.ToString() ?? "not readable"}, wanted {want}, applied {RecompVisibilityMesh.Applied}, state '{RecompVisibilityMesh.State}'");

            string on = RecompVisibilityMesh.SetInternal(true);
            bool? readOn = RecompVisibilityMesh.ReadInternal();
            string back = RecompVisibilityMesh.SetInternal(want);
            bool? readBack = RecompVisibilityMesh.ReadInternal();
            Check("round trip: set on, then back, each read back", on == null && readOn == true && back == null && readBack == want,
                $"on: {on ?? "ok"} read {readOn}, back: {back ?? "ok"} read {readBack}");

            string uber = PassText("Hidden/Universal Render Pipeline/UberPost", "UberPostXR");
            string final = PassText("Hidden/Universal Render Pipeline/FinalPost", "FinalPostXR");
            Check("shaders: the uber post and final post have their lens mesh passes in the build", uber != null && final != null,
                $"uber {uber ?? "missing"}, final {final ?? "missing"}");

            bool xr = RecompRuntime.ActiveDisplay() != null;
            if (xr) Debug.Log("[PortTest] vismesh: no headset: SKIP (an XR display is running, its eye line: " + RecompVisibilityMesh.EyesText() + ")");
            else Check("no headset: the eye line says so and no XR eyes line was logged",
                RecompVisibilityMesh.EyesText() == "no XR display" && RecompVisibilityMesh.LastEyes == null,
                $"eyes '{RecompVisibilityMesh.EyesText()}', last logged '{RecompVisibilityMesh.LastEyes ?? "none"}'");

            Debug.Log($"[PortTest] vismesh: {passed} passed, {failed} failed");
        }
    }
}
