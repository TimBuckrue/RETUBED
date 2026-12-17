using System;
using System.Collections;
using System.Globalization;
using System.IO;
using System.Text;
using Footlong;
using UnityEngine;
using UnityEngine.Rendering.Universal;

namespace PortTest
{
    // -porttest-lightlimits (desktop, Hub): the light limits fix (RecompLightLimits, port/REPAIRS.md #574)
    // on the rendered picture. Run once without -pc-light-limits and once with it (selftest.py's lightlimits and
    // lightlimitsoff): the switch decides the limits at start, the pictures are the same in both runs because the probe
    // switches the limits itself for its comparison.
    //   switch      RecompLightLimits.Read: the switch alone, among other arguments, in capitals, absent; and PcLimits is
    //               what this start's command line says
    //   start       the limits URP reports after the first frame: 32 lights, 32 probes, 4096 tile words (the Quest's),
    //               or 256, 64, 16384 with the switch
    //   fits        with the Quest's limits, the light tiles of both pictures fit the shaders' 4096 words
    //   over        with the desktop limits, the 1280x720 picture's light tiles do not (the over-read this fix removes)
    //   lit         with the Quest's limits, the probe's light lights something in the 1280x720 picture
    // Pictures: a camera of its own (the Hub camera's place, looking 20 degrees down, no post-processing, no MSAA) renders
    // to a texture of 1280x720 and of 2016x2224 (a headset eye), with a realtime point light of its own (intensity 3,
    // range 8 m, 1.5 m ahead, 0.4 m down) off and on, once with the Quest's limits and once with the desktop limits.
    // Files in the -porttest-content folder: porttest_lightlimits_<quest|pc>_<size>_<on|off>.png, and
    // porttest_lightlimits_table.txt: for each size, the light's brightness (on minus off, mean luminance, 0 to 255) in an
    // 8 x 8 grid, top row first, with each limit, and the cells where the desktop limits lose more than half of it.
    // Logs "[PortTest] lightlimits: <check>: PASS|FAIL (...)", "[PortTest] lightlimits: <size> <limits>: <tile numbers>",
    // "[PortTest] lightlimits: RESULT <size>: light missing in N of 64 cells with the desktop limits",
    // and "[PortTest] lightlimits: N passed, M failed".
    public sealed class RecompLightLimitsProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-lightlimits") < 0) return;
            var go = new GameObject("PortTest.LightLimitsProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<RecompLightLimitsProbe>();
        }

        const int Grid = 8;
        const float LitThreshold = 2f;     // on minus off, mean luminance 0..255, for a cell to count as lit
        static readonly Vector2Int[] Sizes = { new Vector2Int(1280, 720), new Vector2Int(2016, 2224) };
        int passed, failed;
        string outDir;

        static void Log(string s) => Debug.Log("[PortTest] lightlimits: " + s);

        void Check(string name, bool ok, string detail)
        {
            if (ok) passed++; else failed++;
            Log($"{name}: {(ok ? "PASS" : "FAIL")} ({detail})");
        }

        static string Limits() => RecompLightLimits.LimitsText();

        IEnumerator Start()
        {
            var args = Environment.GetCommandLineArgs();
            int ai = Array.IndexOf(args, "-porttest-content");
            outDir = ai >= 0 && ai + 1 < args.Length ? args[ai + 1] : RecompPaths.PersistentDataPath;

            bool pc = RecompLightLimits.PcLimits;
            bool given = Array.Exists(args, a => string.Equals(a, RecompLightLimits.Switch, StringComparison.OrdinalIgnoreCase));
            Check("switch",
                RecompLightLimits.Read(new[] { "x.exe", "-pc-light-limits" }) && RecompLightLimits.Read(new[] { "x.exe", "-a", "-PC-LIGHT-LIMITS", "-b" })
                && !RecompLightLimits.Read(new[] { "x.exe", "-pc-light-limit", "pc-light-limits" }) && !RecompLightLimits.Read(null) && pc == given,
                $"Read as expected, PcLimits {pc}, on this command line {given}");

            yield return null;
            yield return null;
            int lights = UniversalRenderPipeline.maxVisibleAdditionalLights, probes = RecompLightLimits.MaxProbes, words = RecompLightLimits.MaxTileWords;
            Check("start", pc ? lights == 256 && probes == 64 && words == 16384 : lights == 32 && probes == 32 && words == 4096,
                  $"{Limits()}, want {(pc ? "256, 64, and 16384" : "32, 32, and 4096")}");

            float t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < 90f && (Singleton<Player>.I == null || Camera.main == null)) yield return null;
            if (Camera.main == null) { Check("scene", false, "no main camera in 90 s"); Done(); yield break; }
            yield return new WaitForSecondsRealtime(3f);

