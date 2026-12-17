using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;

namespace PortTest.Editor
{
    // "Port Test" menu. Written against the Unity 6 editor API but NOT compiled offline (no UnityEditor.dll on the
    // analysis machine) - if something here does not compile, fix it in place; the runtime scripts do compile.
    public static class PortTestSetup
    {
        const string BootScene = "Assets/PortTest/PortTestBoot.unity";
        const string BuildPath = "Builds/PortTest/PortTest.exe";

        [MenuItem("Port Test/1. Configure project (Windows x64, Vulkan first, linear, Mono)")]
        public static void Configure()
        {
            EditorUserBuildSettings.SwitchActiveBuildTarget(BuildTargetGroup.Standalone, BuildTarget.StandaloneWindows64);
            PlayerSettings.SetUseDefaultGraphicsAPIs(BuildTarget.StandaloneWindows64, false);
            // Vulkan first = the shipped shader programs can be used; D3D11 kept so the same build can run the
            // comparison with -force-d3d11 (expect custom shaders to fail there).
            PlayerSettings.SetGraphicsAPIs(BuildTarget.StandaloneWindows64, new[] { GraphicsDeviceType.Vulkan, GraphicsDeviceType.Direct3D11 });
            PlayerSettings.colorSpace = ColorSpace.Linear;
            PlayerSettings.SetScriptingBackend(NamedBuildTarget.Standalone, ScriptingImplementation.Mono2x);
            PlayerSettings.fullScreenMode = FullScreenMode.Windowed;
            PlayerSettings.defaultScreenWidth = 1920; PlayerSettings.defaultScreenHeight = 1080;
            PlayerSettings.runInBackground = true;
            PlayerSettings.allowUnsafeCode = true;   // recovered Assembly-CSharp (T3) has no asmdef of its own
            SetInputHandlingBoth();
            // UNITY_DOTS_DEBUG: Entities' debug checks without the collections safety system. Off in release builds
            // by default for performance; set RECOMP_DOTS_DEBUG=1 when diagnosing missing-component/ECS issues.
            bool dotsDebug = System.Environment.GetEnvironmentVariable("RECOMP_DOTS_DEBUG") == "1";
            var t0 = NamedBuildTarget.Standalone;
            var defs0 = PlayerSettings.GetScriptingDefineSymbols(t0).Split(';').Where(d => d.Length > 0).ToList();
            if (dotsDebug && !defs0.Contains("UNITY_DOTS_DEBUG")) defs0.Add("UNITY_DOTS_DEBUG");
            if (!dotsDebug) defs0.RemoveAll(d => d == "UNITY_DOTS_DEBUG");
            PlayerSettings.SetScriptingDefineSymbols(t0, string.Join(";", defs0));
            PlayerSettings.gcIncremental = true;
            PlayerSettings.graphicsJobs = System.Environment.GetEnvironmentVariable("RECOMP_GRAPHICS_JOBS") != "0";
            ImportTmpEssentials();
            GameSettingsImport.Apply();   // the game's layers / physics / timestep (Editor/game_settings.json)
            RenderParity.Apply();         // the Quest player's URP asset / renderer / global / quality settings, GT tonemapping (render package)
            RecompEffectsProfile.Ensure();   // keeps the spectator effects' post-processing variants in the build (URP strips unused ones)
            FmodPluginsSetup.Apply();     // atmoky TrueSpatial + Resonance Audio: the banks' DSP plugins
            XriStarterAssetsImport.Apply(); // XRI Starter Assets components the content uses (XRPokeFollowAffordance)
            CreateBootScene();
            Debug.Log("[PortTest] configured. If the input-handling setting changed, Unity asks to restart - accept.");
        }

        static void SetInputHandlingBoth()
        {
            // 0 = Input Manager (old), 1 = Input System (new), 2 = Both. FlyCamera uses the old Input class.
            var ps = AssetDatabase.LoadAllAssetsAtPath("ProjectSettings/ProjectSettings.asset").FirstOrDefault();
            if (ps == null) return;
            var so = new SerializedObject(ps);
            var p = so.FindProperty("activeInputHandler");
            if (p != null && p.intValue != 2) { p.intValue = 2; so.ApplyModifiedProperties(); }
        }

