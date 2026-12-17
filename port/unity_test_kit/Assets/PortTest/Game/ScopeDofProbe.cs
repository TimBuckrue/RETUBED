using System;
using System.Collections;
using System.IO;
using System.Linq;
using Footlong;
using UnityEngine;

namespace PortTest
{
    // -porttest-scopedof (desktop, Hub): the spectator's Depth of Field while the player looks through a magnified scope
    // (RecompSpectatorFx "scope view", 0.2.15). The Scope_GhostDR_1_4x (1-4x) is spawned the way scopezoom does it and held
    // still with its ocular lens on the head's axis at the scope's eye relief, so the game's scope camera renders its
    // picture (Scope.IsRendering). The spectator (on, smoothness 0, rectilinear lens) is captured at 960 px wide, time
    // frozen:
    //   S1 the scope renders its picture and its lens is on the spectator picture
    //   S2 Depth of Field on, looking through: the lens region is as sharp as with Depth of Field off (Laplacian sharpness
    //      at least 0.9 of it, mean difference at most 2/255) and the effect reports the scope view
    //   S3 scope lowered and turned aside (not looked through): after the hold, Depth of Field is back (the effect is on
    //      and the picture differs from Depth of Field off)
    // With -porttest-no-scope-dof-off (the before run) S2 fails: the lens picture is blurred like the scope body.
    // Logs "[PortTest] scopedof: <check>: PASS|FAIL ..." and "[PortTest] scopedof: N passed, M failed"; pictures in the
    // -porttest-content folder (porttest_scopedof_*.png).
    public sealed class ScopeDofProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-scopedof") < 0) return;
            var go = new GameObject("PortTest.ScopeDofProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<ScopeDofProbe>();
        }

        const string ItemName = "Scope_GhostDR_1_4x";
        int passed, failed;
        string outDir;

        static void Log(string s) => Debug.Log("[PortTest] scopedof: " + s);

        void Check(string name, bool ok, string detail)
        {
            if (ok) passed++; else failed++;
            Log($"{name}: {(ok ? "PASS" : "FAIL")} ({detail})");
        }

        static IEnumerator Frames(int n) { for (int i = 0; i < n; i++) yield return null; }

        static IEnumerator Seconds(float s) { float t = Time.realtimeSinceStartup; while (Time.realtimeSinceStartup - t < s) yield return null; }

        // the scope's pose this frame (null = left alone)
        Transform scopeRoot, ocular, eye;
        float relief;
        bool lowered;

        void LateUpdatePlace()
        {
            if (scopeRoot == null || ocular == null || eye == null) return;
            // the ocular lens on the head's axis at eye relief, facing the way the head looks; lowered: 0.2 m down,
            // 0.4 m ahead, turned 90 degrees (not looked through)
            Quaternion want = lowered ? eye.rotation * Quaternion.Euler(0f, 90f, 0f) : eye.rotation;
            Vector3 at = lowered ? eye.position + eye.forward * 0.4f - eye.up * 0.2f : eye.position + eye.forward * relief;
            Quaternion rel = Quaternion.Inverse(scopeRoot.rotation) * ocular.rotation;
            scopeRoot.rotation = want * Quaternion.Inverse(rel);
            scopeRoot.position += at - ocular.position;
        }

        void Update() => LateUpdatePlace();   // before Scope_ScopeCamera.LateUpdate picks the scope to render

