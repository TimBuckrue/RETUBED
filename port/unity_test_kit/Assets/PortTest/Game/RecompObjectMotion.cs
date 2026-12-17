using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.RenderGraphModule;
using UnityEngine.Rendering.RenderGraphModule.Util;
using UnityEngine.Rendering.Universal;
using UnityEngine.SceneManagement;

namespace PortTest
{
    // PORT (wp-recomp) - NOT recovered code: object motion vectors for the spectator's Motion Blur.
    //
    // Why: URP's MotionBlur CameraAndObjects reads _MotionVectorTexture; URP's MotionVectorRenderPass fills it with the
    // camera motion (full screen, from depth; it also writes the scene depth into the motion-vector depth) and then draws
    // renderers whose material has a "MotionVectors" pass - none of the game's 92 shipped shaders has one.
    // Round 10/11 redrew the renderers with URP's ObjectMotionVectorFallback as an override material: the motion-vector
    // texture stayed 0 at a moving object (recomp11 F7 diagnostic), i.e. the engine's per-object previous-frame data
    // (unity_MatrixPreviousM / unity_MotionVectorsParams) was not supplied for those draws. Round 12 does not depend on it:
    // the kit tracks each renderer's matrix itself and draws it with its own shader (Resources/RecompObjectMotion.shader:
    // current position with URP's non-jittered view-projection; previous position = this frame's world position moved
    // back by the renderer's own world-space motion since the previous frame (_RecompPrevFromCurrent = previous matrix x
    // inverse current matrix) and projected with URP's previous view-projection - the spectator's real previous pose,
    // smoothing lag and shake included; the same encoding as URP), discarding fragments behind the scene depth
    // (_CameraDepthTexture). SPECTATOR camera only (enqueued into its renderer from beginCameraRendering; the Head cameras
    // never get it nor a motion-vector request), recorded right before post-processing (after URP's motion-vector pass).
    //
    // Two sets (round 16):
    //   PLAYER-ATTACHED (Motion Blur "Camera" AND "Camera + Objects"): every renderer that moves with the player
    //   (RecompPlayerAttached: Player hierarchy, head, hands / gloves, held items whole, wrist menu), drawn EVERY frame
    //   whether it moved or not. Without it URP rebuilds each pixel's motion from depth assuming the world stands still:
    //   a gun held 0.4 m from the eye while walking / turning gets the full camera streak, the more the nearer it is
    //   (user report: "objects in your hand look really blurry"), though on screen it hardly moves. With it an object
    //   moving with the view gets ~0. Opaque sub-meshes of MeshRenderers (DrawMesh); SkinnedMeshRenderers (gloves, body)
    //   with DrawRenderer - the engine's own skinned vertices this frame - and a RIGID approximation of their motion: the
    //   bone nearest the mesh's bounds center at look-up time (a glove's palm), so finger flex is not in the vectors;
    //   world-space UI canvases (the wrist menu) as a quad over the canvas rectangle (transparent, not in the depth
    //   texture; the quad gives the background visible through it the canvas's motion).
    //   WORLD MOVERS (only "Camera + Objects"): visible, non-static, opaque MeshRenderers on the spectator's layers with the
    //   game's per-object motion mode whose matrix changed since the previous frame. Not covered: transparent queue
    //   (trails, glass, most particles), vertex-animated shaders, alpha-tested holes (full-mesh silhouette), skinned
    //   meshes not attached to the player. Nothing is changed on the game's renderers.
    //
    // TRAILS (round 18, user: "per-object motion blur trails also"): URP's CameraMotionBlur reads the velocity at the
    // shaded pixel only (no tile-max / neighbor-max), so a mover was smeared inside its own silhouette and never drawn
    // longer. Its gather is a symmetric scatter-as-gather: a pixel takes 2 x iterations samples of the color along
    // +-(intensity x its per-frame UV motion). So a pixel at most intensity x motion away from a mover along the motion
    // shows the mover if it carries the MOVER's velocity: velocity dilation of the motion-vector texture itself is
    // enough (approach (a)), no blur pass of our own. Each world mover is redrawn after the silhouettes ("sweep", shader
    // pass 2) as K copies shifted in screen space by s x intensity x its own motion, s in [-1, 1], writing its velocity;
    // a copy fragment is discarded where the scene is NEARER than it (2 cm + 1 %, against _CameraDepthTexture), so a
    // static object in front of the path keeps its own (zero) velocity and is not smeared, while the background behind
    // the path takes the mover's velocity and gathers its color: a trail that extends the silhouette by up to
    // intensity x motion on both sides (a box shutter of 2 x intensity frames centered on the frame: with Camera +
    // Objects' intensity 0.5, one frame of travel - a 1/120 s exposure at 120 fps). K = span / (half the mover's
    // screen size, >= 1.5 px) + 1, 2-16 copies, none under a 2 px span, at most SweepBudget copies a frame. Object
    // motion is clamped to MaxMotion (0.12 of the frame height per frame) in the silhouettes and the sweep alike.
    // Not swept: player-attached renderers (hands, gloves, held items: they must not paint their motion over the world),
    // skinned meshes. Off with TAA on the spectator (dilated vectors would mislead its reprojection). A shader without
    // the sweep pass (or not supported) degrades to round 16's silhouettes only, logged.
    public sealed class RecompObjectMotionPass : ScriptableRenderPass
    {
        public const string ShaderName = "Hidden/PortTest/RecompObjectMotion";
        static readonly int DeltaId = Shader.PropertyToID("_RecompPrevFromCurrent");
        static readonly int SweepId = Shader.PropertyToID("_RecompSweep");
        static readonly int SweepScaleId = Shader.PropertyToID("_RecompSweepScale");
        static readonly int MaxMotionId = Shader.PropertyToID("_RecompMaxMotion");
        public const string SweepPassName = "RecompObjectSweep";
        int sweepPass = -1;
        public bool SweepAvailable => sweepPass >= 0;
        public static int LastSweepDraws { get; private set; }
        public static int SweepDrawsIssued { get; private set; }
        public static bool SweepSkippedTaa { get; private set; }

