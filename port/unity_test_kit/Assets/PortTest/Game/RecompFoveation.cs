using System;
using System.Collections.Generic;
using System.Linq.Expressions;
using System.Reflection;
using UnityEngine;
using UnityEngine.Experimental.Rendering;
using UnityEngine.Rendering;
using UnityEngine.Rendering.RenderGraphModule;
using UnityEngine.Rendering.Universal;
using UnityEngine.XR;

namespace PortTest
{
    // PORT (wp-recomp) - NOT recovered code: foveated rendering for the PC, the "Foveated Rendering" lever of the
    // "Recomp Graphics" page. Off by default: at Off nothing here touches the frame.
    //
    // What it does: the graphics card shades the middle of what you look at for every pixel and the rest of the picture
    // more coarsely (one shaded value per 2x2 or 4x4 pixels; geometry edges and depth stay at full resolution). With an
    // eye-tracking headset the sharp region follows the eyes ("dynamic"); without one it sits on each lens's optical
    // axis ("fixed"), with wider rings because the eyes move inside it.
    //
    // How (variable rate shading, VK_KHR_fragment_shading_rate through Unity's ShadingRateImage):
    //   - one small image per eye, one texel per tile of 8/16/32 pixels (ShadingRateInfo.imageTileSize), each texel the
    //     shading rate of its tile. The rates are worked out on the CPU from the angle between the tile's view ray and
    //     the gaze ray (a few thousand texels) into a small color mask, and SRP Core's own routine (Vrs.
    //     ColorMaskTextureToShadingRateImageDispatch, a compute shader) writes the image from it when the focus moved.
    //     (The image's format, R8_UInt, cannot be made as an ordinary texture and copied in: tried 2026-12-10.)
    //   - URP 17.3 has no hook to give its own scene passes a shading rate image (only the XR provider's foveation,
    //     which on PC cannot follow the eyes). So a pass of ours, recorded after URP's, attaches the image to the
    //     opaque / skybox / transparent passes URP has just recorded in the render graph (RenderGraphPass.
    //     SetShadingRateImage, reached by reflection: the graph is compiled after recording). Depth prepass, shadows
    //     and post-processing are left at full rate.
    //   - gaze: the XR input device with the EyeTracking characteristic (OpenXR XR_EXT_eye_gaze_interaction; the build
    //     enables the plugin's Eye Gaze Interaction feature), pose in tracking space. Not tracked, no device, or the
    //     "Eye Tracking" lever off: fixed. The eye gaze input itself is only in the session when, at start, this lever
    //     was on and Foveated Rendering was not Off (RecompEyeGaze: a refused eye gaze action costs every controller);
    //     turned on during a session, the eyes are followed from the next start.
    //   - stereo is multi-pass in this build (one render per eye), so each eye has its own image and focus point.
    // Needs a graphics card and driver with per-tile shading rates (ShadingRateInfo.supportsPerImageTile); without it the
    // lever says so and does nothing.
    public static class RecompFoveation
    {
        public static readonly string[] Labels = { "Off", "Low", "Medium", "High" };

        // Degrees from the focus: full rate inside `full`, 2x2 to `half`, 4x4 beyond (2x2 where the card has no 4x4).
        // Tracked: the focus follows the eyes, so the rings are tight. Fixed: the eyes move inside the rings.
        public struct Rings { public float full, half; }
        public static readonly Rings[] Tracked = { default, new Rings { full = 22f, half = 45f }, new Rings { full = 17f, half = 35f }, new Rings { full = 13f, half = 28f } };
        public static readonly Rings[] Fixed = { default, new Rings { full = 38f, half = 58f }, new Rings { full = 30f, half = 48f }, new Rings { full = 24f, half = 40f } };
        // a fast eye movement outruns the tracker by a frame or two: the full-rate ring grows by the angle the gaze
        // moved (times this), and shrinks back over SaccadeDecay seconds
        const float SaccadeGain = 2f, SaccadeMax = 15f, SaccadeDecay = 0.2f;
        const float RefillDegrees = 0.3f;         // the image is rebuilt when the focus moved by more than this
        const float GazeStaleSeconds = 0.25f;     // no tracked sample for this long: fixed