        IEnumerator Start()
        {
            var args = Environment.GetCommandLineArgs();
            int ci = Array.IndexOf(args, "-porttest-content");
            outDir = ci >= 0 && ci + 1 < args.Length ? args[ci + 1] : Application.persistentDataPath;
            Log($"test switch -porttest-no-scope-dof-off: {RecompSpectatorFx.ProbeNoScopeDofOff}");

            float t0 = Time.realtimeSinceStartup;
            Player player = null;
            while (Time.realtimeSinceStartup - t0 < 120f)
            {
                player = Singleton<Player>.I;
                if (player != null && player.Head != null && Scope_MainCamera.instance != null && Scope_ScopeCamera.instance != null) break;
                yield return null;
            }
            if (player == null || player.Head == null || Scope_MainCamera.instance == null || Scope_ScopeCamera.instance == null)
            {
                Check("setup: player, head, and the game's scope cameras", false, $"player {player != null}, main {Scope_MainCamera.instance != null}, scope camera {Scope_ScopeCamera.instance != null} within 120 s");
                Log($"{passed} passed, {failed} failed");
                yield break;
            }
            if (UnityEngine.XR.XRSettings.isDeviceActive)
            {
                Check("setup: no headset", false, "an XR device is active: this probe places the scope itself");
                Log($"{passed} passed, {failed} failed");
                yield break;
            }
            DesktopRig.Apply(player);
            eye = Scope_MainCamera.instance.transform;

            var s = RecompSettings.Current;
            s.spectator = true; s.smoothness = 0f; s.lens = (int)RecompSettings.Lens.Rectilinear; s.depthOfField = true;
            s.bloom = false; s.chromaticAberration = false; s.filmGrain = false; s.motionBlurMode = 0; s.cameraShake = false;
            RecompSettings.NotifyChanged();
            t0 = Time.realtimeSinceStartup;
            while ((RecompSpectatorCamera.Instance == null || RecompSpectatorCamera.Instance.Camera == null || !RecompSpectatorCamera.Instance.Camera.enabled)
                   && Time.realtimeSinceStartup - t0 < 20f) yield return null;
            var spec = RecompSpectatorCamera.Instance;
            var fx = spec != null ? spec.GetComponent<RecompSpectatorFx>() : null;
            var lens = spec != null ? spec.GetComponent<RecompSpectatorLens>() : null;
            if (spec == null || fx == null || lens == null)
            {
                Check("setup: spectator camera, effects, and lens", false, $"spectator {spec != null}, fx {fx != null}, lens {lens != null}");
                Log($"{passed} passed, {failed} failed");
                yield break;
            }

            var def = Footlong.Content.ContentLoadManager.GetAssetsOfType<Footlong.Content.ItemDef>()
                .FirstOrDefault(d => d != null && string.Equals(d.name, ItemName, StringComparison.OrdinalIgnoreCase));
            if (def == null) { Check($"setup: {ItemName} in the content", false, "no ItemDef"); Log($"{passed} passed, {failed} failed"); yield break; }
            var run = Items.SpawnItemAsync(def, eye.position + eye.forward * 0.5f, eye.rotation);
            t0 = Time.realtimeSinceStartup;
            while (!run.GetAwaiter().IsCompleted && Time.realtimeSinceStartup - t0 < 60f) yield return null;
            GameObject go = null;
            try { if (run.GetAwaiter().IsCompleted) go = run.GetAwaiter().GetResult(); }
            catch (Exception e) { Log($"SpawnItemAsync threw {e.GetType().Name}: {e.Message}"); }
            var scope = go != null ? go.GetComponentInChildren<Scope>(true) : null;
            if (scope == null || scope.lensRendererOcular == null)
            {
                Check($"setup: {ItemName} spawned with its ocular lens", false, $"object {go != null}, scope {scope != null}");
                Log($"{passed} passed, {failed} failed");
                yield break;
            }
            foreach (var rb in go.GetComponentsInChildren<Rigidbody>(true)) { rb.isKinematic = true; rb.useGravity = false; }
            scopeRoot = go.transform;
            ocular = scope.lensRendererOcular.transform;
            relief = Mathf.Clamp(scope.GetEyeReliefOcular(), 0.03f, 0.15f);
            lowered = false;

            var target = new RenderTexture(960, Mathf.Clamp(Mathf.RoundToInt(960f * Screen.height / Mathf.Max(1, Screen.width)), 360, 960), 24,
                RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB) { name = "PortTest scopedof capture", antiAliasing = RecompProbe.PipelineMsaa() };
            target.Create();
            float timeScale = Time.timeScale > 0f ? Time.timeScale : 1f;
            Time.timeScale = 0f;
            yield return Seconds(1.0f);

            // S1: looked through, lens on the picture
            var cam = spec.Camera;
            Vector3 vc = cam.WorldToViewportPoint(ocular.position);
            float rWorld = Mathf.Max(0.002f, scope.ocularDiameter * 0.0005f);
            Vector3 ve = cam.WorldToViewportPoint(ocular.position + cam.transform.right * rWorld);
            int W = target.width, H = target.height;
            float rPx = Mathf.Abs(ve.x - vc.x) * W;
            var lensRect = Square(vc.x * W, vc.y * H, 0.5f * rPx, W, H);
            Check("S1 the scope renders its picture and its lens is on the spectator picture", scope.IsRendering && vc.z > 0f && rPx >= 20f && lensRect.width >= 10,
                $"IsRendering {scope.IsRendering}, eye relief {relief:0.000} m, lens at viewport ({vc.x:0.00}, {vc.y:0.00}) {vc.z:0.000} m, radius {rPx:0} px of {W}x{H}, region {lensRect}");

            // S2: Depth of Field on vs off while looking through
            Texture2D on = null, off = null;
            yield return Capture(lens, target, t => on = t);
            bool viewOn = fx.ScopeView;
            float blendOn = fx.ScopeBlend;
            SetDof(false);
            yield return Seconds(0.3f);
            yield return Capture(lens, target, t => off = t);
            SetDof(true);
            Save(on, "porttest_scopedof_lens_dof_on.png");
            Save(off, "porttest_scopedof_lens_dof_off.png");
            float shOn = Sharpness(on, lensRect), shOff = Sharpness(off, lensRect), md = MeanDiff(on, off, lensRect);
            Check("S2 looking through the scope with Depth of Field on: the lens picture is as sharp as with it off",
                shOff > 0f && shOn >= 0.9f * shOff && md <= 2f,
                $"lens sharpness {shOn:0.00} (Depth of Field off {shOff:0.00}, ratio {(shOff > 0f ? shOn / shOff : 0f):0.00}), mean difference {md:0.00}/255; " +
                $"scope view {viewOn}, blend {blendOn:0.00}, '{fx.ScopeViewName}'");

            // S3: lowered, after the hold Depth of Field is back
            lowered = true;
            yield return Seconds(1.0f);
            Texture2D lowOn = null, lowOff = null;
            yield return Capture(lens, target, t => lowOn = t);
            bool viewLow = fx.ScopeView, renderingLow = scope.IsRendering;
            float blendLow = fx.ScopeBlend;
            SetDof(false);
            yield return Seconds(0.3f);
            yield return Capture(lens, target, t => lowOff = t);
            SetDof(true);
            Save(lowOn, "porttest_scopedof_lowered_dof_on.png");
            Save(lowOff, "porttest_scopedof_lowered_dof_off.png");
            var full = new RectInt(0, 0, W, H);
            float mdLow = MeanDiff(lowOn, lowOff, full);
            int differing = CountDiff(lowOn, lowOff);
            Check("S3 scope lowered: Depth of Field is back (the picture differs from Depth of Field off)",
                !renderingLow && !viewLow && blendLow == 0f && differing > W * H / 100,
                $"IsRendering {renderingLow}, scope view {viewLow}, blend {blendLow:0.00}, pixels differing {differing} of {W * H}, mean difference {mdLow:0.00}/255, " +
                $"sharpness on {Sharpness(lowOn, full):0.00} vs off {Sharpness(lowOff, full):0.00}");

            Time.timeScale = timeScale;
            scopeRoot = null;
            if (go != null) Destroy(go);
            target.Release();
            Destroy(target);
            Log($"{passed} passed, {failed} failed");
        }