        readonly Material material;
        readonly RecompObjectMotionCounter movers;
        public int Recorded { get; private set; }
        public int SkippedNoTarget { get; private set; }
        public static int LastDraws { get; private set; }

        // probe: a copy of the motion-vector texture after this pass (UV motion per frame)
        public static RenderTexture DebugCopyTarget;
        static RTHandle debugHandle;
        static RenderTexture debugHandleFor;

        class PassData
        {
            public List<RecompObjectMotionCounter.Mover> draws;
            public Material material;
            public bool fill, log;
            public int sweepPass;
            public float sweepScale, maxMotion;
        }

        public RecompObjectMotionPass(Material m, RecompObjectMotionCounter counter)
        {
            material = m;
            movers = counter;
            sweepPass = m != null ? m.FindPass(SweepPassName) : -1;
            if (sweepPass < 0) Debug.LogWarning("[Recomp] object motion blur: the shader has no '" + SweepPassName + "' pass - Camera + Objects without trails (silhouettes only)");
            renderPassEvent = RenderPassEvent.BeforeRenderingPostProcessing;
            profilingSampler = new ProfilingSampler("Recomp object motion vectors");
            ConfigureInput(ScriptableRenderPassInput.Motion);
        }

        public static Material LoadMaterial(out string source)
        {
            var sh = Shader.Find(ShaderName);
            source = sh == null ? "missing" : !sh.isSupported ? "not supported on this GPU / failed to compile" : "Resources shader";
            return sh != null && sh.isSupported ? new Material(sh) { name = "Recomp object motion vectors (port)" } : null;
        }

        // debug (probe): per-frame log lines, and a fill of the whole target with (0.01, 0) (shader pass 1) to tell a
        // dead target / pass from dead draws
        public static bool DebugLog, DebugFill;
        public static int Executed { get; private set; }
        public static int DrawsIssued { get; private set; }
        static int logLines;
        readonly List<RecompObjectMotionCounter.Mover> passDraws = new List<RecompObjectMotionCounter.Mover>(64);