            var main = Camera.main;
            var camGo = new GameObject("PortTest.LightLimitsCamera");
            camGo.transform.SetPositionAndRotation(main.transform.position, Quaternion.Euler(20f, main.transform.eulerAngles.y, 0f));
            var cam = camGo.AddComponent<Camera>();
            cam.enabled = false;
            cam.cullingMask = main.cullingMask;
            cam.clearFlags = main.clearFlags;
            cam.backgroundColor = main.backgroundColor;
            cam.nearClipPlane = main.nearClipPlane;
            cam.farClipPlane = main.farClipPlane;
            cam.fieldOfView = 75f;
            cam.allowMSAA = false;
            cam.allowHDR = main.allowHDR;
            cam.stereoTargetEye = StereoTargetEyeMask.None;
            var data = cam.GetUniversalAdditionalCameraData();
            data.renderPostProcessing = false;
            data.antialiasing = AntialiasingMode.None;

            var lightGo = new GameObject("PortTest.LightLimitsLight");
            lightGo.transform.position = cam.transform.position + cam.transform.forward * 1.5f - Vector3.up * 0.4f;
            var light = lightGo.AddComponent<Light>();
            light.type = LightType.Point;
            light.color = Color.white;
            light.intensity = 3f;
            light.range = 8f;
            light.shadows = LightShadows.None;
            light.renderMode = LightRenderMode.ForcePixel;
            light.enabled = false;
            Log($"camera at {cam.transform.position.ToString("F2")} looking {cam.transform.eulerAngles.ToString("F0")}, light at {lightGo.transform.position.ToString("F2")}");

            var table = new StringBuilder();
            table.Append("Light limits probe: the probe's light (on minus off), mean luminance 0 to 255, in an 8 x 8 grid, top row first.\n");
            table.Append("quest = the Quest's limits (this fix), pc = URP's desktop limits (-pc-light-limits). Missing = lit with quest, under half of that with pc.\n");
            table.Append("This start: ").Append(pc ? "-pc-light-limits given" : "no switch").Append('\n');
            var all = FindObjectsByType<ReflectionProbe>(FindObjectsSortMode.None);
            var tilesQuest = new RecompLightLimits.Tiles[Sizes.Length];
            var tilesPc = new RecompLightLimits.Tiles[Sizes.Length];
            var gridQuest = new float[Sizes.Length][];
            var gridPc = new float[Sizes.Length][];
            try
            {
                foreach (bool quest in new[] { true, false })
                {
                    RecompLightLimits.QuestLimitsWanted = quest;
                    RecompLightLimits.Enforce();
                    for (int s = 0; s < Sizes.Length; s++)
                    {
                        var size = Sizes[s];
                        var rt = new RenderTexture(size.x, size.y, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB) { name = "PortTest light limits", antiAliasing = 1 };
                        var tex = new Texture2D(size.x, size.y, TextureFormat.RGBA32, false);
                        cam.targetTexture = rt;
                        string tag = $"{(quest ? "quest" : "pc")}_{size.x}x{size.y}";
                        int inView = RecompLightLimits.ProbesInView(cam, all);
                        light.enabled = false;
                        cam.Render(); cam.Render();          // the first render after a limit change rebuilds ForwardLights' buffers
                        var off = Grab(rt, tex, tag + "_off");
                        light.enabled = true;
                        cam.Render(); cam.Render();
                        var tiles = RecompLightLimits.ReadTiles(cam, inView);
                        var on = Grab(rt, tex, tag + "_on");
                        light.enabled = false;
                        cam.targetTexture = null;
                        Destroy(tex);
                        rt.Release(); Destroy(rt);
                        var g = Diff(on, off, size.x, size.y);
                        if (quest) { tilesQuest[s] = tiles; gridQuest[s] = g; } else { tilesPc[s] = tiles; gridPc[s] = g; }
                        Log($"{size.x}x{size.y} {(quest ? "quest" : "pc")}: {Limits()}, {tiles}{PastEnd(tiles)}");
                        yield return null;
                    }
                }
            }
            finally
            {
                RecompLightLimits.QuestLimitsWanted = !RecompLightLimits.PcLimits;
                RecompLightLimits.Enforce();
                if (cam != null) cam.targetTexture = null;
                Destroy(camGo);
                Destroy(lightGo);
            }