        public static bool Supported { get; private set; }
        public static string SupportNote { get; private set; } = "not checked yet";
        public static bool GazeTracked { get; private set; }
        public static bool GazeDeviceSeen { get; private set; }
        public static int FramesApplied { get; private set; }
        public static int PassesPatchedLastFrame { get; private set; }
        public static string LastPatchedNames { get; private set; } = "";
        public static string LastAllNames { get; private set; } = "";
        public static string LastError { get; private set; }
        // tests: a gaze direction in the head's space (x right, y up, z forward) in place of the tracker's
        public static Vector3? DebugGazeHeadLocal;
        public static bool DebugLogPasses;
        // tests: make the coarse region plain to see (everything outside `full` at 4x4)
        public static bool DebugHarsh;

        sealed class Eye
        {
            public int width, height;            // the pass's size in pixels
            public Vector2Int tiles;
            public bool flipY;
            public Matrix4x4 proj;
            public Vector3[] rays;               // view-space ray of each tile's center
            public Texture2D cpu;
            public RTHandle sri;
            public Vector3 lastFocus;
            public float lastFull = -1f, lastHalf = -1f;
            public bool uploaded;
            public int[] histogram = new int[3];

            public void Release()
            {
                if (cpu != null) UnityEngine.Object.Destroy(cpu);
                sri?.Release();
                sri = null; cpu = null; rays = null; uploaded = false;
            }
        }

        static readonly Eye[] eyes = { new Eye(), new Eye() };
        static FoveationPass pass;
        static bool installed;
        static int level;
        static bool useGaze = true, flipUser;
        static byte rate1, rate2, rate4;
        static Color color1, color2, color4;      // the mask colors SRP Core's conversion reads as 1x1 / 2x2 / 4x4
        static CommandBuffer convert;
        static bool conversionChecked;
        static readonly List<InputDevice> devices = new List<InputDevice>();
        static InputDevice gazeDevice;
        static float devicesAt = -10f, trackedAt = -10f, saccade, lastGazeTime;
        static Vector3 gazeHead = Vector3.forward, prevGazeHead = Vector3.forward;
        static readonly InputFeatureUsage<Quaternion> GazeRotation = new InputFeatureUsage<Quaternion>("gazeRotation");
        static FieldInfo passesField;
        static MethodInfo setSri, setCombiner;
        static PropertyInfo passNameProp;
        static Func<object, string> getPassName;
        static Action<object, TextureHandle, AccessFlags, int, int> callSetSri;
        static Action<object, ShadingRateCombinerStage, ShadingRateCombiner> callSetCombiner;
        static bool singlePassWarned;
        static Camera cachedHead;
        static int cachedHeadFrame = -1;
        static bool reflectionTried, reflectionOk;

        public static string Histogram(int eye) => $"1x1 {eyes[eye].histogram[0]}, 2x2 {eyes[eye].histogram[1]}, 4x4 {eyes[eye].histogram[2]} of {eyes[eye].tiles.x}x{eyes[eye].tiles.y} tiles";
        public static string Describe() => !Supported ? "not available: " + SupportNote
            : level == 0 ? "off" : (GazeTracked ? "following the eyes" : GazeDeviceSeen && useGaze ? "fixed (eyes not tracked right now)"
                : useGaze && !RecompEyeGaze.InSession ? "fixed (eye gaze input not in this session: " + RecompEyeGaze.Status + ")" : "fixed");