        public override void RecordRenderGraph(RenderGraph renderGraph, ContextContainer frameData)
        {
            var res = frameData.Get<UniversalResourceData>();
            bool targetOk = res.motionVectorColor.IsValid();
            bool depthOk = res.cameraDepthTexture.IsValid();
            if (DebugLog && logLines < 60) { logLines++; Debug.Log($"[Recomp] object motion pass: recorded frame {Time.frameCount}, motion-vector target {targetOk}, depth texture {depthOk}, draws {movers.Movers.Count} (attached {movers.AttachedDrawn}), fill {DebugFill}"); }
            if (material == null || !targetOk || !depthOk) { SkippedNoTarget++; return; }
            passDraws.Clear();
            passDraws.AddRange(movers.Movers);
            var list = passDraws;
            LastDraws = list.Count;
            bool taa = false;
            try { taa = frameData.Get<UniversalCameraData>().antialiasing == AntialiasingMode.TemporalAntiAliasing; } catch (System.Exception) { }
            SweepSkippedTaa = taa;
            using (var b = renderGraph.AddRasterRenderPass<PassData>("Recomp object motion vectors", out var pd, profilingSampler))
            {
                pd.draws = list;
                pd.material = material;
                pd.fill = DebugFill;
                pd.log = DebugLog;
                pd.sweepPass = taa ? -1 : sweepPass;
                pd.sweepScale = movers.SweepScale;
                pd.maxMotion = movers.MaxMotion;
                b.SetRenderAttachment(res.motionVectorColor, 0, AccessFlags.ReadWrite);
                b.UseTexture(res.cameraDepthTexture, AccessFlags.Read);
                // no UseAllGlobalTextures: _MotionVectorTexture is itself a global texture, so that call declared this
                // pass's own render attachment as an input too. A development player validates that and threw on every
                // spectator frame (2026-12-09 --perf session: 5,049 exceptions, 82-110 fps instead of 120 while Motion
                // Blur was on); a release player does not validate. The depth texture is declared above.
                b.AllowGlobalStateModification(true);
                b.AllowPassCulling(false);
                b.SetRenderFunc((PassData d, RasterGraphContext ctx) =>
                {
                    Executed++;
                    int n = 0;
                    if (d.fill) ctx.cmd.DrawProcedural(Matrix4x4.identity, d.material, 1, MeshTopology.Triangles, 3, 1);
                    ctx.cmd.SetGlobalFloat(MaxMotionId, d.maxMotion);
                    ctx.cmd.SetGlobalFloat(SweepId, 0f);
                    foreach (var m in d.draws)
                    {
                        // hidden for this camera since the sample (the spectator's beginCameraRendering hides the comfort
                        // vignette and, with Screen Effects off, the hit vignette)
                        if (m.source != null && (m.source.forceRenderingOff || !m.source.enabled)) continue;
                        if (m.skinned && m.source == null) continue;   // destroyed since the sample
                        ctx.cmd.SetGlobalMatrix(DeltaId, m.delta);
                        if (m.skinned)
                        {
                            if (m.subs != null) foreach (int sub in m.subs) { ctx.cmd.DrawRenderer(m.source, d.material, sub, 0); n++; }
                            continue;
                        }
                        if (m.mesh == null) continue;
                        if (m.subs != null) foreach (int sub in m.subs) { ctx.cmd.DrawMesh(m.mesh, m.current, d.material, sub, 0); n++; }
                        else for (int sub = 0; sub < m.mesh.subMeshCount; sub++) { ctx.cmd.DrawMesh(m.mesh, m.current, d.material, sub, 0); n++; }
                    }
                    // trails: the world movers' sweeps, after every silhouette (a nearer silhouette keeps its own velocity
                    // through the copies' depth test; a farther one is painted over by the nearer mover's trail)
                    int ns = 0;
                    if (d.sweepPass >= 0 && d.sweepScale > 0f)
                    {
                        ctx.cmd.SetGlobalFloat(SweepScaleId, d.sweepScale);
                        foreach (var m in d.draws)
                        {
                            if (m.sweep < 2 || m.skinned || m.mesh == null) continue;
                            if (m.source != null && (m.source.forceRenderingOff || !m.source.enabled)) continue;
                            ctx.cmd.SetGlobalMatrix(DeltaId, m.delta);
                            for (int i = 0; i < m.sweep; i++)
                            {
                                ctx.cmd.SetGlobalFloat(SweepId, -1f + 2f * i / (m.sweep - 1));
                                if (m.subs != null) foreach (int sub in m.subs) { ctx.cmd.DrawMesh(m.mesh, m.current, d.material, sub, d.sweepPass); ns++; }
                                else for (int sub = 0; sub < m.mesh.subMeshCount; sub++) { ctx.cmd.DrawMesh(m.mesh, m.current, d.material, sub, d.sweepPass); ns++; }
                            }
                        }
                        ctx.cmd.SetGlobalFloat(SweepId, 0f);
                    }
                    LastSweepDraws = ns;
                    SweepDrawsIssued += ns;
                    ctx.cmd.SetGlobalMatrix(DeltaId, Matrix4x4.identity);
                    DrawsIssued += n;
                    if (d.log && logLines < 120) { logLines++; Debug.Log($"[Recomp] object motion pass: executed frame {Time.frameCount}, draws {n}"); }
                });
            }
            Recorded++;
            if (DebugCopyTarget != null)
            {
                if (debugHandleFor != DebugCopyTarget) { debugHandle?.Release(); debugHandle = RTHandles.Alloc(DebugCopyTarget); debugHandleFor = DebugCopyTarget; }
                var dst = renderGraph.ImportTexture(debugHandle);
                renderGraph.AddBlitPass(res.motionVectorColor, dst, Vector2.one, Vector2.zero, filterMode: RenderGraphUtils.BlitFilterMode.ClampNearest, passName: "Recomp motion vector debug copy");
            }
        }
    }

