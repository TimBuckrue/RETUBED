using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.UI;
using ConfiguRApp = Footlong.VendOS.ConfiguR.ConfiguR;
using VendOSApp = Footlong.VendOS.VendOS;

namespace PortTest
{
    // PORT (wp-recomp, port/REPAIRS.md #400) - NOT recovered code: "Spectator Preview" (Recomp page). A pop-up panel beside
    // the Configure page showing what the spectator camera sends to the desktop window.
    //
    // * Off at every boot and not saved (not a RecompSettings field). Only while the Spectator Camera is on.
    // * The picture is the spectator's FINAL output with no second scene render: while the preview is on, the spectator
    //   always renders into RecompSpectatorLens.Source (Rectilinear too: the lens camera then draws it to the window with
    //   an undistorted grid), and the panel draws that same texture through the same grid mesh (same UVs: Barrel
    //   distortion included). Extra cost while on: Rectilinear one full-window mesh draw (the lens blit) + the panel
    //   (a few thousand triangles in the world); Barrel only the panel.
    // * Toggled Off: the current frame is copied (Graphics.Blit) with a copy of the mesh and stays on the panel,
    //   frozen; the spectator goes back to rendering straight to the window (Rectilinear).
    // * Closed (panel removed, toggle Off) when: VendOS navigates anywhere other than this Configure's Recomp Spectator tab
    //   (VendOS.Navigated: another tab, another app, home); the Configure app's GameObject is disabled or destroyed
    //   (App.Close, scene unload: the panel is its child, OnDisable); the spectator camera is switched off. The game has
    //   no "player left the Vendo" event (no proximity logic in Vendo / VendOS), so walking away keeps the panel until
    //   one of those happens.
    // * The wrist page's Spectator Preview (RecompWristSections, SetOnPinned): the same panel, pinned in the world beside
    //   the wrist page where it was when turned on (no parent), closed when the player leaves that page or the menu.
    // * No recursion: the panel's renderers are switched off (forceRenderingOff) in beginCameraRendering for the
    //   spectator camera only (URP culls after that callback); every other camera, the headset's included, draws it.
    //   The panel is two MeshRenderers on the UI layer (5): a frame in the page's own colors (ConfiguR's Background
    //   image color, app color border) and the picture, with the built-in UI material.
    public sealed class RecompPreview : MonoBehaviour
    {
        public const float HeightOfPage = 0.6f;     // panel picture height relative to the Configure page
        public const float Gap = 0.04f;             // gap to the page, relative to the page height

        public static RecompPreview Instance { get; private set; }
        public static bool On { get; private set; }
        public static event Action StateChanged;

        public ConfiguRApp Owner { get; private set; }
        // the wrist menu (Retubed.WristMenu.Menu) whose Spectator page turned the panel on, or null for a Configure
        // (RecompWristSections): the panel is pinned in the world where the wrist page was, beside it, and closed by the
        // wrist page when the player leaves it
        public object WristOwner { get; private set; }
        public bool Pinned => WristOwner != null;
        public VendOSApp VendOS { get; private set; }
        public MeshRenderer Picture { get; private set; }
        public MeshRenderer Frame { get; private set; }
        public Texture PictureTexture => pictureMaterial != null ? pictureMaterial.mainTexture : null;
        public Mesh PictureMesh => pictureFilter != null ? pictureFilter.sharedMesh : null;
        public RenderTexture FrozenTexture { get; private set; }
        public bool Frozen => FrozenTexture != null && PictureTexture == FrozenTexture;

        // probe: render statistics of the no-recursion hook, and a manual placement
        public int HiddenFromSpectator { get; private set; }
        public int ShownToSpectator { get; private set; }
        public int ShownToHead { get; private set; }
        public bool ManualPlacement;

        MeshFilter pictureFilter;
        Material pictureMaterial, frameMaterial;
        Mesh frameMesh, frozenMesh;
        float frameAspect = -1f;
        bool closing;

        // ------------------------------------------------------------------ toggle

