using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using Footlong;
using Footlong.Content;
using Footlong.PortCompat;
using UnityEngine;
using UnityEngine.Rendering;

namespace PortTest
{
    // -porttest-muzzlelight (desktop, Hub): the debug switch -no-muzzle-flash (port/REPAIRS.md #573). Run once without
    // the switch and once with it (selftest.py's muzzlelight and muzzlelightoff); the expectations follow
    // PortMuzzleLight.Off. The light's state is read after every camera's render (endCameraRendering), so it is what
    // MuzzleFlashManager.BeginRendering left for that render, whatever order the render callbacks run in.
    //   switch      PortMuzzleLight.Read: the switch alone, among other arguments, in capitals; absent; and Off is what
    //               this start's command line says
    //   idle        no flash: the light is off in every render
    //   flash       the game's own CreateMuzzleFlash with the shared profile MuzzleVFX_Default at the derringer's .357
    //               strengths (smoke 0.24, flash 0.30): the flash and the smoke objects are made and shown in both runs;
    //               the light flash asked for is reported (intensity -0.2 + 2.2 x 0.30, radius 24 x 0.30, 0.05 s); the
    //               light is on in at least one render without the switch, in none with it
    //   direct      CreateLightFlash with the same values (the path of every other caller): the same
    //   small       a .22-like flash (intensity below 0): reported, and no light in either run (the game's own check)
    //   forced      the light switched on from outside with no flash: off in every render in both runs (the game's
    //               BeginRendering switches it off when no flash is left; with the switch, the hold-off does)
    // Logs "[PortTest] muzzlelight: <check>: PASS|FAIL (...)" and "[PortTest] muzzlelight: N passed, M failed".
    public sealed class RecompMuzzleLightProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-muzzlelight") < 0) return;
            var go = new GameObject("PortTest.MuzzleLightProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<RecompMuzzleLightProbe>();
        }

        const string Profile = "extref://footlong.base/MuzzleVFX_Default";
        const float Smoke = 0.24f, Flash = 0.30f;               // the .357 Magnum JSP 158gr from the derringer's 82.6 mm barrel
        int passed, failed;
        Light light;
        int renders, litRenders;
        float litIntensity, litRange;
        readonly List<Vector4> reports = new List<Vector4>();   // (intensity, radius, duration, frame)

        static void Log(string s) => Debug.Log("[PortTest] muzzlelight: " + s);

        void Check(string name, bool ok, string detail)
        {
            if (ok) passed++; else failed++;
            Log($"{name}: {(ok ? "PASS" : "FAIL")} ({detail})");
        }

        void OnEnable()
        {
            RenderPipelineManager.endCameraRendering += AfterRender;
            PortMuzzleLight.Requested += OnRequested;
        }

        void OnDisable()
        {
            RenderPipelineManager.endCameraRendering -= AfterRender;
            PortMuzzleLight.Requested -= OnRequested;
        }

        void AfterRender(ScriptableRenderContext ctx, Camera cam)
        {
            if (light == null) return;
            renders++;
            if (light.enabled)
            {
                litRenders++;
                litIntensity = Mathf.Max(litIntensity, light.intensity);
                litRange = Mathf.Max(litRange, light.range);
            }
        }

        void OnRequested(Vector3 p, float intensity, float radius, float duration) => reports.Add(new Vector4(intensity, radius, duration, Time.frameCount));

        void ResetCounts()
        {
            renders = litRenders = 0;
            litIntensity = litRange = 0f;
            reports.Clear();
        }

        static IEnumerator Frames(int n)
        {
            for (int i = 0; i < n; i++) yield return null;
        }

        // at least n frames and at least s seconds: a light flash lasts 0.05 s, however fast the frames come
        static IEnumerator Settle(int n = 20, float s = 0.3f)
        {
            float t = Time.realtimeSinceStartup;
            for (int i = 0; i < n || Time.realtimeSinceStartup - t < s; i++) yield return null;
        }