    // the draws of the pass, sampled once per frame before rendering while Motion Blur is on: the player-attached set
    // (always) and, for "Camera + Objects", the world movers (candidates refreshed every second)
    public sealed class RecompObjectMotionCounter
    {
        public struct Mover
        {
            public Mesh mesh;              // rigid / canvas quad: DrawMesh at 'current'
            public Renderer source;        // the renderer (null for a canvas quad); skinned: drawn with DrawRenderer
            public bool skinned;
            public int[] subs;             // opaque sub-meshes (null = all)
            public Matrix4x4 current;      // object-to-world this frame (rigid / quad)
            public Matrix4x4 delta;        // world (this frame) -> world (previous frame) of this renderer
            public int sweep;              // trail copies (world movers; 0 = none)
        }

        // ---- trails (set by RecompSpectatorFx before Sample): the URP intensity (0 = no sweep), the motion clamp
        // (fraction of the frame height per frame), the spectator camera
        public float SweepScale, MaxMotion;
        public Camera SweepCamera;
        public const int SweepMaxCopies = 16, SweepBudget = 512;
        public int SweepCopies { get; private set; }
        Matrix4x4 prevVP;
        int prevVPFrame = -10;

        // copies for one mover: its screen motion (bounds center, this frame's view-projection vs the previous frame's,
        // world motion from delta), its smallest screen extent
        int SweepCount(Renderer r, Matrix4x4 delta, Matrix4x4 vp, bool havePrev, float h, float w, float p11, ref int budget)
        {
            if (!havePrev || budget <= 0) return 0;
            var b = r.bounds;
            var c = b.center;
            var cPrev = delta.MultiplyPoint3x4(c);
            Vector4 a = vp * new Vector4(c.x, c.y, c.z, 1f), q = prevVP * new Vector4(cPrev.x, cPrev.y, cPrev.z, 1f);
            if (a.w <= 1e-4f || q.w <= 1e-4f) return 0;
            var px = new Vector2((a.x / a.w - q.x / q.w) * 0.5f * w, (a.y / a.w - q.y / q.w) * 0.5f * h);
            float motion = Mathf.Min(px.magnitude, MaxMotion > 0f ? MaxMotion * h : float.MaxValue);
            float span = 2f * SweepScale * motion;
            if (span < 2f) return 0;
            float size = Mathf.Min(b.size.x, Mathf.Min(b.size.y, b.size.z)) * p11 / a.w * 0.5f * h;
            int k = Mathf.Clamp(Mathf.CeilToInt(span / Mathf.Max(1.5f, 0.5f * size)) + 1, 2, SweepMaxCopies);
            k = Mathf.Min(k, budget);
            budget -= k;
            return k >= 2 ? k : 0;
        }