        public static void SetOn(bool on, ConfiguRApp owner)
        {
            if (on)
            {
                if (RecompSpectatorCamera.Instance == null || owner == null) { Notify(); return; }
                if (Instance != null && Instance.Owner != owner) Close("another Configure");
                if (Instance == null) Create(owner);
                On = true;
                Instance.GoLive();
                Debug.Log("[Recomp] preview: on");
            }
            else if (On)
            {
                On = false;
                if (Instance != null) Instance.Freeze();
                Debug.Log("[Recomp] preview: off - last frame kept");
            }
            Notify();
        }

        // the wrist page's toggle: the panel pinned beside the page where it is now (world-locked, it does not follow the
        // wrist), live while on, the last frame kept while off, closed by the page when the player leaves it
        public static void SetOnPinned(bool on, object wristOwner, RectTransform beside)
        {
            if (on)
            {
                if (RecompSpectatorCamera.Instance == null || wristOwner == null || beside == null) { Notify(); return; }
                if (Instance != null && Instance.WristOwner != wristOwner) Close(Instance.Pinned ? "another wrist menu" : "the wrist menu's preview");
                if (Instance == null) CreatePinned(wristOwner, beside);
                On = true;
                Instance.GoLive();
                Debug.Log("[Recomp] preview: on (wrist menu)");
            }
            else if (On && Instance != null && Instance.WristOwner == wristOwner)
            {
                On = false;
                Instance.Freeze();
                Debug.Log("[Recomp] preview: off - last frame kept");
            }
            Notify();
        }

        static void CreatePinned(object wristOwner, RectTransform beside)
        {
            var go = new GameObject("Recomp spectator preview, wrist (port)");
            go.layer = beside.gameObject.layer;
            Instance = go.AddComponent<RecompPreview>();
            Instance.WristOwner = wristOwner;
            Instance.BuildPinned(beside);
        }

        public static void Close(string why)
        {
            bool had = Instance != null || On;
            On = false;
            if (Instance != null)
            {
                var i = Instance;
                Instance = null;
                i.closing = true;
                Destroy(i.gameObject);
            }
            if (had) Debug.Log("[Recomp] preview: closed - " + why);
            Notify();
        }

        static void Notify()
        {
            try { StateChanged?.Invoke(); }
            catch (Exception ex) { Debug.LogException(ex); }
        }

        static void Create(ConfiguRApp owner)
        {
            var go = new GameObject("Recomp spectator preview (port)");
            go.layer = owner.gameObject.layer;
            go.transform.SetParent(owner.transform, false);
            Instance = go.AddComponent<RecompPreview>();
            Instance.Build(owner);
        }

        // ------------------------------------------------------------------ build

        void Build(ConfiguRApp owner)
        {
            Owner = owner;
            VendOS = owner.VendOS;
            Color background = new Color(0.08f, 0.08f, 0.08f, 1f);
            var bg = owner.transform.Find("Background");
            if (bg != null && bg.TryGetComponent(out Image img)) { background = img.color; background.a = 1f; }
            Color border = owner.AppColor;
            border.a = 1f;

            frameMesh = new Mesh { name = "Recomp preview frame (port)", hideFlags = HideFlags.DontSave };
            Frame = MakeRenderer("frame", frameMesh, out frameMaterial, 3000);
            frameBorder = border;
            frameBackground = background;

            Picture = MakeRenderer("picture", null, out pictureMaterial, 3001);
            pictureFilter = Picture.GetComponent<MeshFilter>();
            Picture.transform.localPosition = new Vector3(0f, 0f, -0.002f);

            if (VendOS != null) VendOS.Navigated += OnNavigated;
            RenderPipelineManager.beginCameraRendering += OnBeginCameraRendering;
            Place();
        }

        // pinned beside a wrist page: the page's own size and turn, to its right, a little toward the viewer, then left in
        // the world there (no parent: the wrist moves on, the panel stays)
        public const float PinnedHeightOfPage = 0.8f;

