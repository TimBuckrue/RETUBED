using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using Footlong;
using Footlong.Content;
using Unity.Jobs;
using UnityEngine;
using UnityEngine.Experimental.Rendering;
using UnityEngine.Rendering;
using UnityEngine.SceneManagement;

namespace PortTest
{
    // wp-hitch stage 2: the "Compiling shaders…" screen. HitchProbe 2026-12-08: a cold Vulkan pipeline cache costs
    // 728 ms of in-play hitches in the first pass (11 frames of 31-141 ms) and 22 ms warm: first-use pipeline
    // compilation. Fix: on the first launch (or whenever the caches are cold / the stamp is stale) warm the recorded
    // pipeline states up behind the game's own loading screen, then fade into the main menu.
    //
    // Mechanism: a GraphicsStateCollection recorded in a DEVELOPMENT player (tracing does not work in release builds:
    // Unity manual "Trace and manage PSO data collections"; confirmed by the release runs) with -porttest-pso-record,
    // in headset sessions (a pipeline state includes the render pass: XR eye textures, multiview, MSAA - the desktop
    // window's states are different), saved to <content>/shader_warmup/vulkan.graphicsstate (appended per session).
    // The release player loads the file and creates the pipelines with WarmUpProgressively; Unity's VkPipelineCache
    // and the driver's cache keep them on disk for later launches.
    //
    // At the opening, after the three logo screens, when the first content scene (StartScreen) is activated:
    //   FLSceneManager.CancelFadeIn() and ViewFade black (the game's own pattern, SosigExtruder), the scene manager's
    //   loadingScreenPrefab instantiated (the scene-transition loading screen: sosig tube animation), its TMP text set to
    //   "Compiling shaders…", progress bar on, OverlayRenderer.Show (PC: PCOverlayQuad, #316); the shader bundles
    //   (<content>/shader_warmup/shader_bundles.json, tools/shader_bundles.py) loaded through ContentLoadManager
    //   (refcounted) so the collection's shaders exist; the collection loaded and warmed (progress = completed / total);
    //   then the loading screen destroyed, the bundles released, ViewFade.FadeToColor(clear, 0.25) into the menu.
    // When: Vulkan, a collection file exists and loads with > 0 states, and (Unity's PSO cache was not loaded at this
    //   launch - read from our own player log: "Vulkan PSO: Cache data successfully loaded" absent - or the stamp
    //   <temporaryCachePath>/shader_warmup_stamp.json is missing / incomplete / differs: game, port build GUID, Unity,
    //   API, GPU vendor / device / driver string, quality level, XR on, collection SHA-1). The stamp lives next to
    //   Unity's vulkan_pso_cache.bin so both go together (a %TEMP% clean-up removes both). Nothing is shown when any
    //   condition fails; the reason is logged ("[PortTest] warmup: ...").
    // Flags: -porttest-shader-warmup force|skip; -porttest-shader-warmup-collection <file>; any -porttest-auto run skips
    //   unless force or -porttest-shader-warmup-probe. -porttest-pso-record [file]: development player only, record
    //   instead of warming (appends to the file; saved every 60 s and at quit, then reloaded and counted).
    // -porttest-shader-warmup-probe: checks W1-W7 (panel with exactly that text, progress advances, black during, fade to
    //   clear, StartScreen reached, stamp written / second run skipped, no panel without a collection); logs
    //   "[PortTest] warmup: PASS|FAIL ..." and "N passed, M failed"; quits 3 s later with -porttest-auto.
    public sealed class ShaderWarmup : MonoBehaviour
    {
        public const string Text = "Compiling shaders…";
        const BindingFlags Any = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static | BindingFlags.Instance;
        public static bool Active { get; private set; }

        static string[] A => Environment.GetCommandLineArgs();
        static bool Has(string n) => Array.IndexOf(A, n) >= 0;
        static string Arg(string n) { int i = Array.IndexOf(A, n); return i >= 0 && i + 1 < A.Length && !A[i + 1].StartsWith("-") ? A[i + 1] : null; }
        static void Log(string s) => Debug.Log("[PortTest] warmup: " + s);
        static string ContentDir => Arg("-footlong-content") ?? Arg("-porttest-content") ?? RecompPaths.PersistentDataPath;
        static string WarmupDir => Path.Combine(ContentDir, "shader_warmup");
        static string CollectionPath { get { var p = Arg("-porttest-shader-warmup-collection") ?? "vulkan.graphicsstate"; return Path.IsPathRooted(p) ? p : Path.Combine(WarmupDir, p); } }   // a bare name: <content>/shader_warmup/<name>
        static string StampPath => Path.Combine(Application.temporaryCachePath, "shader_warmup_stamp.json");

        // ------------------------------------------------------------------ recording (development player)