        // ---- world movers ("Camera + Objects")
        struct Candidate
        {
            public MeshRenderer renderer;
            public MeshFilter filter;
        }
        readonly List<Candidate> candidates = new List<Candidate>();
        readonly Dictionary<MeshRenderer, Matrix4x4> last = new Dictionary<MeshRenderer, Matrix4x4>();
        public readonly List<Mover> Movers = new List<Mover>();
        float refreshedAt = -10f;
        bool sceneHooked;
        public int Candidates => candidates.Count;
        public int Skinned { get; private set; }
        public int Moving => Movers.Count;
        public int WorldMovers { get; private set; }

        // ---- player-attached
        class Attached
        {
            public Renderer renderer;
            public Mesh mesh;
            public int[] subs;
            public Transform reference;    // skinned: the bone the rigid approximation follows
            public Canvas canvas;
            public RectTransform rect;
        }
        readonly List<Attached> attached = new List<Attached>();
        readonly HashSet<Renderer> attachedSet = new HashSet<Renderer>();
        readonly Dictionary<Object, Matrix4x4> lastAttached = new Dictionary<Object, Matrix4x4>();
        readonly List<Transform> roots = new List<Transform>(), rootsBefore = new List<Transform>();
        readonly HashSet<Object> keepScratch = new HashSet<Object>();
        readonly List<Object> staleScratch = new List<Object>();
        readonly List<Renderer> rendererScratch = new List<Renderer>();
        readonly List<Canvas> canvasScratch = new List<Canvas>();
        float attachedAt = -10f;
        static Mesh quad;

        void EnsureSceneHook()
        {
            if (sceneHooked) return;
            sceneHooked = true;
            SceneManager.sceneLoaded += OnSceneLoaded;
        }

        void OnSceneLoaded(Scene s, LoadSceneMode m) => refreshedAt = attachedAt = -10f;
        public int AttachedCount => attached.Count;
        public int AttachedDrawn { get; private set; }
        public int AttachedSkinnedDrawn { get; private set; }
        public int AttachedCanvasDrawn { get; private set; }
        public int AttachedRoots => roots.Count;
        public bool IsAttached(Renderer r) => r != null && attachedSet.Contains(r);
        public static bool ProbeNoAttached;

        public void Clear()
        {
            candidates.Clear();
            last.Clear();
            Movers.Clear();
            attached.Clear();
            attachedSet.Clear();
            lastAttached.Clear();
            roots.Clear();
            rootsBefore.Clear();
            Skinned = 0;
            WorldMovers = AttachedDrawn = AttachedSkinnedDrawn = AttachedCanvasDrawn = 0;
            refreshedAt = attachedAt = -10f;
        }

        static Mesh Quad()
        {
            if (quad != null) return quad;
            quad = new Mesh { name = "Recomp motion quad (port)" };
            quad.vertices = new[] { new Vector3(-0.5f, -0.5f, 0f), new Vector3(0.5f, -0.5f, 0f), new Vector3(0.5f, 0.5f, 0f), new Vector3(-0.5f, 0.5f, 0f) };
            quad.triangles = new[] { 0, 2, 1, 0, 3, 2, 0, 1, 2, 0, 2, 3 };   // both faces (the shader culls back faces)
            quad.bounds = new Bounds(Vector3.zero, new Vector3(1f, 1f, 0.01f));
            return quad;
        }

        static int[] OpaqueSubs(Renderer r, Mesh mesh)
        {
            var mats = r.sharedMaterials;
            var subs = new List<int>();
            for (int i = 0; i < mesh.subMeshCount && i < mats.Length; i++)
                if (mats[i] != null && mats[i].renderQueue < 2500) subs.Add(i);
            return subs.ToArray();
        }