        public static void CheckSupport()
        {
            try
            {
                int tile = ShadingRateInfo.imageTileSize.x;
                if (!ShadingRateInfo.supportsPerImageTile) { Supported = false; SupportNote = "this graphics card or driver has no per-tile shading rates"; }
                else if (ShadingRateInfo.imageTileSize.x != ShadingRateInfo.imageTileSize.y || (tile != 8 && tile != 16 && tile != 32))
                { Supported = false; SupportNote = "unexpected tile size " + ShadingRateInfo.imageTileSize; }
                else
                {
                    var sizes = new List<ShadingRateFragmentSize>(ShadingRateInfo.availableFragmentSizes);
                    rate1 = ShadingRateInfo.QueryNativeValue(ShadingRateFragmentSize.FragmentSize1x1);
                    bool has2 = sizes.Contains(ShadingRateFragmentSize.FragmentSize2x2), has4 = sizes.Contains(ShadingRateFragmentSize.FragmentSize4x4);
                    rate2 = has2 ? ShadingRateInfo.QueryNativeValue(ShadingRateFragmentSize.FragmentSize2x2) : rate1;
                    rate4 = has4 ? ShadingRateInfo.QueryNativeValue(ShadingRateFragmentSize.FragmentSize4x4) : rate2;
                    Supported = has2;
                    // the conversion compares with the table's linear colors
                    VrsLut lut = VrsLut.CreateDefault();
                    color1 = lut[ShadingRateFragmentSize.FragmentSize1x1].linear;
                    color2 = has2 ? lut[ShadingRateFragmentSize.FragmentSize2x2].linear : color1;
                    color4 = has4 ? lut[ShadingRateFragmentSize.FragmentSize4x4].linear : color2;
                    SupportNote = has2 ? $"tile {tile} px, format {ShadingRateInfo.graphicsFormat}, rates 1x1={rate1} 2x2={rate2} 4x4={(has4 ? rate4.ToString() : "none")}"
                                       : "the graphics card offers no 2x2 shading rate";
                }
            }
            catch (Exception e) { Supported = false; SupportNote = e.GetType().Name + ": " + e.Message; }
            Debug.Log("[Recomp] foveation: " + (Supported ? "supported, " : "not supported: ") + SupportNote);
        }

        // level 0 = off; called with the settings whenever they change
        public static void Apply(int newLevel, bool eyeTracking, bool flipVertical = false)
        {
            flipUser = flipVertical;
            if (!installed)
            {
                installed = true;
                CheckSupport();
                RenderPipelineManager.beginContextRendering += OnBeginContext;
                RenderPipelineManager.beginCameraRendering += OnBeginCamera;
            }
            newLevel = Mathf.Clamp(newLevel, 0, Labels.Length - 1);
            if (newLevel != level || eyeTracking != useGaze)
                Debug.Log($"[Recomp] foveation: {Labels[newLevel]}, eye tracking {(eyeTracking ? "used when the headset has it" : "not used")}" +
                          $"{(eyeTracking && newLevel > 0 && RecompEyeGaze.Decided && !RecompEyeGaze.InSession ? " (the eye gaze input is not in this session; it is chosen at start: from the next start if the headset has it)" : "")}" +
                          $"{(Supported ? "" : " (no effect: " + SupportNote + ")")}");
            level = newLevel;
            useGaze = eyeTracking;
            if (level == 0) { foreach (var e in eyes) e.Release(); GazeTracked = false; }
        }

        static bool Active => level > 0 && Supported;

        static Camera Head()
        {
            int frame = Time.frameCount;
            if (cachedHeadFrame != frame || cachedHead == null)
            {
                cachedHeadFrame = frame;
                cachedHead = Camera.main;
            }
            var cam = cachedHead;
            return cam != null && cam.isActiveAndEnabled ? cam : null;
        }