        static string recordPath;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void InstallRecorder()
        {
            if (!Has("-porttest-pso-record")) return;
            recordPath = Arg("-porttest-pso-record") ?? CollectionPath;
            if (!Path.IsPathRooted(recordPath)) recordPath = Path.Combine(WarmupDir, recordPath);   // a bare name: <content>/shader_warmup/<name>
            if (!Debug.isDebugBuild)
            {
                Debug.LogWarning("[PortTest] pso record: this is a RELEASE player; GraphicsStateCollection tracing needs a development build (PORTTEST_RELEASE unset). Nothing is recorded.");
                return;
            }
            Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(recordPath)));
            var c = HitchSampler.SharedTrace(recordPath);
            Debug.Log($"[PortTest] pso record: {(c != null ? "tracing" : "FAILED to trace (" + HitchSampler.TraceState + ")")} into {recordPath} (XR active {UnityEngine.XR.XRSettings.isDeviceActive} - record in the headset)");
            if (c == null) return;
            var go = new GameObject("PortTest.PsoRecorder");
            DontDestroyOnLoad(go);
            go.AddComponent<Recorder>();
        }

        sealed class Recorder : MonoBehaviour
        {
            float next;
            void Update()
            {
                if (Time.realtimeSinceStartup < next) return;
                next = Time.realtimeSinceStartup + 60f;
                Save("periodic");
            }
            void OnApplicationQuit() { Save("quit"); Verify(); }

            static void Save(string why)
            {
                var c = HitchSampler.SharedTrace(null);
                if (c == null) return;
                try
                {
                    c.EndTrace();
                    bool ok = c.SaveToFile(recordPath);
                    Debug.Log($"[PortTest] pso record ({why}): saved {ok}: {c.variantCount} variants, {c.totalGraphicsStateCount} states, quality '{c.qualityLevelName}', {c.graphicsDeviceType}/{c.runtimePlatform} -> {recordPath}");
                    if (why != "quit") c.BeginTrace();
                }
                catch (Exception e) { Debug.LogError("[PortTest] pso record: save failed: " + e); }
            }

            // reload what was written and check that its shaders resolve in this player (bundle shaders are matched by
            // the identity the trace stored; this is the check that the release warm-up will find them too)
            static void Verify()
            {
                try
                {
                    var v = new GraphicsStateCollection();
                    bool ok = v.LoadFromFile(recordPath);
                    var list = new List<GraphicsStateCollection.ShaderVariant>();
                    v.GetVariants(list);
                    Debug.Log($"[PortTest] pso record: reload {ok}: {v.variantCount} variants ({list.Count(x => x.shader == null)} with an unresolved shader - expected for content-bundle shaders: the warm-up loads them by GUID itself), {v.totalGraphicsStateCount} states; " +
                              $"shaders: {string.Join(", ", list.Where(x => x.shader != null).Select(x => x.shader.name).Distinct().OrderBy(x => x).Take(60))}");
                }
                catch (Exception e) { Debug.LogError("[PortTest] pso record: verify failed: " + e); }
            }
        }

        // ------------------------------------------------------------------ warm-up

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (!GameBoot.Enabled) return;   // the opening is the kit's GameBoot (-porttest-boot)
            var go = new GameObject("PortTest.ShaderWarmup");
            DontDestroyOnLoad(go);
            go.AddComponent<ShaderWarmup>();
        }

        [Serializable]
        public class Stamp
        {
            public string game, build, unity, api, gpu, driver, quality, collectionSha1;
            public bool xr, completed;
            public int states, warmed;
            public string written;
            public string Key() => $"{game}|{build}|{unity}|{api}|{gpu}|{driver}|{quality}|{xr}|{collectionSha1}";
        }

        static Stamp Current(string sha1) => new Stamp
        {
            game = string.IsNullOrEmpty(Application.version) ? "unknown" : Application.version, build = Application.buildGUID, unity = Application.unityVersion,
            api = SystemInfo.graphicsDeviceType.ToString(), gpu = $"{SystemInfo.graphicsDeviceVendorID:X4}:{SystemInfo.graphicsDeviceID:X4} {SystemInfo.graphicsDeviceName}",
            driver = SystemInfo.graphicsDeviceVersion, quality = QualitySettings.names.Length > 0 ? QualitySettings.names[QualitySettings.GetQualityLevel()] : "?",
            xr = UnityEngine.XR.XRSettings.isDeviceActive, collectionSha1 = sha1,
        };

        static string Sha1(string path)
        {
            using (var s = File.OpenRead(path)) using (var h = SHA1.Create())
                return BitConverter.ToString(h.ComputeHash(s)).Replace("-", "").ToLowerInvariant();
        }

        // Unity's own cache state at this launch, from our player log (written before any script runs)
        static (bool? loaded, string line) UnityCacheState()
        {
            try
            {
                string log = Application.consoleLogPath;
                if (!string.IsNullOrEmpty(log) && File.Exists(log))
                {
                    string text;
                    using (var fs = new FileStream(log, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                    using (var r = new StreamReader(fs))
                    {
                        var buf = new char[4 << 20];
                        int n = r.ReadBlock(buf, 0, buf.Length);
                        text = new string(buf, 0, n);
                    }
                    var lines = text.Split('\n').Where(l => l.StartsWith("Vulkan PSO:")).Select(l => l.Trim()).ToList();
                    if (lines.Count > 0)
                    {
                        var ok = lines.FirstOrDefault(l => l.Contains("Cache data successfully loaded"));
                        return (ok != null, ok ?? lines[0]);
                    }
                }
            }
            catch (Exception e) { return (null, "log unreadable: " + e.GetType().Name); }
            string pso = Path.Combine(Application.temporaryCachePath, "vulkan_pso_cache.bin");
            return (null, File.Exists(pso) ? "no 'Vulkan PSO:' log line; cache file present" : "no 'Vulkan PSO:' log line; no cache file");
        }

        // ---- probe bookkeeping
        bool probe;
        int passed, failed;
        void Check(string what, bool ok, string detail = null)
        {
            if (!probe) return;
            if (ok) passed++; else failed++;
            Debug.Log($"[PortTest] warmup: {(ok ? "PASS" : "FAIL")} {what}{(detail != null ? " | " + detail : "")}");
        }
        void EndProbe()
        {
            if (!probe) return;
            Log($"probe: {passed} passed, {failed} failed");
            if (Has("-porttest-auto")) StartCoroutine(QuitSoon());
        }
        IEnumerator QuitSoon() { yield return new WaitForSecondsRealtime(3f); Application.Quit(0); }

        static float FadeAlpha()
        {
            try { return ((Color)typeof(ViewFade).GetField("currentColor", Any).GetValue(null)).a; } catch (Exception) { return -1f; }
        }

        int sceneLoads;
        bool holdBlack;
        void OnEnable() => SceneManager.sceneLoaded += OnLoaded;
        void OnDisable() => SceneManager.sceneLoaded -= OnLoaded;
        void OnLoaded(Scene s, LoadSceneMode m) { if (m == LoadSceneMode.Single) sceneLoads++; }

        void LateUpdate()
        {
            if (!holdBlack) return;
            try
            {
                FLSceneManager.CancelFadeIn();   // the transition's FadeInAfterDelay (black 0.6 s, then clear over 0.5 s)
                if (FadeAlpha() < 0.999f) ViewFade.FadeToColor(new Color(0f, 0f, 0f), 0f);
            }
            catch (Exception) { }
            // W3a samples here, after the hold: the value the frame is rendered with (a coroutine sample can see the
            // game's fade step of this frame before the hold undoes it - the 0.987 of the 10:45 run)
            if (sampleAlpha) alphas.Add(FadeAlpha());
        }
        bool sampleAlpha;
        readonly List<float> alphas = new List<float>();

        /// <summary>True once the warm-up has decided not to run, or has finished (HitchProbe waits for it).</summary>
        public static bool Finished { get; private set; }

        IEnumerator Start()
        {
            yield return Run();
            Finished = true;
        }

        IEnumerator Run()
        {
            probe = Has("-porttest-shader-warmup-probe");
            string mode = Arg("-porttest-shader-warmup") ?? "auto";
            if (Has("-porttest-pso-record")) { Log("not run: recording mode (-porttest-pso-record)"); yield break; }
            if (mode == "skip") { Log("not run: -porttest-shader-warmup skip"); EndProbe(); yield break; }
            if (Has("-porttest-auto") && mode != "force" && !probe) { Log("not run: automated run (-porttest-auto; use -porttest-shader-warmup force)"); yield break; }
            if (SystemInfo.graphicsDeviceType != GraphicsDeviceType.Vulkan) { Log($"not run: graphics API {SystemInfo.graphicsDeviceType} (the collection is Vulkan's)"); EndProbe(); yield break; }

            // the collection must exist and hold states before anything is shown
            string path = CollectionPath;
            if (!File.Exists(path))
            {
                Log($"not run: no recorded collection at {path} - no screen (record one with a development build and -porttest-pso-record)");
                Check("W7 no collection -> no panel", true, path);
                EndProbe(); yield break;
            }
            // the recorded file is JSON (m_VariantInfoMap: shaderName, shaderAssetGUID, keywordNames, subShaderIndex,
            // passIndex, graphicsStateInfoSet -> m_VertexLayoutInfoMap / m_RenderPassInfoMap / m_RenderStateMap)
            Recording rec = null; int fileStates;
            try { rec = Recording.Read(path); fileStates = rec.States; }
            catch (Exception e) { fileStates = -1; Log("collection unreadable: " + e.GetType().Name + " " + e.Message); }
            if (fileStates <= 0)
            {
                Log($"not run: collection {path} has {fileStates} recorded states - no screen");
                Check("W7 empty collection -> no panel", true, path);
                EndProbe(); yield break;
            }
            string sha1 = Sha1(path);
            var now = Current(sha1);
            Stamp old = null;
            try { if (File.Exists(StampPath)) old = JsonUtility.FromJson<Stamp>(File.ReadAllText(StampPath)); } catch (Exception) { old = null; }
            var (loaded, cacheLine) = UnityCacheState();
            var reasons = new List<string>();
            if (mode == "force") reasons.Add("forced");
            if (loaded == false) reasons.Add("Unity PSO cache not loaded at start (" + cacheLine + ")");
            if (loaded == null && !File.Exists(Path.Combine(Application.temporaryCachePath, "vulkan_pso_cache.bin"))) reasons.Add("no Unity PSO cache file");
            if (old == null) reasons.Add("no stamp at " + StampPath);
            else if (!old.completed) reasons.Add("last warm-up did not complete");
            else if (old.Key() != now.Key()) reasons.Add($"stamp differs (was {old.Key()})");
            Log($"collection {path}: {fileStates} states, sha1 {sha1}; Unity cache: {cacheLine}; stamp {(old != null ? old.Key() : "none")}; " +
                (reasons.Count > 0 ? "WARM-UP NEEDED: " + string.Join("; ", reasons) : "not needed (Unity cache loaded and stamp matches)"));
            if (reasons.Count == 0)
            {
                Check("W6 second launch skips the warm-up (cache loaded, stamp matches)", loaded == true, cacheLine);
                EndProbe(); yield break;
            }

            // wait for the first content scene of the opening: Player, the scene manager with its loading-screen prefab
            float w0 = Time.realtimeSinceStartup;
            GameObject prefab = null;
            while (true)
            {
                if (sceneLoads > 0 && Singleton<Player>.I != null && Singleton<FLSceneManager>.I != null)
                {
                    prefab = typeof(FLSceneManager).GetField("loadingScreenPrefab", Any)?.GetValue(Singleton<FLSceneManager>.I) as GameObject;
                    if (prefab != null) break;
                }
                if (Time.realtimeSinceStartup - w0 > 300f) { Log("not run: no content scene with a loading-screen prefab within 300 s"); Check("W1 panel shown", false, "no scene"); EndProbe(); yield break; }
                yield return null;
            }
            Active = true;
            holdBlack = true;
            LateUpdate();
            float tStart = Time.realtimeSinceStartup;

            // the panel
            GameObject screenGo = null; LoadingScreen screen = null; Component tmp = null; PropertyInfo textProp = null;
            try
            {
                screenGo = Instantiate(prefab);
                screenGo.name = "Shader warm-up loading screen (port)";
                DontDestroyOnLoad(screenGo);
                screen = screenGo.GetComponent<LoadingScreen>();
                foreach (var c in screenGo.GetComponentsInChildren<Component>(true))
                {
                    if (c == null) continue;
                    var p = c.GetType().GetProperty("text", BindingFlags.Public | BindingFlags.Instance);
                    if (p != null && p.PropertyType == typeof(string) && c.GetType().FullName.StartsWith("TMPro.")) { tmp = c; textProp = p; break; }
                }
                textProp?.SetValue(tmp, Text);
                screen.SetProgressBarActive(true);
                screen.SetProgressBarFill(0f);
                screen.overlay.Show();
            }
            catch (Exception e)
            {
                Log("panel failed - warm-up not run: " + e);
                if (screenGo != null) Destroy(screenGo);
                holdBlack = false; Active = false;
                ViewFade.FadeToColor(default, 0.25f);
                Check("W1 panel shown", false, e.GetType().Name);
                EndProbe(); yield break;
            }
            yield return null;
            yield return null;
            string shown = textProp?.GetValue(tmp) as string ?? "";
            string codes = string.Join(" ", shown.Select(ch => $"U+{(int)ch:X4}"));
            Log($"panel shown {Time.realtimeSinceStartup - tStart:0.00} s after the scene was ready; text code points {codes}");
            bool quad = screen.overlay != null && screen.overlay.GetComponents<Component>().Any(c => c != null && c.GetType().Name == "PCOverlayQuad");
            Check("W1 panel shown with exactly \"Compiling shaders\\u2026\"", screenGo.activeInHierarchy && shown == Text && shown.EndsWith("…") && quad,
                $"last code point U+{(shown.Length > 0 ? (int)shown[shown.Length - 1] : 0):X4}, length {shown.Length} (want {Text.Length}), TMP {tmp?.GetType().Name ?? "none"}, overlay quad {quad}");

            var fills = new List<float>();
            alphas.Clear(); sampleAlpha = true;   // sampled in LateUpdate after the hold, i.e. what is rendered
            void Progress(float p)
            {
                screen.SetProgressBarFill(Mathf.Clamp01(p));
                fills.Add(ReadFill(screen));
            }

            // 1) the recorded shaders, loaded by their asset GUID (= the content bundles' container keys) through the
            //    game's content system; built-in / package shaders are found by name
            var loader = new ShaderLoader();
            yield return loader.Load(rec, p => Progress(0.1f * p));
            // 2) the collection, built with the public API against these Shader objects (the release player cannot
            //    resolve bundle shaders in a recorded file: 268 of 280 variants unresolved on 2026-12-08). Each recorded
            //    variant's states are decoded by the engine itself from a one-variant "carrier" file whose variant is a
            //    shader the player does resolve, then added to the real (shader, pass, keywords) with
            //    AddGraphicsStateForVariant.
            var gsc = new GraphicsStateCollection();
            var build = new CarrierBuild(rec, path, loader.ByGuid, loader.ByName);
            yield return build.Run(gsc, p => Progress(0.1f + 0.1f * p));
            int total = gsc.totalGraphicsStateCount;
            Log($"collection built: {gsc.variantCount} variants, {total} states (recorded {rec.Variants.Count} variants, {rec.States} states); {build.Summary}; {loader.Summary}");
            // 3) warm up, a few states per frame (the loading screen keeps animating)
            int batch = 8, stalled = 0, lastDone = -1, done = 0;
            JobHandle? h = null;
            float wStart = Time.realtimeSinceStartup;
            bool fallback = false;
            while (total > 0)
            {
                if (h.HasValue && !h.Value.IsCompleted) { yield return null; continue; }
                if (h.HasValue) { h.Value.Complete(); h = null; }
                done = gsc.completedWarmupCount;
                Progress(0.2f + 0.8f * done / total);
                if (done >= total) break;
                if (done == lastDone) { if (++stalled > 120 && !fallback) { fallback = true; Log($"no progress at {done}/{total}: WarmUp() for the rest"); h = gsc.WarmUp(default); continue; } }
                else stalled = 0;
                if (fallback && stalled > 600) { Log($"stuck at {done}/{total} - giving up"); break; }
                lastDone = done;
                if (Time.realtimeSinceStartup - wStart > 300f) { Log($"time cap: {done}/{total} after 300 s"); break; }
                float ms = Time.unscaledDeltaTime * 1000f;
                batch = ms > 25f ? System.Math.Max(1, batch / 2) : ms < 14f ? System.Math.Min(256, batch * 2) : batch;
                if (!fallback) h = gsc.WarmUpProgressively(batch, default);
                yield return null;
            }
            float warmSeconds = Time.realtimeSinceStartup - wStart;
            Progress(1f);
            Log($"warm-up {(done >= total && total > 0 ? "complete" : "INCOMPLETE")}: {done}/{total} states in {warmSeconds:0.0} s (last batch {batch})");
            yield return new WaitForSecondsRealtime(0.25f);

            // 4) close: panel off, bundles released, fade into the menu
            Destroy(screenGo);
            loader.Release();
            sampleAlpha = false;
            holdBlack = false;
            float tFade = Time.realtimeSinceStartup;
            ViewFade.FadeToColor(default, 0.25f);
            Active = false;
            now.states = total; now.warmed = done; now.completed = total > 0 && done >= total; now.written = DateTime.Now.ToString("s");
            try { Directory.CreateDirectory(Path.GetDirectoryName(StampPath)); File.WriteAllText(StampPath, JsonUtility.ToJson(now, true)); Log("stamp written " + StampPath); }
            catch (Exception e) { Log("stamp not written: " + e.Message); }

            if (!probe) yield break;
            var after = new List<(float t, float a)>();
            while (Time.realtimeSinceStartup - tFade < 0.8f) { after.Add((Time.realtimeSinceStartup - tFade, FadeAlpha())); yield return null; }
            Check("W2 progress advances to full", fills.Count >= 3 && fills.Distinct().Count() >= 3 && fills.Last() >= 0.999f && fills.First() <= fills.Last(),
                $"{fills.Count} samples, first {fills.FirstOrDefault():0.000}, last {fills.LastOrDefault():0.000}, distinct {fills.Distinct().Count()}");
            Check("W3a view black during the warm-up", alphas.Count > 0 && alphas.All(a => a >= 0.99f), $"min alpha {(alphas.Count > 0 ? alphas.Min() : -1f):0.000}");
            float clearAt = after.Where(x => x.a <= 0.01f).Select(x => x.t).DefaultIfEmpty(-1f).First();
            bool between = after.Any(x => x.a > 0.05f && x.a < 0.95f);
            Check("W3b fade to the menu over ~0.25 s", clearAt >= 0.15f && clearAt <= 0.5f && between, $"clear after {clearAt:0.000} s, in-between frame {between}");
            var cur = typeof(FLSceneManager).GetProperty("_currentScene", Any)?.GetValue(null) ?? typeof(FLSceneManager).GetField("_currentScene", Any)?.GetValue(null);
            string curName = cur is UnityEngine.Object o ? o.name : cur?.ToString() ?? "null";
            bool wantStart = Arg("-porttest-scene-ref") == null;
            Check("W4 StartScreen reached", !wantStart || curName.Contains("StartScreen"), $"current scene {curName}{(wantStart ? "" : " (scene-ref run: not required)")}");
            Stamp back = null; try { back = JsonUtility.FromJson<Stamp>(File.ReadAllText(StampPath)); } catch (Exception) { }
            Check("W5 stamp written and complete", back != null && back.completed && back.Key() == now.Key(), back != null ? $"{back.warmed}/{back.states}, key {back.Key()}" : "no stamp");
            EndProbe();
        }

        static float ReadFill(LoadingScreen s)
        {
            try { return ((UnityEngine.UI.Image)typeof(LoadingScreen).GetField("progressFill", Any).GetValue(s)).fillAmount; } catch (Exception) { return -1f; }
        }

        // ------------------------------------------------------------------ the recorded file (JSON)

        sealed class JRaw { public readonly string S; public JRaw(string s) { S = s; } }   // numbers / true / false / null, kept verbatim (ulong keys)

        static class MiniJson
        {
            public static object Parse(string t) { int i = 0; return Value(t, ref i); }
            static void Ws(string t, ref int i) { while (i < t.Length && char.IsWhiteSpace(t[i])) i++; }
            static object Value(string t, ref int i)
            {
                Ws(t, ref i);
                char c = t[i];
                if (c == '{')
                {
                    i++; var o = new List<KeyValuePair<string, object>>();
                    Ws(t, ref i); if (t[i] == '}') { i++; return o; }
                    while (true)
                    {
                        Ws(t, ref i); string k = Str(t, ref i); Ws(t, ref i);
                        if (t[i] != ':') throw new FormatException("':' expected at " + i);
                        i++; o.Add(new KeyValuePair<string, object>(k, Value(t, ref i))); Ws(t, ref i);
                        if (t[i] == ',') { i++; continue; }
                        if (t[i] == '}') { i++; return o; }
                        throw new FormatException("',' or '}' expected at " + i);
                    }
                }
                if (c == '[')
                {
                    i++; var a = new List<object>();
                    Ws(t, ref i); if (t[i] == ']') { i++; return a; }
                    while (true)
                    {
                        a.Add(Value(t, ref i)); Ws(t, ref i);
                        if (t[i] == ',') { i++; continue; }
                        if (t[i] == ']') { i++; return a; }
                        throw new FormatException("',' or ']' expected at " + i);
                    }
                }
                if (c == '"') return Str(t, ref i);
                int s = i;
                while (i < t.Length && t[i] != ',' && t[i] != '}' && t[i] != ']' && !char.IsWhiteSpace(t[i])) i++;
                return new JRaw(t.Substring(s, i - s));
            }
            static string Str(string t, ref int i)
            {
                if (t[i] != '"') throw new FormatException("string expected at " + i);
                var sb = new StringBuilder(); i++;
                while (t[i] != '"')
                {
                    char c = t[i++];
                    if (c != '\\') { sb.Append(c); continue; }
                    char e = t[i++];
                    switch (e)
                    {
                        case 'n': sb.Append('\n'); break; case 'r': sb.Append('\r'); break; case 't': sb.Append('\t'); break;
                        case 'b': sb.Append('\b'); break; case 'f': sb.Append('\f'); break;
                        case 'u': sb.Append((char)Convert.ToInt32(t.Substring(i, 4), 16)); i += 4; break;
                        default: sb.Append(e); break;
                    }
                }
                i++;
                return sb.ToString();
            }
            public static string Write(object v) { var sb = new StringBuilder(); W(v, sb); return sb.ToString(); }
            static void W(object v, StringBuilder sb)
            {
                switch (v)
                {
                    case List<KeyValuePair<string, object>> o:
                        sb.Append('{');
                        for (int k = 0; k < o.Count; k++) { if (k > 0) sb.Append(','); S(o[k].Key, sb); sb.Append(':'); W(o[k].Value, sb); }
                        sb.Append('}'); break;
                    case List<object> a:
                        sb.Append('[');
                        for (int k = 0; k < a.Count; k++) { if (k > 0) sb.Append(','); W(a[k], sb); }
                        sb.Append(']'); break;
                    case string s: S(s, sb); break;
                    case JRaw r: sb.Append(r.S); break;
                    default: sb.Append("null"); break;
                }
            }
            static void S(string s, StringBuilder sb)
            {
                sb.Append('"');
                foreach (char c in s)
                {
                    if (c == '"' || c == '\\') sb.Append('\\').Append(c);
                    else if (c < 0x20) sb.Append("\\u").Append(((int)c).ToString("x4"));
                    else sb.Append(c);
                }
                sb.Append('"');
            }
            public static object Get(object o, string key) => o is List<KeyValuePair<string, object>> kv ? kv.FirstOrDefault(p => p.Key == key).Value : null;
            public static string Text(object o) => o is string s ? s : o is JRaw r ? r.S : null;
            public static long Num(object o) => long.TryParse(Text(o), out var v) ? v : 0;
        }

        sealed class Recording
        {
            public sealed class V
            {
                public object Entry;   // {first, second}
                public string Shader, Guid, Keywords;
                public int Sub, Pass;
                public List<object> States;
            }
            public object Root;
            public readonly List<V> Variants = new List<V>();
            public readonly Dictionary<string, Dictionary<string, object>> Maps = new Dictionary<string, Dictionary<string, object>>();   // map name -> raw key -> entry
            public int States;
            public static readonly string[] MapNames = { "m_VertexLayoutInfoMap", "m_RenderPassInfoMap", "m_RenderStateMap" };
            public static readonly string[] RefNames = { "vertexLayout", "renderPass", "renderState" };

            public static Recording Read(string path)
            {
                var r = new Recording { Root = MiniJson.Parse(File.ReadAllText(path)) };
                foreach (var e in (List<object>)MiniJson.Get(r.Root, "m_VariantInfoMap") ?? new List<object>())
                {
                    var s = MiniJson.Get(e, "second");
                    var v = new V
                    {
                        Entry = e, Shader = MiniJson.Text(MiniJson.Get(s, "shaderName")), Guid = MiniJson.Text(MiniJson.Get(s, "shaderAssetGUID")),
                        Keywords = MiniJson.Text(MiniJson.Get(s, "keywordNames")) ?? "", Sub = (int)MiniJson.Num(MiniJson.Get(s, "subShaderIndex")),
                        Pass = (int)MiniJson.Num(MiniJson.Get(s, "passIndex")), States = MiniJson.Get(s, "graphicsStateInfoSet") as List<object> ?? new List<object>(),
                    };
                    r.Variants.Add(v); r.States += v.States.Count;
                }
                foreach (var m in MapNames)
                {
                    var d = new Dictionary<string, object>();
                    foreach (var e in (List<object>)MiniJson.Get(r.Root, m) ?? new List<object>()) d[MiniJson.Text(MiniJson.Get(e, "first"))] = e;
                    r.Maps[m] = d;
                }
                return r;
            }

            /// <summary>The recorded file with one variant: template's identity, the given states, only the map entries they use.</summary>
            public string Carrier(V template, List<object> states)
            {
                var root = new List<KeyValuePair<string, object>>();
                foreach (var kv in (List<KeyValuePair<string, object>>)Root)
                {
                    int mi = Array.IndexOf(MapNames, kv.Key);
                    if (kv.Key == "m_VariantInfoMap")
                    {
                        var second = ((List<KeyValuePair<string, object>>)MiniJson.Get(template.Entry, "second"))
                            .Select(p => p.Key == "graphicsStateInfoSet" ? new KeyValuePair<string, object>(p.Key, states) : p).ToList();
                        var entry = new List<KeyValuePair<string, object>> { new KeyValuePair<string, object>("first", MiniJson.Get(template.Entry, "first")), new KeyValuePair<string, object>("second", second) };
                        root.Add(new KeyValuePair<string, object>(kv.Key, new List<object> { entry }));
                    }
                    else if (mi >= 0)
                    {
                        var keys = new HashSet<string>(states.Select(st => MiniJson.Text(MiniJson.Get(st, RefNames[mi]))));
                        root.Add(new KeyValuePair<string, object>(kv.Key, Maps[kv.Key].Where(p => keys.Contains(p.Key)).Select(p => p.Value).ToList()));
                    }
                    else root.Add(kv);
                }
                return MiniJson.Write(root);
            }
        }

        // ------------------------------------------------------------------ loading the recorded shaders

        static readonly Type Clm = typeof(ContentLoadManager);
        static IDictionary BundlesByName => Clm.GetField("BundlesByName", Any)?.GetValue(null) as IDictionary;

        // Why 17 shaders from 29 bundles on 2026-12-08: AssetBundle.LoadAllAssets<Shader> returns only shaders listed in
        // a bundle's container; 72 of the 137 Shader objects are listed and 55 of those are in footlong.base, the
        // module's main bundle, which ContentLoadManager loads as its persistent bundle (not through BundleLoadData),
        // so it was skipped; 32 are in 13 scene bundles (only with their scene) and 33 are unlisted dependency copies.
        // Now: by asset GUID = container key (263 of the 280 recorded variants' shaderAssetGUIDs are container keys),
        // from the already loaded bundle (AssetBundle.GetAllLoadedAssetBundles, e.g. footlong.base) or through
        // ContentLoadManager (refcounted); else through a listed Material that uses it; else by name among the loaded
        // shaders (PC-build / package shaders, Resources.FindObjectsOfTypeAll).
        sealed class ShaderLoader
        {
            public readonly Dictionary<string, Shader> ByGuid = new Dictionary<string, Shader>();
            public readonly Dictionary<string, Shader> ByName = new Dictionary<string, Shader>();
            readonly List<object> held = new List<object>();
            int viaGuid, viaMaterial, viaName, missing;
            readonly List<string> missingNames = new List<string>();
            public string Summary => $"shaders: {viaGuid} by GUID, {viaMaterial} through a material, {viaName} by name, {missing} not loadable ({string.Join(", ", missingNames.Take(12))}); {held.Count} bundles held";

            AssetBundle Bundle(string name)
            {
                foreach (var b in AssetBundle.GetAllLoadedAssetBundles()) if (b != null && b.name == name) return b;
                var dict = BundlesByName;
                object data = dict != null && dict.Contains(name) ? dict[name] : null;
                if (data == null) return null;
                Clm.GetMethod("LoadBundle", Any)?.Invoke(null, new[] { data });
                var bundle = data.GetType().GetField("LoadedBundle", Any)?.GetValue(data) as AssetBundle;
                if (bundle != null) { Clm.GetMethod("IncrementBundleRefCount", Any)?.Invoke(null, new[] { data }); held.Add(data); }
                return bundle;
            }

            public IEnumerator Load(Recording rec, Action<float> progress)
            {
                foreach (var s in Resources.FindObjectsOfTypeAll<Shader>()) if (s != null && !ByName.ContainsKey(s.name)) ByName[s.name] = s;
                List<object> rows = new List<object>();
                string map = Path.Combine(WarmupDir, "shader_bundles.json");
                try { rows = MiniJson.Get(MiniJson.Parse(File.ReadAllText(map)), "shaders") as List<object> ?? rows; }
                catch (Exception e) { Log($"{map} unreadable ({e.GetType().Name}): bundle shaders cannot be loaded (tools/shader_bundles.py --out {map})"); }
                var listedByKey = new Dictionary<string, object>();
                var matByName = new Dictionary<string, object>();
                foreach (var r in rows)
                {
                    if (MiniJson.Text(MiniJson.Get(r, "scene")) == "true") continue;
                    string rkey = MiniJson.Text(MiniJson.Get(r, "key"));
                    if (!string.IsNullOrEmpty(rkey) && MiniJson.Text(MiniJson.Get(r, "listed")) == "true" && !listedByKey.ContainsKey(rkey))
                        listedByKey[rkey] = r;
                    string rname = MiniJson.Text(MiniJson.Get(r, "name"));
                    if (!string.IsNullOrEmpty(rname) && !matByName.ContainsKey(rname) && (MiniJson.Get(r, "materials") as List<object>)?.Count > 0)
                        matByName[rname] = r;
                }
                var need = rec.Variants.Where(v => v.States.Count > 0).Select(v => (v.Guid, v.Shader)).Distinct().ToList();
                var sw = System.Diagnostics.Stopwatch.StartNew();
                int n = 0;
                foreach (var (guid, name) in need)
                {
                    progress((float)n++ / need.Count);
                    Shader s = null;
                    try
                    {
                        if (!string.IsNullOrEmpty(guid) && listedByKey.TryGetValue(guid, out var row))
                        {
                            s = Bundle(MiniJson.Text(MiniJson.Get(row, "bundle")))?.LoadAsset<Shader>(guid);
                            if (s != null) viaGuid++;
                        }
                        if (s == null && !string.IsNullOrEmpty(name) && matByName.TryGetValue(name, out var mrow))
                        {
                            var b = Bundle(MiniJson.Text(MiniJson.Get(mrow, "bundle")));
                            var mat = b?.LoadAsset<Material>(MiniJson.Text(((List<object>)MiniJson.Get(mrow, "materials"))[0]));
                            s = mat != null ? mat.shader : null;
                            if (s != null) viaMaterial++;
                        }
                        if (s == null && name != null && ByName.TryGetValue(name, out var byName)) { s = byName; viaName++; }
                    }
                    catch (Exception e) { Log($"shader {name} ({guid}): {(e.InnerException ?? e).GetType().Name} {(e.InnerException ?? e).Message}"); }
                    if (s != null) { ByGuid[guid ?? ""] = s; if (name != null && !ByName.ContainsKey(name)) ByName[name] = s; }
                    else { missing++; missingNames.Add(name); }
                    if (sw.ElapsedMilliseconds >= 4) { yield return null; sw.Restart(); }
                }
            }

            public void Release()
            {
                var dec = Clm.GetMethod("DecrementBundleRefCount", Any);
                foreach (var d in held) { try { dec?.Invoke(null, new[] { d }); } catch (Exception) { } }
                held.Clear(); ByGuid.Clear(); ByName.Clear();
            }
        }

        // ------------------------------------------------------------------ building the collection

        sealed class CarrierBuild
        {
            readonly Recording rec; readonly string path;
            readonly Dictionary<string, Shader> byGuid, byName;
            public string Summary = "not run";
            public CarrierBuild(Recording r, string p, Dictionary<string, Shader> g, Dictionary<string, Shader> n) { rec = r; path = p; byGuid = g; byName = n; }

            static string Tmp => Path.Combine(Application.temporaryCachePath, "shader_warmup_carrier.graphicsstate");

            List<GraphicsStateCollection.GraphicsState> Decode(Recording.V template, List<object> states, out string error)
            {
                error = null;
                var res = new List<GraphicsStateCollection.GraphicsState>();
                File.WriteAllText(Tmp, rec.Carrier(template, states));
                var c = new GraphicsStateCollection();
                if (!c.LoadFromFile(Tmp)) { error = "carrier LoadFromFile false"; return res; }
                var vs = new List<GraphicsStateCollection.ShaderVariant>();
                c.GetVariants(vs);
                var cv = vs.FirstOrDefault(v => v.shader != null);
                if (cv.shader == null) { error = "carrier variant unresolved"; return res; }
                c.GetGraphicsStatesForVariant(cv, res);
                return res;
            }

            static string Print(GraphicsStateCollection.GraphicsState s)
            {
                var sb = new StringBuilder();
                foreach (var a in s.vertexAttributes ?? new VertexAttributeDescriptor[0]) sb.Append($"{a.attribute}:{a.format}x{a.dimension}@{a.stream} ");
                foreach (var a in s.attachments ?? new AttachmentDescriptor[0]) sb.Append($"[{a.graphicsFormat} {a.loadAction}/{a.storeAction}] ");
                var rs = s.renderState;
                sb.Append($"sub {s.subPasses?.Length} idx {s.subPassIndex} depth {s.depthAttachmentIndex} samples {s.sampleCount} mv {s.multiviewCount} eye {s.hasEyeTexture} topo {s.topology} cull {s.forceCullMode} " +
                          $"mask {rs.mask} blend0 {rs.blendState.blendState0.writeMask}/{rs.blendState.blendState0.sourceColorBlendMode}/{rs.blendState.blendState0.destinationColorBlendMode} " +
                          $"raster {rs.rasterState.cullingMode}/{rs.rasterState.offsetUnits} depthState {rs.depthState.writeEnabled}/{rs.depthState.compareFunction} bias {s.depthBias}/{s.slopeDepthBias} inv {s.invertCulling}/{s.negativeScale}/{s.invertProjection}");
                return sb.ToString();
            }

            static LocalKeyword[] Keywords(Shader s, string names, out int invalid)
            {
                var list = new List<LocalKeyword>(); invalid = 0;
                foreach (var n in names.Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries))
                {
                    var k = new LocalKeyword(s, n);
                    if (k.isValid) list.Add(k); else invalid++;
                }
                return list.ToArray();
            }

            public IEnumerator Run(GraphicsStateCollection target, Action<float> progress)
            {
                // which recorded variants this player resolves by itself: the carrier template comes from those
                var whole = new GraphicsStateCollection();
                var resolved = new List<GraphicsStateCollection.ShaderVariant>();
                try { if (whole.LoadFromFile(path)) whole.GetVariants(resolved); } catch (Exception e) { Summary = "recorded file not loadable: " + e.Message; yield break; }
                resolved = resolved.Where(v => v.shader != null).ToList();
                var names = new HashSet<string>(resolved.Select(v => v.shader.name));
                var template = rec.Variants.Where(v => v.States.Count > 0 && names.Contains(v.Shader)).OrderBy(v => v.Shader == "UI/Default" ? 0 : 1).FirstOrDefault();
                if (template == null) { Summary = $"no carrier: none of the {resolved.Count} variants this player resolves has recorded states"; yield break; }
                try { target.graphicsDeviceType = SystemInfo.graphicsDeviceType; target.runtimePlatform = Application.platform; target.qualityLevelName = whole.qualityLevelName; } catch (Exception) { }

                // self-check (opt-in -porttest-pso-selfcheck): verify carrier decoding matches whole.GetGraphicsStatesForVariant
                string selfCheck = "skipped (pass -porttest-pso-selfcheck to run)";
                if (Has("-porttest-pso-selfcheck"))
                {
                    int checkedVariants = 0, engineStates = 0, reproduced = 0, carrierStates = 0; string firstDiff = null;
                    try
                    {
                        foreach (var rv in rec.Variants.Where(v => v.States.Count > 0 && names.Contains(v.Shader)))
                        {
                            var want = string.Join(" ", rv.Keywords.Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries).OrderBy(x => x, StringComparer.Ordinal));
                            var tv = resolved.FirstOrDefault(v => v.shader.name == rv.Shader && v.passId.SubshaderIndex == (uint)rv.Sub && v.passId.PassIndex == (uint)rv.Pass &&
                                string.Join(" ", (v.keywords ?? new LocalKeyword[0]).Select(k => k.name).OrderBy(x => x, StringComparer.Ordinal)) == want);
                            if (tv.shader == null) continue;
                            var engine = new List<GraphicsStateCollection.GraphicsState>(); whole.GetGraphicsStatesForVariant(tv, engine);
                            var mine = Decode(template, rv.States, out var err);
                            var a = engine.Select(Print).ToList(); var b = new HashSet<string>(mine.Select(Print));
                            checkedVariants++; engineStates += a.Count; carrierStates += mine.Count; reproduced += a.Count(b.Contains);
                            if (firstDiff == null && (err != null || a.Count != mine.Count || a.Any(x => !b.Contains(x))))
                                firstDiff = $"{rv.Shader} {rv.Sub}/{rv.Pass}: {err ?? ""} engine {a.Count} carrier {mine.Count}; engine-only {a.FirstOrDefault(x => !b.Contains(x))} | carrier-only {b.FirstOrDefault(x => !a.Contains(x))}";
                        }
                        selfCheck = $"{reproduced}/{engineStates} engine states reproduced through carriers over {checkedVariants} engine-resolved variants (carriers decoded {carrierStates})" +
                                    (firstDiff != null ? "; FIRST DIFF " + firstDiff : "; identical");
                        if (checkedVariants == 0) selfCheck = "NOT RUN: no engine-resolved recorded variant with states";
                    }
                    catch (Exception e) { selfCheck = "failed: " + e.GetType().Name + " " + e.Message; }
                }
                Log($"carrier template: {template.Shader} pass {template.Sub}/{template.Pass} '{template.Keywords}'; self-check {selfCheck}");

                int variants = 0, states = 0, noShader = 0, badKw = 0, decodeShort = 0, n = 0;
                var todo = rec.Variants.Where(v => v.States.Count > 0).ToList();
                foreach (var v in todo)
                {
                    if (++n % 4 == 0) { progress((float)n / todo.Count); yield return null; }
                    Shader s = null;
                    if (v.Guid != null) byGuid.TryGetValue(v.Guid, out s);
                    if (s == null && v.Shader != null) byName.TryGetValue(v.Shader, out s);
                    if (s == null) { noShader++; continue; }
                    try
                    {
                        var decoded = Decode(template, v.States, out var err);
                        if (err != null || decoded.Count < v.States.Count) decodeShort++;
                        var pass = new PassIdentifier((uint)v.Sub, (uint)v.Pass);
                        var kws = Keywords(s, v.Keywords, out int invalid);
                        if (invalid > 0) badKw++;
                        target.AddVariant(s, pass, kws);
                        variants++;
                        foreach (var st in decoded) if (target.AddGraphicsStateForVariant(s, pass, kws, st)) states++;
                    }
                    catch (Exception e) { Log($"variant {v.Shader} {v.Sub}/{v.Pass}: {e.GetType().Name} {e.Message}"); }
                }
                // variants recorded without a state (loaded / prepared but never drawn in the recording: 210 of 280 in
                // desktop.graphicsstate): added without states, so a variant warm-up can at least create their programs
                int stateless = 0;
                foreach (var v in rec.Variants.Where(v => v.States.Count == 0))
                {
                    Shader s = null;
                    if (v.Guid != null) byGuid.TryGetValue(v.Guid, out s);
                    if (s == null && v.Shader != null) byName.TryGetValue(v.Shader, out s);
                    if (s == null) continue;
                    try { if (target.AddVariant(s, new PassIdentifier((uint)v.Sub, (uint)v.Pass), Keywords(s, v.Keywords, out _))) stateless++; } catch (Exception) { }
                }
                try { File.Delete(Tmp); } catch (Exception) { }
                Summary = $"{variants} variants / {states} states added (+{stateless} recorded variants without states, added as variants only); {noShader} variants without a loaded shader, {badKw} with keywords the shader does not know, {decodeShort} decoded short; carrier self-check {selfCheck}";
            }
        }
    }
}