        // the bone nearest the mesh's bounds center (a glove: the palm), else the root bone, else the renderer
        static Transform ReferenceBone(SkinnedMeshRenderer s)
        {
            Transform best = s.rootBone != null ? s.rootBone : s.transform;
            try
            {
                var c = s.bounds.center;
                float bestD = (best.position - c).sqrMagnitude;
                foreach (var b in s.bones)
                {
                    if (b == null) continue;
                    float d = (b.position - c).sqrMagnitude;
                    if (d < bestD) { bestD = d; best = b; }
                }
            }
            catch (System.Exception) { }
            return best;
        }

        void RefreshAttached()
        {
            attached.Clear();
            attachedSet.Clear();
            keepScratch.Clear();
            foreach (var root in roots)
            {
                if (root == null) continue;
                rendererScratch.Clear();
                root.GetComponentsInChildren(false, rendererScratch);
                foreach (var r in rendererScratch)
                {
                    if (r == null || !attachedSet.Add(r)) continue;
                    if (r.GetComponentInParent<TunnelingVignette>() != null) continue;   // screen-space overlays: never
                    Mesh mesh = null;
                    Transform reference = null;
                    if (r is SkinnedMeshRenderer s) { mesh = s.sharedMesh; reference = ReferenceBone(s); }
                    else if (r is MeshRenderer) { var mf = r.GetComponent<MeshFilter>(); mesh = mf != null ? mf.sharedMesh : null; }
                    if (mesh == null) continue;   // particles, trails, lines: not covered
                    var subs = OpaqueSubs(r, mesh);
                    if (subs.Length == 0) continue;
                    attached.Add(new Attached { renderer = r, mesh = mesh, subs = subs, reference = reference });
                    keepScratch.Add(r);
                }
                canvasScratch.Clear();
                root.GetComponentsInChildren(false, canvasScratch);
                foreach (var c in canvasScratch)
                {
                    if (c == null || !c.isRootCanvas || c.renderMode != RenderMode.WorldSpace || keepScratch.Contains(c)) continue;
                    var rt = c.transform as RectTransform;
                    if (rt == null) continue;
                    attached.Add(new Attached { canvas = c, rect = rt });
                    keepScratch.Add(c);
                }
            }
            staleScratch.Clear();
            foreach (var k in lastAttached.Keys) if (k == null || !keepScratch.Contains(k)) staleScratch.Add(k);
            foreach (var k in staleScratch) lastAttached.Remove(k);
        }

        static Matrix4x4 Delta(bool had, Matrix4x4 prev, Matrix4x4 cur)
        {
            if (!had || prev == cur || Mathf.Abs(cur.determinant) < 1e-12f) return Matrix4x4.identity;
            return prev * cur.inverse;
        }

        static bool RootsEqual(List<Transform> a, List<Transform> b)
        {
            if (a.Count != b.Count) return false;
            for (int i = 0; i < a.Count; i++) if (a[i] != b[i]) return false;
            return true;
        }