        static void ImportTmpEssentials()
        {
            // TextMeshPro needs Resources/TMP Settings at run time (scene UI throws NullReferenceException without it).
            if (File.Exists("Assets/TextMesh Pro/Resources/TMP Settings.asset")) return;
            // Packages/ is virtual: the files live in Library/PackageCache/<name>@<hash>
            var ugui = UnityEditor.PackageManager.PackageInfo.FindForPackageName("com.unity.ugui");
            var pkg = ugui == null ? "(com.unity.ugui not installed)" : Path.Combine(ugui.resolvedPath, "Package Resources", "TMP Essential Resources.unitypackage");
            if (File.Exists(pkg)) { AssetDatabase.ImportPackage(pkg, false); AssetDatabase.Refresh(); }
            else Debug.LogWarning("[PortTest] TMP Essential Resources package not found: " + pkg);
        }

        static void CreateBootScene()
        {
            if (!File.Exists(BootScene))
            {
                if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
                var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
                new GameObject("PortTest").AddComponent<ContentSmokeTest>();
                EditorSceneManager.SaveScene(scene, BootScene);
            }
            EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene(BootScene, true) };
        }

        // The OpenXR package (needed by the recovered code, T3) refuses to build when its settings asset exists but is
        // not registered yet ("OpenXR Settings found in project but not yet loaded. Please build again.") - in batch
        // mode that repeats every run. Reading OpenXRPackageSettings.Instance outside the build registers it.
        // Reflection, so this kit still compiles in projects without OpenXR (T1/T2).
        static void PrepareXrSettings()
        {
            var t = System.AppDomain.CurrentDomain.GetAssemblies()
                .Select(a => a.GetType("UnityEditor.XR.OpenXR.OpenXRPackageSettings", false)).FirstOrDefault(x => x != null);
            if (t == null) return;
            var m = t.GetMethod("GetOrCreateInstance", System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static);
            m?.Invoke(null, null);
            AssetDatabase.SaveAssets();
            Debug.Log("[PortTest] OpenXR settings registered");
        }

        [MenuItem("Port Test/2. Build Windows player")]
        public static void Build()
        {
            Configure();
            PrepareXrSettings();
            // PC VR: OpenXR loader + controller profiles for Standalone (PortTest.XrEditor, only with OpenXR installed)
            var xr = System.AppDomain.CurrentDomain.GetAssemblies()
                .Select(a => a.GetType("PortTest.Editor.XrSetup", false)).FirstOrDefault(x => x != null);
            xr?.GetMethod("Configure")?.Invoke(null, null);
            Directory.CreateDirectory(Path.GetDirectoryName(BuildPath));
            // wp-perf: PORTTEST_FRAME_TIMING=1 turns Player Settings > Frame Timing Stats on for this build only (the
            // project setting is put back afterwards): FrameTimingManager's CPU render-thread / GPU / present-wait times
            // for play.py --perf (a release player has them only with this setting). Unset: the build is unchanged.
            bool frameTiming = System.Environment.GetEnvironmentVariable("PORTTEST_FRAME_TIMING") == "1";
            bool frameTimingBefore = PlayerSettings.enableFrameTimingStats;
            if (frameTiming) PlayerSettings.enableFrameTimingStats = true;
            var report = BuildPipeline.BuildPlayer(new BuildPlayerOptions
            {
                scenes = new[] { BootScene },
                locationPathName = BuildPath,
                target = BuildTarget.StandaloneWindows64,
                // PORTTEST_RELEASE=1: a release player. The recovered code comes from an IL2CPP RELEASE build, whose
                // struct layouts have no collections-safety fields (EntityManager.m_Safety, NativeArray m_Safety /
                // m_MinIndex / m_MaxIndex ...); it copies such structs field by field in that layout, which leaves a
                // development player's safety state half-initialized (native crash in LocalToWorldSystem, T3 run 3).
                options = System.Environment.GetEnvironmentVariable("PORTTEST_RELEASE") == "1" ? BuildOptions.None : BuildOptions.Development
            });
            if (frameTiming) PlayerSettings.enableFrameTimingStats = frameTimingBefore;
            Debug.Log($"[PortTest] build {report.summary.result}: {report.summary.totalErrors} errors, {BuildPath}" + (frameTiming ? " (Frame Timing Stats on for this build)" : ""));
        }

        [MenuItem("Port Test/Enable FMOD bank test (needs FMOD for Unity 2.03)")]
        public static void EnableFmod()
        {
            var t = NamedBuildTarget.Standalone;
            var defs = PlayerSettings.GetScriptingDefineSymbols(t);
            if (!defs.Split(';').Contains("PORTTEST_FMOD"))
                PlayerSettings.SetScriptingDefineSymbols(t, string.IsNullOrEmpty(defs) ? "PORTTEST_FMOD" : defs + ";PORTTEST_FMOD");
        }
    }
}