        void BuildPinned(RectTransform beside)
        {
            frameBorder = new Color(0.85f, 0.85f, 0.9f, 1f);
            frameBackground = new Color(0.08f, 0.08f, 0.08f, 1f);
            frameMesh = new Mesh { name = "Recomp preview frame (port)", hideFlags = HideFlags.DontSave };
            Frame = MakeRenderer("frame", frameMesh, out frameMaterial, 3000);
            Picture = MakeRenderer("picture", null, out pictureMaterial, 3001);
            pictureFilter = Picture.GetComponent<MeshFilter>();
            Picture.transform.localPosition = new Vector3(0f, 0f, -0.002f);
            RenderPipelineManager.beginCameraRendering += OnBeginCameraRendering;
            ManualPlacement = true;
            Rect r = beside.rect;
            float h = r.height * PinnedHeightOfPage, half = h * 0.5f, aspect = CurrentAspect();
            var local = new Vector3(r.xMax + r.height * Gap + half * (aspect + 0.085f), r.center.y, -r.height * 0.02f);
            transform.SetPositionAndRotation(beside.TransformPoint(local), beside.rotation);
            transform.localScale = beside.lossyScale * half;
        }

        Color frameBorder, frameBackground;

        MeshRenderer MakeRenderer(string name, Mesh mesh, out Material material, int queue)
        {
            var go = new GameObject(name);
            go.layer = gameObject.layer;
            go.transform.SetParent(transform, false);
            go.AddComponent<MeshFilter>().sharedMesh = mesh;
            var mr = go.AddComponent<MeshRenderer>();
            material = new Material(Canvas.GetDefaultCanvasMaterial()) { name = "Recomp preview " + name + " (port)" };
            material.SetVector("_TextureSampleAdd", Vector4.zero);
            material.renderQueue = queue;
            mr.sharedMaterial = material;
            mr.shadowCastingMode = ShadowCastingMode.Off;
            mr.receiveShadows = false;
            mr.lightProbeUsage = LightProbeUsage.Off;
            mr.reflectionProbeUsage = ReflectionProbeUsage.Off;
            mr.motionVectorGenerationMode = MotionVectorGenerationMode.ForceNoMotion;
            mr.allowOcclusionWhenDynamic = false;
            return mr;
        }

        // a frame (app-color border around the page's background color) for a picture of the given aspect
        void BuildFrame(float aspect)
        {
            frameAspect = aspect;
            float pad = 0.06f, edge = 0.025f;
            var v = new List<Vector3>();
            var c = new List<Color32>();
            var t = new List<int>();
            void QuadAt(float x0, float y0, float x1, float y1, float z, Color col)
            {
                int b = v.Count;
                v.Add(new Vector3(x0, y0, z)); v.Add(new Vector3(x0, y1, z)); v.Add(new Vector3(x1, y0, z)); v.Add(new Vector3(x1, y1, z));
                for (int i = 0; i < 4; i++) c.Add(col);
                t.Add(b); t.Add(b + 1); t.Add(b + 2); t.Add(b + 2); t.Add(b + 1); t.Add(b + 3);
            }
            float ox = aspect + pad + edge, oy = 1f + pad + edge;
            QuadAt(-ox, -oy, ox, oy, 0.002f, frameBorder);
            QuadAt(-(aspect + pad), -(1f + pad), aspect + pad, 1f + pad, 0.001f, frameBackground);
            frameMesh.Clear();
            frameMesh.SetVertices(v);
            frameMesh.SetColors(c);
            frameMesh.SetTriangles(t, 0);
            frameMesh.RecalculateBounds();
            Frame.GetComponent<MeshFilter>().sharedMesh = frameMesh;
        }

        // beside the page (right of it, vertically centered, a little towards the viewer), in the page's canvas space
        void Place()
        {
            if (ManualPlacement) return;
            var rt = Owner != null ? Owner.transform as RectTransform : null;
            if (rt == null) return;
            Rect r = rt.rect;
            float h = r.height * HeightOfPage;
            float aspect = CurrentAspect();
            float half = h * 0.5f;
            transform.localRotation = Quaternion.identity;
            transform.localScale = new Vector3(half, half, half);
            transform.localPosition = new Vector3(r.xMax + r.height * Gap + half * (aspect + 0.085f), r.center.y, -r.height * 0.02f);
        }

