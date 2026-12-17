using System;
using System.Collections.Generic;
using System.Globalization;
using System.Reflection;
using System.Text;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.XR;

namespace PortTest
{
    // PORT (render parity, port/REPAIRS.md #574) - NOT recovered code. URP on this PC runs with the
    // light limits the game's shaders were compiled for, as on the Quest.
    //
    // Why: the game's lit shaders are the Quest's programs (SPIR-V compiled for Android). URP's shader library sizes
    // their light data by MAX_VISIBLE_LIGHTS, 32 on a mobile target: in the shipped Footlong Standard forward program
    // the AdditionalLights arrays have 32 entries and the Forward+ tile buffer urp_Tiles is float4[1024] (4096 words).
    // URP's C# picks its limits by the PC's own target instead (UniversalRenderPipeline.maxVisibleAdditionalLights:
    // 32 only when PlatformAutoDetect.isShaderAPIMobileDefined, else 256), and with them a tile cap of 16384 words
    // (maxTileWords) and 64 reflection probes. ForwardLights then sizes its light tiles against 16384 words, and the
    // shaders read urp_Tiles past their 1024 vectors (a 1280x720 view: 8 px tiles, 160 x 90 tiles x 1 word = 14400
    // words; a 2016x2224 eye: 32 px tiles, 4410 words). With the Quest's limits the same views get 16 px and 64 px tiles
    // (3600 and 1120 words), inside the array.
    //
    // How: the only input of those limits is PlatformAutoDetect.isShaderAPIMobileDefined (internal, private setter).
    // UniversalRenderer's constructor resets it (PlatformAutoDetect.Initialize), so it is set again before every frame's
    // rendering when it differs (RenderPipelineManager.beginContextRendering: one cached getter call a frame).
    // ForwardLights.PreSetup rebuilds its tile buffers by itself when maxTileWords changes.
    // Everything else the flag decides in URP 17.3 (checked in the package source, Runtime only, the editor's are not in
    // a player): PlatformAutoDetect.ShAutoDetect (only when the asset's SH evaluation is Auto: PC_RPAsset has PerPixel,
    // as the Quest's), DecalRendererFeature's DBuffer choice (only with a decal feature: the renderer has none), and
    // the derived limits (lights culled per camera, light and probe arrays, cookie and additional-shadow arrays: cookies
    // and additional-light shadows are off, as on the Quest). So the picture changes only where the over-read did, and
    // a view with more than 32 lights or 32 reflection probes keeps the first 32 of them, as the Quest does.
    //
    // -pc-light-limits on the game's command line keeps URP's desktop limits for one start (a debug switch, to compare).
    // In a Play (Debug) start the debug log's header says which limits run, and its heartbeat says per camera the tile
    // width, words per tile, and words in all against the 4096 the shaders have (read from ForwardLights once a second).
    public static class RecompLightLimits
    {
        public const string Switch = "-pc-light-limits";
        /// <summary>The words of urp_Tiles in the game's shipped shaders (float4[1024]).</summary>
        public const int ShaderTileWords = 4096;
        public const int QuestLights = 32;

        /// <summary>The switch is on the command line (read once).</summary>
        public static readonly bool PcLimits = Read(Environment.GetCommandLineArgs());

        /// <summary>What this start enforces: the Quest's limits unless the switch is given. The light limits probe
        /// changes it for its comparison.</summary>
        internal static bool QuestLimitsWanted = !PcLimits;

        static Func<bool> getFlag;
        static Action<bool> setFlag;
        static PropertyInfo maxTileWordsProp, maxProbesProp;
        static bool broken, reported;
        static int applied;

