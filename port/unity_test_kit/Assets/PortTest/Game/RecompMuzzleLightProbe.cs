using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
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
    // With -muzzle-light-tiny or -muzzle-light-dark (selftest.py's muzzlelighttiny and muzzlelightdark) the light is on
    // as without a switch, and in every lit render its range is 0.01 m (tiny) or its intensity 0.0001 (dark): checked in
    // flash and direct; switch also checks PortMuzzleLight.Read for both names and that Tiny and Dark are this command
    // line's.
    // -porttest-muzzlelight-facility: the probe waits for a Facility level that is playing (Facility.Run, the level
    // generated, the player spawned) instead of the first scene with a MuzzleFlashManager, so the light comes on in the
    // Facility (start with -porttest-facility: the first level of a campaign run; up to 480 s).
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
        float litIntensity, litRange, litMinIntensity, litMinRange;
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
                litMinIntensity = Mathf.Min(litMinIntensity, light.intensity);
                litMinRange = Mathf.Min(litMinRange, light.range);
            }
        }

        // the switches' own expectation for the lit renders (true when no switch is given)
        bool AsSwitched(out string what)
        {
            bool ok = true;
            var parts = new List<string>();
            if (PortMuzzleLight.Tiny && !PortMuzzleLight.Off)
            {
                ok &= litRenders > 0 && Mathf.Abs(litRange - PortMuzzleLight.TinyRange) < 1e-4f && Mathf.Abs(litMinRange - PortMuzzleLight.TinyRange) < 1e-4f;
                parts.Add($"tiny: range {litMinRange:0.###} to {litRange:0.###} in the lit renders, want {PortMuzzleLight.TinyRange}");
            }
            if (PortMuzzleLight.Dark && !PortMuzzleLight.Off)
            {
                ok &= litRenders > 0 && Mathf.Abs(litIntensity - PortMuzzleLight.DarkIntensity) < 1e-6f && Mathf.Abs(litMinIntensity - PortMuzzleLight.DarkIntensity) < 1e-6f;
                parts.Add($"dark: intensity {litMinIntensity:0.######} to {litIntensity:0.######} in the lit renders, want {PortMuzzleLight.DarkIntensity}");
            }
            what = parts.Count == 0 ? "" : "; " + string.Join("; ", parts.ToArray());
            return ok;
        }

        // -porttest-time-scale x (selftest.py's RETUBED_SELFTEST_TIME_SCALE): the wait for the scene is x times as long
        static float TimeScale()
        {
            var args = Environment.GetCommandLineArgs();
            int i = Array.FindIndex(args, a => string.Equals(a, "-porttest-time-scale", StringComparison.OrdinalIgnoreCase));
            float x;
            return i >= 0 && i + 1 < args.Length && float.TryParse(args[i + 1], System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out x) && x >= 1f
                ? Mathf.Min(x, 100f) : 1f;
        }

        static bool Given(string name) => Array.Exists(Environment.GetCommandLineArgs(), a => string.Equals(a, name, StringComparison.OrdinalIgnoreCase));

        static bool FacilityPlaying()
        {
            if (Facility.Run == null) return false;
            var gen = FindFirstObjectByType<Footlong.PCG.GridLevelGenerator>();
            var fac = FindFirstObjectByType<Facility>();
            if (gen == null || !gen.DoneGenerating || fac == null) return false;
            var spawned = typeof(Facility).GetField("doneSpawningPlayer", BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public);
            return spawned == null || Convert.ToBoolean(spawned.GetValue(fac));
        }

        void OnRequested(Vector3 p, float intensity, float radius, float duration) => reports.Add(new Vector4(intensity, radius, duration, Time.frameCount));

        void ResetCounts()
        {
            renders = litRenders = 0;
            litIntensity = litRange = 0f;
            litMinIntensity = litMinRange = float.MaxValue;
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
            Check("test switches",
                PortMuzzleLight.Read(new[] { "x.exe", "-Muzzle-Light-Tiny" }, PortMuzzleLight.TinySwitch) && PortMuzzleLight.Read(new[] { "-muzzle-light-dark" }, PortMuzzleLight.DarkSwitch)
                && !PortMuzzleLight.Read(new[] { "-muzzle-light-tiny" }, PortMuzzleLight.DarkSwitch) && !PortMuzzleLight.Read(new[] { "-muzzle-light" }, PortMuzzleLight.TinySwitch)
                && PortMuzzleLight.Tiny == Given(PortMuzzleLight.TinySwitch) && PortMuzzleLight.Dark == Given(PortMuzzleLight.DarkSwitch),
                $"Read as expected; Tiny {PortMuzzleLight.Tiny}, Dark {PortMuzzleLight.Dark}");

            bool facility = Given("-porttest-muzzlelight-facility");
            float t0 = Time.realtimeSinceStartup, wait = (facility ? 480f : 90f) * TimeScale();
            if (facility) Log("waiting for a Facility level that is playing (-porttest-muzzlelight-facility)");
            MuzzleFlashManager mgr = null;
            while (Time.realtimeSinceStartup - t0 < wait)
            {
                if (Singleton<Player>.I != null && (!facility || FacilityPlaying()) && (mgr = FindFirstObjectByType<MuzzleFlashManager>()) != null) break;
                mgr = null;
                yield return null;
            }
            if (mgr == null) { Check("scene", false, $"no MuzzleFlashManager{(facility ? " in a playing Facility level" : "")} in {wait:0} s"); Log($"{passed} passed, {failed} failed"); yield break; }
            if (facility) yield return new WaitForSecondsRealtime(5f);   // the level settles (as CombatProbe waits)
            yield return new WaitForSecondsRealtime(3f);
            light = typeof(MuzzleFlashManager).GetField("light", BindingFlags.Instance | BindingFlags.NonPublic)?.GetValue(mgr) as Light;
            Check("scene", light != null, light != null ? $"light '{light.name}' in scene '{mgr.gameObject.scene.name}', {light.type}, baking {light.bakingOutput.lightmapBakeType}, shadows {light.shadows}, render mode {light.renderMode}, culling mask 0x{light.cullingMask:X}, rendering layers 0x{light.renderingLayerMask:X}, cookie {(light.cookie != null ? light.cookie.name : "none")}" : "the manager has no light");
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
                bool switched = AsSwitched(out string sw);
                Check("flash", shown >= 2 && reported && (off ? litRenders == 0 : litRenders > 0) && switched,
                    $"flash and smoke objects shown {shown}; reported {Reports()} (want intensity {wantI:0.###}, radius {wantR:0.##}, 0.05 s); " +
                    $"{renders} renders, lit in {litRenders}{(litRenders > 0 ? $", up to intensity {litIntensity:0.###}, range {litRange:0.##}" : "")}{sw}");
                yield return new WaitForSecondsRealtime(1.5f);   // the pooled objects recycle (smoke 0.1 s, flash 0.05 s)
                profile.ReleaseAllPrefabs();
            }

            // ---- direct: every other caller's path
            ResetCounts();
            mgr.CreateLightFlash(anchor.position, Color.white, wantI, wantR, 0.05f);
            yield return Settle();
            bool directSwitched = AsSwitched(out string dsw);
            Check("direct", reports.Count == 1 && (off ? litRenders == 0 : litRenders > 0) && directSwitched,
                $"reported {Reports()}; {renders} renders, lit in {litRenders}{dsw}");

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

            // ---- picture (only with -porttest-muzzlelight-picture <folder>): the ambient particles lit by the light
            string pictureDir = Arg("-porttest-muzzlelight-picture");
            if (pictureDir != null) yield return Picture(mgr, head, anchor.position, wantI, wantR, pictureDir);

            Destroy(anchor.gameObject);
            Log($"{passed} passed, {failed} failed");
        }

        static string Arg(string name)
        {
            var args = Environment.GetCommandLineArgs();
            int i = Array.FindIndex(args, a => string.Equals(a, name, StringComparison.OrdinalIgnoreCase));
            return i >= 0 && i + 1 < args.Length ? args[i + 1] : null;
        }

        const string ScatteringShader = "Shader Graphs/ParticleScattering";   // the ambient particles (port/REPAIRS.md #577)

        static string PathOf(Transform t)
        {
            var parts = new List<string>();
            for (; t != null; t = t.parent) parts.Insert(0, t.name);
            return string.Join("/", parts.ToArray());
        }

        // The ambient particles (the game's particle shader that lights per vertex, the one repair #577 changes) frozen in a
        // fixed state, the light on at the probe's spot for a long time, and two pictures from the head's view
        // (muzzle_picture_a.png, _b.png, one frame apart: their difference is this run's noise). The same command on
        // content without the repair and with it gives the before / after pair to compare.
        IEnumerator Picture(MuzzleFlashManager mgr, Transform head, Vector3 at, float intensity, float radius, string dir)
        {
            var found = new List<ParticleSystem>();
            foreach (var r in FindObjectsByType<ParticleSystemRenderer>(FindObjectsSortMode.None))
            {
                if (r == null || !r.enabled || !r.gameObject.activeInHierarchy || r.sharedMaterial == null || r.sharedMaterial.shader == null) continue;
                if (r.sharedMaterial.shader.name != ScatteringShader) continue;
                var ps = r.GetComponent<ParticleSystem>();
                if (ps == null) continue;
                found.Add(ps);
                Log($"picture: ambient particles '{PathOf(ps.transform)}' (scene '{ps.gameObject.scene.name}', material '{r.sharedMaterial.name}'), " +
                    $"{Vector3.Distance(ps.transform.position, head.position):0.0} m from the head, {ps.particleCount} particles");
            }
            if (found.Count == 0) { Check("picture", false, "no active particle system with " + ScatteringShader + " in the scene"); yield break; }
            foreach (var ps in found)
            {
                ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
                ps.useAutoRandomSeed = false;
                ps.randomSeed = 577;
                ps.Simulate(4f, true, true, false);
                ps.Pause(true);
            }
            mgr.CreateLightFlash(at, Color.white, intensity, radius, 100000f);     // stays at full strength for the pictures
            yield return Frames(5);
            Camera main = Camera.main;
            if (main == null) { Check("picture", false, "no main camera"); yield break; }
            var go = new GameObject("PortTest.MuzzlePicture");
            var cam = go.AddComponent<Camera>();
            cam.CopyFrom(main);
            cam.enabled = false;
            cam.transform.SetPositionAndRotation(head.position, head.rotation);
            var rt = new RenderTexture(1024, 1024, 24, RenderTextureFormat.ARGB32);
            var shots = new List<byte[]>();
            var pixels = new List<Color32[]>();
            for (int k = 0; k < 2; k++)
            {
                cam.targetTexture = rt;
                var req = new RenderPipeline.StandardRequest();
                if (RenderPipeline.SupportsRenderRequest(cam, req)) { req.destination = rt; RenderPipeline.SubmitRenderRequest(cam, req); }
                else cam.Render();
                var prev = RenderTexture.active;
                RenderTexture.active = rt;
                var tex = new Texture2D(rt.width, rt.height, TextureFormat.RGBA32, false);
                tex.ReadPixels(new Rect(0, 0, rt.width, rt.height), 0, 0);
                tex.Apply();
                RenderTexture.active = prev;
                pixels.Add(tex.GetPixels32());
                shots.Add(tex.EncodeToPNG());
                Destroy(tex);
                yield return null;
            }
            Directory.CreateDirectory(dir);
            File.WriteAllBytes(Path.Combine(dir, "muzzle_picture_a.png"), shots[0]);
            File.WriteAllBytes(Path.Combine(dir, "muzzle_picture_b.png"), shots[1]);
            double sum = 0; int max = 0;
            for (int i = 0; i < pixels[0].Length; i++)
            {
                var a = pixels[0][i]; var b = pixels[1][i];
                int d = System.Math.Max(System.Math.Abs(a.r - b.r), System.Math.Max(System.Math.Abs(a.g - b.g), System.Math.Abs(a.b - b.b)));
                sum += d; if (d > max) max = d;
            }
            Destroy(go); rt.Release(); Destroy(rt);
            Check("picture", true, $"{found.Count} ambient particle systems frozen (seed 577, 4 s), light on at the probe's spot; " +
                  $"muzzle_picture_a.png and _b.png in {dir}; their difference (this run's noise): mean {sum / pixels[0].Length:0.###}, max {max} of 255");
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