        // ------------------------------------------------------------------ gaze
        static void ReadGaze(Camera head)
        {
            float now = Time.unscaledTime;
            if (DebugGazeHeadLocal.HasValue)
            {
                gazeHead = DebugGazeHeadLocal.Value.normalized;
                GazeDeviceSeen = true;
                trackedAt = now;
            }
            else if (useGaze && RecompEyeGaze.InSession && XRSettings.isDeviceActive)
            {
                if (!gazeDevice.isValid && now - devicesAt > 2f)
                {
                    devicesAt = now;
                    InputDevices.GetDevicesWithCharacteristics(InputDeviceCharacteristics.EyeTracking, devices);
                    if (devices.Count > 0)
                    {
                        gazeDevice = devices[0];
                        if (!GazeDeviceSeen) Debug.Log($"[Recomp] foveation: eye tracker '{gazeDevice.name}' found");
                        GazeDeviceSeen = true;
                    }
                }
                if (gazeDevice.isValid && gazeDevice.TryGetFeatureValue(CommonUsages.isTracked, out bool tracked) && tracked
                    && gazeDevice.TryGetFeatureValue(GazeRotation, out Quaternion rot))
                {
                    // the pose is in tracking space, as the head's: into the head's own space
                    Transform origin = head.transform.parent;
                    Vector3 world = origin != null ? origin.TransformDirection(rot * Vector3.forward) : rot * Vector3.forward;
                    Vector3 local = head.transform.InverseTransformDirection(world);
                    // eyes cannot turn further than this from straight ahead: a pose beyond it is not a gaze
                    if (local.z > 0.5f) { gazeHead = local.normalized; trackedAt = now; }
                }
            }
            GazeTracked = now - trackedAt < GazeStaleSeconds && (useGaze || DebugGazeHeadLocal.HasValue);
            float dt = Mathf.Max(1e-4f, now - lastGazeTime);
            lastGazeTime = now;
            saccade = Mathf.Max(0f, saccade - SaccadeMax * dt / SaccadeDecay);
            if (GazeTracked)
            {
                saccade = Mathf.Min(SaccadeMax, Mathf.Max(saccade, Vector3.Angle(prevGazeHead, gazeHead) * SaccadeGain));
                prevGazeHead = gazeHead;
            }
        }

        // ------------------------------------------------------------------ the images
        static void OnBeginContext(ScriptableRenderContext ctx, List<Camera> cams)
        {
            PassesPatchedLastFrame = 0;
            if (!Active) return;
            var head = Head();
            if (head == null) return;
            if (!conversionChecked)
            {
                // SRP Core's conversion exists once the pipeline has made its resources (not yet at boot)
                conversionChecked = true;
                if (!Vrs.IsColorMaskTextureConversionSupported())
                {
                    Supported = false;
                    SupportNote = "the render pipeline's shading-rate conversion is not available in this build";
                    Debug.LogWarning("[Recomp] foveation: " + SupportNote);
                    return;
                }
            }
            try
            {
                ReadGaze(head);
                Rings r = (GazeTracked ? Tracked : Fixed)[level];
                float full = r.full + (GazeTracked ? saccade : 0f), half = Mathf.Max(r.half, full + 6f);
                bool stereo = head.stereoEnabled;
                for (int i = 0; i < (stereo ? 2 : 1); i++)
                {
                    Eye e = eyes[i];
                    if (e.sri == null || e.rays == null) continue;      // sized by the pass, a frame earlier
                    Matrix4x4 proj = stereo ? head.GetStereoProjectionMatrix(i == 0 ? Camera.StereoscopicEye.Left : Camera.StereoscopicEye.Right) : head.projectionMatrix;
                    if (proj != e.proj) { BuildRays(e, proj); e.lastFull = -1f; }
                    // the focus in this eye's view space (-Z forward): the gaze, or the eye's own optical axis
                    Vector3 focus = new Vector3(0f, 0f, -1f);
                    if (GazeTracked)
                    {
                        Matrix4x4 view = stereo ? head.GetStereoViewMatrix(i == 0 ? Camera.StereoscopicEye.Left : Camera.StereoscopicEye.Right) : head.worldToCameraMatrix;
                        focus = view.MultiplyVector(head.transform.TransformDirection(gazeHead)).normalized;
                    }
                    if (e.uploaded && Vector3.Angle(focus, e.lastFocus) < RefillDegrees && Mathf.Abs(full - e.lastFull) < 0.5f && Mathf.Abs(half - e.lastHalf) < 0.5f) continue;
                    Fill(ctx, e, focus, full, half);
                }
            }
            catch (Exception ex)
            {
                if (LastError == null) Debug.LogWarning("[Recomp] foveation: " + ex);
                LastError = ex.GetType().Name + ": " + ex.Message;
            }
        }