        public static bool Read(string[] args)
        {
            if (args == null) return false;
            foreach (string a in args)
                if (string.Equals(a, Switch, StringComparison.OrdinalIgnoreCase)) return true;
            return false;
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void Install()
        {
            try
            {
                var asm = typeof(UniversalRenderPipeline).Assembly;
                var auto = asm.GetType("UnityEngine.Rendering.Universal.PlatformAutoDetect");
                var p = auto?.GetProperty("isShaderAPIMobileDefined", BindingFlags.Static | BindingFlags.NonPublic | BindingFlags.Public);
                var get = p?.GetGetMethod(true);
                var set = p?.GetSetMethod(true);
                if (get == null || set == null) throw new MissingMemberException("PlatformAutoDetect.isShaderAPIMobileDefined");
                getFlag = (Func<bool>)Delegate.CreateDelegate(typeof(Func<bool>), get);
                setFlag = (Action<bool>)Delegate.CreateDelegate(typeof(Action<bool>), set);
                const BindingFlags S = BindingFlags.Static | BindingFlags.NonPublic | BindingFlags.Public;
                maxTileWordsProp = typeof(UniversalRenderPipeline).GetProperty("maxTileWords", S);
                maxProbesProp = typeof(UniversalRenderPipeline).GetProperty("maxVisibleReflectionProbes", S);
            }
            catch (Exception ex)
            {
                broken = true;
                Debug.LogError("[Recomp] light limits: URP's limits cannot be set in this player (" + ex.Message + "), URP keeps its desktop limits");
                return;
            }
            if (PcLimits)
                Debug.Log("[Recomp] -pc-light-limits: URP keeps its desktop light limits for this start, the limits before the light limits fix " +
                          "(a debug switch, the game's shaders have " + ShaderTileWords + " tile words)");
            RenderPipelineManager.beginContextRendering += BeforeFrame;
        }

        static void BeforeFrame(ScriptableRenderContext ctx, List<Camera> cams) => Enforce();

        /// <summary>Sets the flag to what is wanted when it differs (the renderer was made, or the probe switched).</summary>
        internal static void Enforce()
        {
            if (broken) return;
            try
            {
                bool want = QuestLimitsWanted;
                if (getFlag() == want)
                {
                    if (!reported) Report();
                    return;
                }
                setFlag(want);
                applied++;
                if (!reported) Report();
                else if (applied <= 12)
                    Debug.Log("[Recomp] light limits: set again (" + LimitsText() + "), " + applied + " times this start");
            }
            catch (Exception ex)
            {
                broken = true;
                Debug.LogError("[Recomp] light limits: " + ex.Message);
            }
        }

        static void Report()
        {
            reported = true;
            Debug.Log("[Recomp] light limits: " + (QuestLimitsWanted ? "the Quest's" : "URP's desktop limits (-pc-light-limits)") + ", " + LimitsText() +
                      ", the game's shaders have " + QuestLights + " lights and " + ShaderTileWords + " tile words");
        }

        internal static int MaxTileWords => maxTileWordsProp != null ? (int)maxTileWordsProp.GetValue(null) : -1;
        internal static int MaxProbes => maxProbesProp != null ? (int)maxProbesProp.GetValue(null) : -1;

        internal static string LimitsText()
        {
            try
            {
                return $"URP allows {UniversalRenderPipeline.maxVisibleAdditionalLights} lights, {MaxProbes} reflection probes, and {MaxTileWords} tile words";
            }
            catch (Exception ex) { return "limits unreadable (" + ex.Message + ")"; }
        }

        /// <summary>The debug log's header line.</summary>
        internal static string HeaderText()
        {
            if (broken) return "URP's desktop limits (the fix could not be applied)";
            return (QuestLimitsWanted ? "the Quest's, as the game's shaders" : "URP's desktop limits for this start (-pc-light-limits)") +
                   $" ({QuestLights} lights and {ShaderTileWords} tile words in the shaders)";
        }

        // ---------------------------------------------------------------------------------- the tile numbers
        public struct Tiles
        {
            public bool Valid;
            public int Width, Height, TileWidth, TilesX, TilesY, WordsPerTile, Views, LocalLights, Probes;
            public int TotalWords => TilesX * TilesY * WordsPerTile * Views;
            public override string ToString() =>
                !Valid ? "not read" :
                $"{Width}x{Height} px, {TileWidth} px tiles {TilesX}x{TilesY}{(Views > 1 ? " x " + Views + " views" : "")}, {WordsPerTile} words a tile, " +
                $"{TotalWords} words of {ShaderTileWords}{(TotalWords > ShaderTileWords ? " (over)" : "")}, {LocalLights} lights, {(Probes >= 0 ? Probes.ToString(CultureInfo.InvariantCulture) : "?")} reflection probes";
        }

        static FieldInfo fForward, fTileWidth, fTileRes, fWords, fLights, fTileX, fTileY;

        /// <summary>ForwardLights' numbers of the camera's last render (read right after it, endCameraRendering).</summary>
        internal static Tiles ReadTiles(Camera cam, int probes = -1)
        {
            var t = new Tiles { Probes = probes };
            try
            {
                var data = cam.GetUniversalAdditionalCameraData();
                var renderer = data != null ? data.scriptableRenderer as UniversalRenderer : null;
                if (renderer == null) return t;
                const BindingFlags I = BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public;
                if (fForward == null)
                {
                    fForward = typeof(UniversalRenderer).GetField("m_ForwardLights", I);
                    var fl = fForward?.FieldType;
                    fTileWidth = fl?.GetField("m_ActualTileWidth", I);
                    fTileRes = fl?.GetField("m_TileResolution", I);
                    fWords = fl?.GetField("m_WordsPerTile", I);
                    fLights = fl?.GetField("m_LightCount", I);
                    fTileX = fTileRes?.FieldType.GetField("x");
                    fTileY = fTileRes?.FieldType.GetField("y");
                }
                var forward = fForward?.GetValue(renderer);
                if (forward == null || fTileWidth == null || fTileRes == null || fWords == null || fLights == null || fTileX == null) return t;
                object res = fTileRes.GetValue(forward);
                t.TileWidth = (int)fTileWidth.GetValue(forward);
                t.TilesX = (int)fTileX.GetValue(res);
                t.TilesY = (int)fTileY.GetValue(res);
                t.WordsPerTile = (int)fWords.GetValue(forward);
                t.LocalLights = (int)fLights.GetValue(forward);
                t.Width = cam.pixelWidth;
                t.Height = cam.pixelHeight;
                t.Views = cam.stereoEnabled && XRSettings.enabled && XRSettings.stereoRenderingMode != XRSettings.StereoRenderingMode.MultiPass ? 2 : 1;
                t.Valid = true;
            }
            catch (Exception) { }
            return t;
        }

        /// <summary>Reflection probes with a picture whose bounds are in the camera's view (URP culls about the same).</summary>
        internal static int ProbesInView(Camera cam, ReflectionProbe[] probes)
        {
            var planes = GeometryUtility.CalculateFrustumPlanes(cam);
            int n = 0;
            foreach (var p in probes)
                if (p != null && p.isActiveAndEnabled && p.texture != null && GeometryUtility.TestPlanesAABB(planes, p.bounds)) n++;
            return n;
        }

        // ---------------------------------------------------------------------------------- Play (Debug) only
        static bool sampling;
        static readonly Dictionary<string, (Tiles tiles, float time)> lastByCamera = new Dictionary<string, (Tiles, float)>();
        static readonly Dictionary<string, float> nextSample = new Dictionary<string, float>();
        static ReflectionProbe[] probeList = Array.Empty<ReflectionProbe>();
        static float probeListTime = -10f;

        static void AfterCamera(ScriptableRenderContext ctx, Camera cam)
        {
            if (cam == null) return;
            float now = Time.realtimeSinceStartup;
            string key = cam.name;
            if (nextSample.TryGetValue(key, out float due) && now < due) return;
            nextSample[key] = now + 1f;
            if (now - probeListTime > 1f)
            {
                probeListTime = now;
                probeList = UnityEngine.Object.FindObjectsByType<ReflectionProbe>(FindObjectsSortMode.None);
            }
            lastByCamera[key] = (ReadTiles(cam, ProbesInView(cam, probeList)), now);
        }

        /// <summary>The debug log's heartbeat (called once a second by RecompDebugLog, only while its log is open):
        /// per camera rendered in the last two seconds, its light tiles.</summary>
        public static void AppendHeartbeat(StringBuilder sb)
        {
            if (!sampling)
            {
                sampling = true;
                RenderPipelineManager.endCameraRendering += AfterCamera;
            }
            float now = Time.realtimeSinceStartup;
            sb.Append("; light tiles");
            bool any = false;
            foreach (var kv in lastByCamera)
            {
                if (now - kv.Value.time > 2f || !kv.Value.tiles.Valid) continue;
                sb.Append(any ? ", " : " ").Append(kv.Key).Append(' ').Append(kv.Value.tiles.ToString());
                any = true;
            }
            if (!any) sb.Append(" -");
        }
    }
}