        static void SetDof(bool on)
        {
            RecompSettings.Current.depthOfField = on;
            RecompSettings.NotifyChanged();
        }

        static RectInt Square(float cx, float cy, float half, int w, int h)
        {
            int x0 = Mathf.Clamp(Mathf.RoundToInt(cx - half), 1, w - 2), x1 = Mathf.Clamp(Mathf.RoundToInt(cx + half), 1, w - 2);
            int y0 = Mathf.Clamp(Mathf.RoundToInt(cy - half), 1, h - 2), y1 = Mathf.Clamp(Mathf.RoundToInt(cy + half), 1, h - 2);
            return new RectInt(x0, y0, Mathf.Max(0, x1 - x0), Mathf.Max(0, y1 - y0));
        }

        IEnumerator Capture(RecompSpectatorLens lens, RenderTexture target, Action<Texture2D> done)
        {
            lens.CaptureTarget = target;
            yield return Frames(3);
            yield return new WaitForEndOfFrame();
            var t = Read(target);
            lens.CaptureTarget = null;
            yield return Frames(2);
            done(t);
        }

        static Texture2D Read(RenderTexture rt)
        {
            RenderTexture src = rt, tmp = null;
            if (rt.antiAliasing > 1)
            {
                tmp = RenderTexture.GetTemporary(rt.width, rt.height, 0, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB);
                Graphics.Blit(rt, tmp);
                src = tmp;
            }
            var prev = RenderTexture.active;
            var tex = new Texture2D(src.width, src.height, TextureFormat.RGBA32, false) { wrapMode = TextureWrapMode.Clamp };
            try
            {
                RenderTexture.active = src;
                tex.ReadPixels(new Rect(0, 0, src.width, src.height), 0, 0, false);
                tex.Apply(false);
            }
            finally
            {
                RenderTexture.active = prev;
                if (tmp != null) RenderTexture.ReleaseTemporary(tmp);
            }
            return tex;
        }