        static void BuildRays(Eye e, Matrix4x4 p)
        {
            e.proj = p;
            int tile = ShadingRateInfo.imageTileSize.x;
            for (int j = 0; j < e.tiles.y; j++)
            {
                float py = Mathf.Min((j + 0.5f) * tile, e.height) / e.height;        // 0..1 down the image rows
                float ndcY = e.flipY ? 1f - 2f * py : 2f * py - 1f;
                for (int i = 0; i < e.tiles.x; i++)
                {
                    float ndcX = 2f * Mathf.Min((i + 0.5f) * tile, e.width) / e.width - 1f;
                    // perspective projection, view space looking down -Z: ndc = (m00 x + m02 z, m11 y + m12 z) / -z
                    e.rays[j * e.tiles.x + i] = new Vector3((ndcX + p.m02) / p.m00, (ndcY + p.m12) / p.m11, -1f).normalized;
                }
            }
        }

        static void Fill(ScriptableRenderContext ctx, Eye e, Vector3 focus, float full, float half)
        {
            float cosFull = Mathf.Cos(full * Mathf.Deg2Rad), cosHalf = Mathf.Cos(half * Mathf.Deg2Rad);
            Color outer = color4, mid = DebugHarsh ? color4 : color2;
            int n1 = 0, n2 = 0, n4 = 0;
            var rays = e.rays;
            var raw = e.cpu.GetRawTextureData<Color>();
            for (int k = 0; k < rays.Length; k++)
            {
                float d = rays[k].x * focus.x + rays[k].y * focus.y + rays[k].z * focus.z;
                if (d >= cosFull) { raw[k] = color1; n1++; }
                else if (d >= cosHalf) { raw[k] = mid; n2++; }
                else { raw[k] = outer; n4++; }
            }
            e.histogram[0] = n1; e.histogram[1] = n2; e.histogram[2] = n4;
            e.cpu.Apply(false, false);
            if (convert == null) convert = new CommandBuffer { name = "Recomp foveation rates" };
            convert.Clear();
            // our rows are already in the image's order (flipY in BuildRays): no flip here
            Vrs.ColorMaskTextureToShadingRateImageDispatch(convert, e.sri, e.cpu, false);
            ctx.ExecuteCommandBuffer(convert);
            e.lastFocus = focus; e.lastFull = full; e.lastHalf = half;
            e.uploaded = true;
        }

        // the pass's size is known when it is recorded: (re)make this eye's image for it; it is used from the next frame
        static bool Ensure(Eye e, int width, int height, bool flipY)
        {
            Vector2Int tiles = ShadingRateImage.GetAllocTileSize(width, height);
            if (e.sri != null && e.width == width && e.height == height && e.flipY == flipY) return e.uploaded;
            e.Release();
            e.width = width; e.height = height; e.tiles = tiles; e.flipY = flipY;
            var desc = ShadingRateImage.GetRenderTextureDescriptor(tiles.x, tiles.y, 1, TextureDimension.Tex2D);
            desc.enableRandomWrite = true;       // the conversion writes it from a compute shader
            var rt = new RenderTexture(desc) { name = "Recomp foveation rates", filterMode = FilterMode.Point };
            rt.Create();
            e.sri = RTHandles.Alloc(rt);
            e.cpu = new Texture2D(tiles.x, tiles.y, TextureFormat.RGBAFloat, false, true) { name = "Recomp foveation mask", filterMode = FilterMode.Point, wrapMode = TextureWrapMode.Clamp };
            e.rays = new Vector3[tiles.x * tiles.y];
            e.proj = Matrix4x4.zero;
            Debug.Log($"[Recomp] foveation: rate image {tiles.x}x{tiles.y} tiles for a {width}x{height} eye picture{(flipY ? " (rows top-down)" : "")}");
            return false;
        }

        // ------------------------------------------------------------------ the pass
        static void OnBeginCamera(ScriptableRenderContext ctx, Camera cam)
        {
            if (!Active || cam != Head()) return;
            if (pass == null) pass = new FoveationPass();
            if (cam.TryGetComponent(out UniversalAdditionalCameraData data) && data.scriptableRenderer != null) data.scriptableRenderer.EnqueuePass(pass);
        }