            for (int s = 0; s < Sizes.Length; s++)
            {
                var size = Sizes[s];
                int missing = 0, litCells = 0;
                var mark = new StringBuilder();
                for (int i = 0; i < Grid * Grid; i++)
                {
                    bool lit = gridQuest[s][i] >= LitThreshold;
                    bool miss = lit && gridPc[s][i] < 0.5f * gridQuest[s][i];
                    if (lit) litCells++;
                    if (miss) missing++;
                    mark.Append(miss ? 'X' : lit ? 'o' : '.');
                    if (i % Grid == Grid - 1) mark.Append('\n');
                }
                table.Append($"\n== {size.x}x{size.y}\n");
                table.Append($"quest: {tilesQuest[s]}{PastEnd(tilesQuest[s])}\n");
                table.Append($"pc:    {tilesPc[s]}{PastEnd(tilesPc[s])}\n");
                table.Append("quest grid:\n").Append(GridText(gridQuest[s]));
                table.Append("pc grid:\n").Append(GridText(gridPc[s]));
                table.Append("cells (o lit with both, X missing with pc, . not lit by the probe's light):\n").Append(mark);
                table.Append($"lit cells {litCells}, missing with pc {missing}\n");
                Log($"RESULT {size.x}x{size.y}: light missing in {missing} of {Grid * Grid} cells with the desktop limits ({litCells} cells lit with the Quest's)");
            }
            try { File.WriteAllText(Path.Combine(outDir, "porttest_lightlimits_table.txt"), table.ToString()); }
            catch (Exception ex) { Log("table not written: " + ex.Message); }

            Check("fits", tilesQuest[0].Valid && tilesQuest[1].Valid && tilesQuest[0].TotalWords <= RecompLightLimits.ShaderTileWords && tilesQuest[1].TotalWords <= RecompLightLimits.ShaderTileWords,
                  $"1280x720 {tilesQuest[0].TotalWords} words, 2016x2224 {tilesQuest[1].TotalWords} words, the shaders have {RecompLightLimits.ShaderTileWords}");
            Check("over", tilesPc[0].Valid && tilesPc[0].TotalWords > RecompLightLimits.ShaderTileWords,
                  $"1280x720 with the desktop limits {tilesPc[0].TotalWords} words");
            int litQuest = 0;
            foreach (var v in gridQuest[0]) if (v >= LitThreshold) litQuest++;
            Check("lit", litQuest > 0, $"{litQuest} of {Grid * Grid} cells lit by the probe's light with the Quest's limits");
            Done();
        }

        void Done() => Log($"{passed} passed, {failed} failed");

        // the tile rows that lie past the shaders' 4096 words (counted from the screen-space origin of the tiles)
        static string PastEnd(RecompLightLimits.Tiles t)
        {
            if (!t.Valid || t.WordsPerTile == 0 || t.TotalWords <= RecompLightLimits.ShaderTileWords) return "";
            int perRow = t.TilesX * t.WordsPerTile;
            int firstRow = RecompLightLimits.ShaderTileWords / perRow;
            int rows = t.TilesY * t.Views;
            return $", tile rows {firstRow} to {rows - 1} of {rows} lie past the shaders' array (about {100 * (rows - firstRow) / System.Math.Max(1, rows)} percent of the picture)";
        }

        Color32[] Grab(RenderTexture rt, Texture2D tex, string tag)
        {
            var prev = RenderTexture.active;
            try
            {
                RenderTexture.active = rt;
                tex.ReadPixels(new Rect(0, 0, rt.width, rt.height), 0, 0, false);
                tex.Apply(false);
            }
            finally { RenderTexture.active = prev; }
            try { File.WriteAllBytes(Path.Combine(outDir, $"porttest_lightlimits_{tag}.png"), tex.EncodeToPNG()); }
            catch (Exception ex) { Log($"png {tag} failed: {ex.Message}"); }
            return tex.GetPixels32();
        }

        // on minus off per grid cell, mean luminance 0..255; cell 0 is the top left (texture rows start at the bottom)
        static float[] Diff(Color32[] on, Color32[] off, int w, int h)
        {
            var sum = new double[Grid * Grid];
            var n = new int[Grid * Grid];
            for (int y = 0; y < h; y++)
            {
                int row = Grid - 1 - y * Grid / h;
                for (int x = 0; x < w; x++)
                {
                    int i = y * w + x;
                    double l1 = 0.2126 * on[i].r + 0.7152 * on[i].g + 0.0722 * on[i].b;
                    double l0 = 0.2126 * off[i].r + 0.7152 * off[i].g + 0.0722 * off[i].b;
                    int c = row * Grid + x * Grid / w;
                    sum[c] += l1 - l0; n[c]++;
                }
            }
            var g = new float[Grid * Grid];
            for (int c = 0; c < g.Length; c++) g[c] = n[c] > 0 ? (float)(sum[c] / n[c]) : 0f;
            return g;
        }

        static string GridText(float[] g)
        {
            var sb = new StringBuilder();
            for (int r = 0; r < Grid; r++)
            {
                for (int c = 0; c < Grid; c++) sb.Append(g[r * Grid + c].ToString("0.0", CultureInfo.InvariantCulture).PadLeft(7));
                sb.Append('\n');
            }
            return sb.ToString();
        }
    }
}