        public void Sample(int layerMask, bool worldMovers)
        {
            EnsureSceneHook();
            float now = Time.realtimeSinceStartup;
            Movers.Clear();
            AttachedDrawn = AttachedSkinnedDrawn = AttachedCanvasDrawn = 0;
            WorldMovers = 0;

            // ---- player-attached: every frame, moved or not
            rootsBefore.Clear();
            rootsBefore.AddRange(roots);
            RecompPlayerAttached.CollectRoots(roots);
            if (!RootsEqual(roots, rootsBefore) || now - attachedAt > 2f) { attachedAt = now; RefreshAttached(); }
            // probe: ProbeNoAttached = the behavior before round 16 (held items get URP's depth-based camera motion)
            if (!ProbeNoAttached) foreach (var a in attached)
            {
                if (a.canvas != null)
                {
                    if (a.canvas == null || a.rect == null) continue;
                    var curT = a.rect.localToWorldMatrix;
                    bool hadT = lastAttached.TryGetValue(a.canvas, out var prevT);
                    lastAttached[a.canvas] = curT;
                    if (!a.canvas.isActiveAndEnabled || ((1 << a.canvas.gameObject.layer) & layerMask) == 0) continue;
                    var cg = a.canvas.GetComponent<CanvasGroup>();
                    if (cg != null && cg.alpha < 0.01f) continue;
                    var rc = a.rect.rect;
                    if (rc.width <= 0f || rc.height <= 0f) continue;
                    var m = curT * Matrix4x4.TRS(new Vector3(rc.center.x, rc.center.y, 0f), Quaternion.identity, new Vector3(rc.width, rc.height, 1f));
                    Movers.Add(new Mover { mesh = Quad(), current = m, delta = Delta(hadT, prevT, curT) });
                    AttachedDrawn++; AttachedCanvasDrawn++;
                    continue;
                }
                var r = a.renderer;
                if (r == null) continue;
                bool skinned = r is SkinnedMeshRenderer;
                var cur = skinned ? (a.reference != null ? a.reference.localToWorldMatrix : r.localToWorldMatrix) : r.localToWorldMatrix;
                bool had = lastAttached.TryGetValue(r, out var prev);
                lastAttached[r] = cur;
                if (!r.enabled || !r.gameObject.activeInHierarchy || ((1 << r.gameObject.layer) & layerMask) == 0 || !r.isVisible) continue;
                Movers.Add(new Mover { mesh = a.mesh, source = r, skinned = skinned, subs = a.subs, current = r.localToWorldMatrix, delta = Delta(had, prev, cur) });
                AttachedDrawn++;
                if (skinned) AttachedSkinnedDrawn++;
            }

            if (!worldMovers)
            {
                if (candidates.Count > 0) { candidates.Clear(); last.Clear(); refreshedAt = -10f; }
                return;
            }

            // ---- world movers ("Camera + Objects")
            SweepCopies = 0;
            var scam = SweepCamera;
            bool sweepOn = SweepScale > 0f && scam != null;
            Matrix4x4 vp = sweepOn ? scam.projectionMatrix * scam.worldToCameraMatrix : Matrix4x4.identity;
            bool havePrev = sweepOn && prevVPFrame == Time.frameCount - 1;
            float ph = sweepOn ? scam.pixelHeight : 0f, pw = sweepOn ? scam.pixelWidth : 0f, p11 = sweepOn ? scam.projectionMatrix.m11 : 0f;
            int budget = SweepBudget;
            if (now - refreshedAt > 3f)
            {
                refreshedAt = now;
                candidates.Clear();
                Skinned = 0;
                foreach (var r in Object.FindObjectsByType<Renderer>(FindObjectsInactive.Exclude, FindObjectsSortMode.None))
                {
                    if (r == null || !r.enabled || r.gameObject.isStatic || ((1 << r.gameObject.layer) & layerMask) == 0) continue;
                    if (attachedSet.Contains(r)) continue;   // drawn above
                    if (r is SkinnedMeshRenderer) { Skinned++; continue; }
                    if (!(r is MeshRenderer mr)) continue;
                    if (r.motionVectorGenerationMode != MotionVectorGenerationMode.Object) continue;
                    var m = r.sharedMaterial;
                    if (m == null || m.renderQueue >= 2500) continue;
                    var mf = mr.GetComponent<MeshFilter>();
                    if (mf == null) continue;
                    candidates.Add(new Candidate { renderer = mr, filter = mf });
                }
            }
            foreach (var c in candidates)
            {
                var r = c.renderer;
                var mf = c.filter;
                if (r == null || mf == null || attachedSet.Contains(r)) continue;
                var cur = r.localToWorldMatrix;
                bool had = last.TryGetValue(r, out var prev);
                last[r] = cur;
                if (!had || prev == cur || !r.isVisible) continue;
                var mesh = mf.sharedMesh;
                if (mesh == null) continue;
                var dl = Delta(true, prev, cur);
                int k = sweepOn ? SweepCount(r, dl, vp, havePrev, ph, pw, p11, ref budget) : 0;
                SweepCopies += k;
                Movers.Add(new Mover { mesh = mesh, source = r, current = cur, delta = dl, sweep = k });
                WorldMovers++;
            }
            if (sweepOn) { prevVP = vp; prevVPFrame = Time.frameCount; }
        }
    }
}