        static bool Reflect(RenderGraph graph)
        {
            if (reflectionTried) return reflectionOk;
            reflectionTried = true;
            const BindingFlags any = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;
            passesField = typeof(RenderGraph).GetField("m_RenderPasses", any);
            Type passType = passesField?.FieldType.IsGenericType == true ? passesField.FieldType.GetGenericArguments()[0] : null;
            setSri = passType?.GetMethod("SetShadingRateImage", any);
            setCombiner = passType?.GetMethod("SetShadingRateCombiner", any);
            passNameProp = passType?.GetProperty("name", any);
            reflectionOk = passesField != null && setSri != null && setCombiner != null && passNameProp != null
                && setSri.GetParameters().Length == 4 && setCombiner.GetParameters().Length == 2;
            if (!reflectionOk)
            {
                Supported = false;
                SupportNote = "this build's render pipeline has no place to attach the rates (RenderGraph internals changed)";
                Debug.LogWarning("[Recomp] foveation: " + SupportNote);
            }
            else
            {
                CompilePassDelegates(passType);
            }
            return reflectionOk;
        }

        static void CompilePassDelegates(Type passType)
        {
            try
            {
                var objP = Expression.Parameter(typeof(object), "p");
                var typed = Expression.Convert(objP, passType);
                getPassName = Expression.Lambda<Func<object, string>>(Expression.Property(typed, passNameProp), objP).Compile();

                var pTex = Expression.Parameter(typeof(TextureHandle), "tex");
                var pAcc = Expression.Parameter(typeof(AccessFlags), "acc");
                var pSlice = Expression.Parameter(typeof(int), "slice");
                var pDepth = Expression.Parameter(typeof(int), "depth");
                callSetSri = Expression.Lambda<Action<object, TextureHandle, AccessFlags, int, int>>(
                    Expression.Call(typed, setSri, pTex, pAcc, pSlice, pDepth), objP, pTex, pAcc, pSlice, pDepth).Compile();

                var pStage = Expression.Parameter(typeof(ShadingRateCombinerStage), "stage");
                var pComb = Expression.Parameter(typeof(ShadingRateCombiner), "comb");
                callSetCombiner = Expression.Lambda<Action<object, ShadingRateCombinerStage, ShadingRateCombiner>>(
                    Expression.Call(typed, setCombiner, pStage, pComb), objP, pStage, pComb).Compile();
            }
            catch (Exception)
            {
                getPassName = null;
                callSetSri = null;
                callSetCombiner = null;
            }
        }

        // URP's passes that shade the scene into the eye picture (UniversalRenderer: DrawObjectsPass / DrawSkyboxPass).
        // Told by the type that owns the pass's data (RasterRenderGraphPass<DrawObjectsPass.PassData>): a release player
        // keeps no pass names (seen 2026-12-10: every name empty there, "DrawOpaqueObjects" only in a development one).
        static readonly Dictionary<Type, bool> sceneTypes = new Dictionary<Type, bool>();

        static bool IsScenePass(object pass, string name)
        {
            Type t = pass.GetType();
            if (!sceneTypes.TryGetValue(t, out bool yes))
            {
                Type owner = t.IsGenericType ? t.GetGenericArguments()[0].DeclaringType : null;
                yes = false;
                for (Type o = owner; o != null && !yes; o = o.BaseType)     // by name: the classes sit in different namespaces
                    yes = o.Name == "DrawObjectsPass" || o.Name == "DrawSkyboxPass";
                sceneTypes[t] = yes;
            }
            if (yes) return true;
            if (string.IsNullOrEmpty(name)) return false;
            return name.StartsWith("DrawOpaqueObjects", StringComparison.Ordinal) || name.StartsWith("DrawTransparentObjects", StringComparison.Ordinal)
                || name.StartsWith("DrawSkybox", StringComparison.Ordinal) || name.StartsWith("Draw Skybox", StringComparison.Ordinal);
        }

        sealed class FoveationPass : ScriptableRenderPass
        {
            readonly object[] args = new object[4];
            // without this the image is attached and ignored: the rate stays the pipeline's own 1x1 (seen 2026-12-10)
            readonly object[] combiner = { ShadingRateCombinerStage.Fragment, ShadingRateCombiner.Override };
            readonly System.Text.StringBuilder names = new System.Text.StringBuilder();