        IEnumerator Start()
        {
            bool off = PortMuzzleLight.Off;
            Log($"mode: {(off ? "-no-muzzle-flash given: the light must stay off" : "no switch: the game's own light")}");
            bool given = Array.Exists(Environment.GetCommandLineArgs(), a => string.Equals(a, PortMuzzleLight.Switch, StringComparison.OrdinalIgnoreCase));
            Check("switch",
                PortMuzzleLight.Read(new[] { "x.exe", "-no-muzzle-flash" }) && PortMuzzleLight.Read(new[] { "x.exe", "-a", "-NO-MUZZLE-FLASH", "-b" })
                && !PortMuzzleLight.Read(new[] { "x.exe", "-no-muzzle-flashes", "no-muzzle-flash" }) && !PortMuzzleLight.Read(null) && off == given,
                $"Read as expected; Off {off}, on this command line {given}");

            float t0 = Time.realtimeSinceStartup;
            MuzzleFlashManager mgr = null;
            while (Time.realtimeSinceStartup - t0 < 90f)
            {
                if (Singleton<Player>.I != null && (mgr = FindFirstObjectByType<MuzzleFlashManager>()) != null) break;
                yield return null;
            }
            if (mgr == null) { Check("scene", false, "no MuzzleFlashManager in 90 s"); Log($"{passed} passed, {failed} failed"); yield break; }
            yield return new WaitForSecondsRealtime(3f);
            light = typeof(MuzzleFlashManager).GetField("light", BindingFlags.Instance | BindingFlags.NonPublic)?.GetValue(mgr) as Light;
            Check("scene", light != null, light != null ? $"light '{light.name}', {light.type}, baking {light.bakingOutput.lightmapBakeType}, shadows {light.shadows}" : "the manager has no light");
            if (light == null) { Log($"{passed} passed, {failed} failed"); yield break; }

            Transform head = Camera.main != null ? Camera.main.transform : mgr.transform;
            var anchor = new GameObject("PortTest.MuzzleLightAnchor").transform;
            anchor.SetPositionAndRotation(head.position + head.forward * 1.5f, head.rotation);
            float wantI = -0.2f + 2.2f * Flash, wantR = 24f * Flash;

            // ---- idle
            ResetCounts();
            yield return Frames(30);
            Check("idle", renders > 0 && litRenders == 0, $"{renders} renders, lit in {litRenders}");

            // ---- flash: the game's own call with the shared profile
            MuzzleVFXProfile profile = null;
            try { ExternalReference<MuzzleVFXProfile>.Create(Profile).TryGetAsset(out profile); } catch (Exception e) { Log("profile: " + e.Message); }
            if (profile == null) Check("flash", false, "profile not found: " + Profile);
            else
            {
                profile.BeginLoadingAllPrefabs();
                yield return Frames(10);
                ResetCounts();
                mgr.CreateMuzzleFlash(profile, anchor, Smoke, Flash);
                int shown = 0;
                for (int i = 0; i < anchor.childCount; i++) if (anchor.GetChild(i).gameObject.activeInHierarchy) shown++;
                yield return Settle();
                bool reported = reports.Count == 1 && Mathf.Abs(reports[0].x - wantI) < 0.01f && Mathf.Abs(reports[0].y - wantR) < 0.05f && Mathf.Abs(reports[0].z - 0.05f) < 0.001f;
                Check("flash", shown >= 2 && reported && (off ? litRenders == 0 : litRenders > 0),
                    $"flash and smoke objects shown {shown}; reported {Reports()} (want intensity {wantI:0.###}, radius {wantR:0.##}, 0.05 s); " +
                    $"{renders} renders, lit in {litRenders}{(litRenders > 0 ? $", up to intensity {litIntensity:0.###}, range {litRange:0.##}" : "")}");
                yield return new WaitForSecondsRealtime(1.5f);   // the pooled objects recycle (smoke 0.1 s, flash 0.05 s)
                profile.ReleaseAllPrefabs();
            }

            // ---- direct: every other caller's path
            ResetCounts();
            mgr.CreateLightFlash(anchor.position, Color.white, wantI, wantR, 0.05f);
            yield return Settle();
            Check("direct", reports.Count == 1 && (off ? litRenders == 0 : litRenders > 0),
                $"reported {Reports()}; {renders} renders, lit in {litRenders}");

            // ---- small: no light either way
            ResetCounts();
            mgr.CreateLightFlash(anchor.position, Color.white, -0.13f, 0.7f, 0.05f);
            yield return Settle();
            Check("small", reports.Count == 1 && reports[0].x < 0f && litRenders == 0, $"reported {Reports()}; {renders} renders, lit in {litRenders}");

            // ---- forced: switched on from outside, no flash
            yield return Settle();
            ResetCounts();
            light.enabled = true;
            yield return Frames(10);
            Check("forced", renders > 0 && litRenders == 0, $"{renders} renders, lit in {litRenders}; enabled now {light.enabled}");

            Destroy(anchor.gameObject);
            Log($"{passed} passed, {failed} failed");
        }

        string Reports()
        {
            if (reports.Count == 0) return "nothing";
            var parts = new List<string>();
            foreach (var r in reports) parts.Add($"intensity {r.x:0.###}, radius {r.y:0.##}, {r.z:0.###} s");
            return string.Join("; ", parts.ToArray());
        }
    }
}