        void Save(Texture2D t, string name)
        {
            try { if (t != null) File.WriteAllBytes(Path.Combine(outDir, name), t.EncodeToPNG()); }
            catch (Exception ex) { Log($"png {name} failed: {ex.Message}"); }
        }

        // mean absolute Laplacian of the gray picture in the region (x 255)
        static float Sharpness(Texture2D t, RectInt r)
        {
            if (t == null) return 0f;
            double s = 0; int n = 0;
            for (int y = Mathf.Max(1, r.yMin); y < Mathf.Min(t.height - 1, r.yMax); y++)
                for (int x = Mathf.Max(1, r.xMin); x < Mathf.Min(t.width - 1, r.xMax); x++)
                {
                    float c = t.GetPixel(x, y).grayscale;
                    float l = 4f * c - t.GetPixel(x - 1, y).grayscale - t.GetPixel(x + 1, y).grayscale - t.GetPixel(x, y - 1).grayscale - t.GetPixel(x, y + 1).grayscale;
                    s += Mathf.Abs(l); n++;
                }
            return n > 0 ? (float)(s / n * 255.0) : 0f;
        }

        static float MeanDiff(Texture2D a, Texture2D b, RectInt r)
        {
            if (a == null || b == null) return 255f;
            double s = 0; int n = 0;
            for (int y = r.yMin; y < r.yMax; y++)
                for (int x = r.xMin; x < r.xMax; x++)
                {
                    Color32 p = a.GetPixel(x, y), q = b.GetPixel(x, y);
                    s += (Mathf.Abs(p.r - q.r) + Mathf.Abs(p.g - q.g) + Mathf.Abs(p.b - q.b)) / 3.0; n++;
                }
            return n > 0 ? (float)(s / n) : 0f;
        }

        static int CountDiff(Texture2D a, Texture2D b)
        {
            if (a == null || b == null || a.width != b.width || a.height != b.height) return -1;
            var pa = a.GetPixels32();
            var pb = b.GetPixels32();
            int count = 0;
            for (int i = 0; i < pa.Length; i++)
                if (Mathf.Max(Mathf.Abs(pa[i].r - pb[i].r), Mathf.Max(Mathf.Abs(pa[i].g - pb[i].g), Mathf.Abs(pa[i].b - pb[i].b))) > 2) count++;
            return count;
        }
    }
}