        static float CurrentAspect()
        {
            var lens = RecompSpectatorLens.Instance;
            if (lens != null && lens.Display != null) return (float)lens.Display.width / lens.Display.height;
            return (float)Mathf.Max(1, Screen.width) / Mathf.Max(1, Screen.height);
        }

        // ------------------------------------------------------------------ live / frozen

        void GoLive()
        {
            if (FrozenTexture != null) { FrozenTexture.Release(); Destroy(FrozenTexture); FrozenTexture = null; }
            if (frozenMesh != null) { Destroy(frozenMesh); frozenMesh = null; }
            Sync();
        }

        void Freeze()
        {
            var lens = RecompSpectatorLens.Instance;
            if (lens == null || lens.Display == null || lens.GridMesh == null) return;
            var src = lens.Display;
            FrozenTexture = new RenderTexture(src.width, src.height, 0, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB) { name = "Recomp preview frozen frame (port)" };
            FrozenTexture.Create();
            Graphics.Blit(src, FrozenTexture);
            frozenMesh = Instantiate(lens.GridMesh);
            frozenMesh.hideFlags = HideFlags.DontSave;
            pictureMaterial.mainTexture = FrozenTexture;
            pictureFilter.sharedMesh = frozenMesh;
        }

        // live: the lens's source texture and grid (they change with the window size and the lens)
        void Sync()
        {
            if (!On || Frozen) return;
            var lens = RecompSpectatorLens.Instance;
            if (lens == null) return;
            if (pictureMaterial.mainTexture != lens.Display) pictureMaterial.mainTexture = lens.Display;
            if (pictureFilter.sharedMesh != lens.GridMesh) pictureFilter.sharedMesh = lens.GridMesh;
        }

        void LateUpdate()
        {
            if (RecompSpectatorCamera.Instance == null) { Close("spectator camera off"); return; }
            Sync();
            float aspect = Frozen ? (float)FrozenTexture.width / FrozenTexture.height : CurrentAspect();
            if (!Mathf.Approximately(aspect, frameAspect)) BuildFrame(aspect);
            Place();
        }

        // no recursion: hidden from the spectator camera only
        void OnBeginCameraRendering(ScriptableRenderContext context, Camera cam)
        {
            if (Picture == null || Frame == null) return;
            var spec = RecompSpectatorCamera.Instance;
            bool hide = spec != null && cam == spec.Camera;
            Picture.forceRenderingOff = hide;
            Frame.forceRenderingOff = hide;
            if (hide)
            {
                if (Picture.forceRenderingOff && Frame.forceRenderingOff) HiddenFromSpectator++;
                else ShownToSpectator++;
            }
            else if (spec != null && cam == spec.Head) ShownToHead++;
        }

        void OnNavigated(VendOSApp.AppState oldState, VendOSApp.AppState newState)
        {
            bool stay = newState != null && newState.App == Owner && newState.State is ConfiguRApp.SettingsAppState st && st.CategoryKey == RecompPage.SpectatorKey;
            if (!stay) Close("VendOS navigated away from the Recomp Spectator tab");
        }

        void OnDisable()
        {
            if (!closing && Instance == this) Close(Pinned ? "the wrist panel's scene closed" : "Configure closed");
        }

        void OnDestroy()
        {
            RenderPipelineManager.beginCameraRendering -= OnBeginCameraRendering;
            if (VendOS != null) VendOS.Navigated -= OnNavigated;
            if (FrozenTexture != null) { FrozenTexture.Release(); Destroy(FrozenTexture); }
            if (frozenMesh != null) Destroy(frozenMesh);
            if (frameMesh != null) Destroy(frameMesh);
            if (pictureMaterial != null) Destroy(pictureMaterial);
            if (frameMaterial != null) Destroy(frameMaterial);
            if (Instance == this) { Instance = null; On = false; Notify(); }
        }
    }
}