            public FoveationPass()
            {
                renderPassEvent = RenderPassEvent.AfterRenderingTransparents;
                profilingSampler = new ProfilingSampler("Recomp foveation");
            }

            public override void RecordRenderGraph(RenderGraph renderGraph, ContextContainer frameData)
            {
                if (!Active || !Reflect(renderGraph)) return;
                try
                {
                    var cameraData = frameData.Get<UniversalCameraData>();
                    if (cameraData.xr != null && cameraData.xr.enabled && cameraData.xr.singlePassEnabled)
                    {
                        if (!singlePassWarned)
                        {
                            singlePassWarned = true;
                            Debug.LogWarning("[Recomp] foveation: disabled under SinglePassInstanced (2D VRS image is per-eye)");
                        }
                        return;
                    }
                    var res = frameData.Get<UniversalResourceData>();
                    Camera cam = cameraData.camera;
                    int index = 0;
                    if (cam.stereoEnabled)
                    {
                        // multi-pass: which eye this render is, from its projection (the eyes' are mirror images)
                        Matrix4x4 p = cameraData.GetProjectionMatrix();
                        float l = Mathf.Abs(p.m02 - cam.GetStereoProjectionMatrix(Camera.StereoscopicEye.Left).m02);
                        float r = Mathf.Abs(p.m02 - cam.GetStereoProjectionMatrix(Camera.StereoscopicEye.Right).m02);
                        index = r < l ? 1 : 0;
                    }
                    var desc = cameraData.cameraTargetDescriptor;
                    bool flipY = (SystemInfo.graphicsUVStartsAtTop && !res.isActiveTargetBackBuffer) ^ flipUser;
                    Eye e = eyes[index];
                    if (!Ensure(e, desc.width, desc.height, flipY)) return;
                    TextureHandle sri = renderGraph.ImportShadingRateImageTexture(e.sri);
                    if (!sri.IsValid()) return;
                    var passes = passesField.GetValue(renderGraph) as System.Collections.IList;
                    if (passes == null) return;
                    int n = 0;
                    bool logAll = DebugLogPasses && Time.frameCount % 600 == 0;
                    bool recordNames = logAll || string.IsNullOrEmpty(LastPatchedNames);
                    if (recordNames) names.Clear();
                    System.Text.StringBuilder all = logAll ? new System.Text.StringBuilder() : null;
                    bool useCompiled = callSetSri != null && callSetCombiner != null && getPassName != null;
                    if (!useCompiled) { args[0] = sri; args[1] = AccessFlags.Read; args[2] = 0; args[3] = 0; }
                    for (int i = 0; i < passes.Count; i++)
                    {
                        object pass = passes[i];
                        string name = useCompiled ? getPassName(pass) : passNameProp.GetValue(pass) as string;
                        all?.Append(name).Append(" | ");
                        if (!IsScenePass(pass, name)) continue;
                        if (useCompiled)
                        {
                            callSetSri(pass, sri, AccessFlags.Read, 0, 0);
                            callSetCombiner(pass, ShadingRateCombinerStage.Fragment, ShadingRateCombiner.Override);
                        }
                        else
                        {
                            setSri.Invoke(pass, args);
                            setCombiner.Invoke(pass, combiner);
                        }
                        n++;
                        if (recordNames)
                            names.Append(string.IsNullOrEmpty(name) ? pass.GetType().GetGenericArguments()[0].DeclaringType.Name : name).Append("; ");
                    }
                    PassesPatchedLastFrame += n;
                    if (n > 0)
                    {
                        FramesApplied++;
                        if (recordNames) LastPatchedNames = names.ToString();
                    }
                    if (logAll) { LastAllNames = all.ToString(); Debug.Log($"[Recomp] foveation: eye {index}, {n} scene passes given the rates ({names}) of: {all}"); }
                }
                catch (Exception ex)
                {
                    if (LastError == null) Debug.LogWarning("[Recomp] foveation pass: " + ex);
                    LastError = ex.GetType().Name + ": " + ex.Message;
                }
            }
        }
    }
}
