using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using UnityEditor.Compilation;
using UnityEngine;

namespace Recomp.Editor
{
    // RETUBED: builds the public "empty" Windows player - the Unity runtime, the packages, URP (with the port's
    // render patch), the kit's own assemblies that do not need game code and the kit's Resources assets - and NO
    // game-derived assembly. The converter adds the game's DLLs and PortTest.Game.dll afterwards (recomp/player/assemble.py
    // patches ScriptingAssemblies.json and RuntimeInitializeOnLoads.json). Copy of the kit's PortTestSetup.Build:
    //   * the kit's Configure() runs unchanged: platform / Vulkan / Mono / defines, TMP essentials, GameSettingsImport,
    //     RenderParity (Quest URP values, GT tonemapping - needs the URP patch), RecompEffectsProfile.Ensure (spectator
    //     post-processing variants), FmodPluginsSetup, XRI starter assets, boot scene; then XrSetup (OpenXR loader,
    //     interaction profiles including the kit's PortTest.OpenXR ones);
    //   * preflight: refuses to build when any game assembly, Rewind stub, PortTest.Game / any C# under
    //     Assets/PortTest/Game, a loose Assets script (Assembly-CSharp) or - unless RECOMP_VENDOR=1 - a vendor plugin is in
    //     the build; when the URP render patch or the Entities InternalsVisibleTo is missing; when the settings mode and
    //     the project disagree;
    //   * release build, managed stripping Disabled (Mono), splash off, product / company RETUBED (RECOMP_PRODUCT /
    //     RECOMP_COMPANY): the exe, the _Data folder and the save folder (LocalLow/<company>/<product>) follow it;
    //   * RECOMP_GAME_SETTINGS=apk: settings path (b) - the project has Unity's default layers / physics / time
    //     (prepare_empty_project.py --settings apk) and bundleVersion RECOMP_VERSION_PLACEHOLDER (default 000000000);
    //     assemble.py writes the player's own values from the APK. Default "shipped": the kit's game_settings.json values;
    //   * RECOMP_TYPEMANAGER_REFLECTION=1 adds DISABLE_TYPEMANAGER_ILPP (Entities finds component / system types by
    //     reflection; for converter DLLs without the type registry). Default off;
    //   * after the build: <out>/recomp_empty_player.json (how it was built; assemble.py reads it) and, unless
    //     RECOMP_EXPORT_BUILDTOOLS=0, <out>_buildtools/: the IL post-processors and source generators of the embedded
    //     packages that recomp/convert.py needs (--ilpp-codegen / --ilpp-probe / --gen-entities), as built by this editor.
    // Batch mode (project made by recomp/player/unity_editor/prepare_empty_project.py):
    //   Unity.exe -batchmode -quit -nographics -projectPath <project> -executeMethod Recomp.Editor.RecompEmptyPlayer.Build -logFile <log>
    // Output: <project>/Builds/RETUBED/RETUBED.exe (RECOMP_PLAYER_OUT overrides the folder).
    public static class RecompEmptyPlayer
    {
        const string BootScene = "Assets/PortTest/PortTestBoot.unity";
        const string GameSettingsJson = "Assets/PortTest/Editor/game_settings.json";

        // names only (no game code): what must never be in the public player
        static readonly string[] GameAssemblies =
        {
            "Footlong", "FootlongAI", "Footlong.Ballistics", "Footlong.Content.Definitions", "Footlong.Content.System",
            "Footlong.Damage", "Footlong.Save", "Footlong.Platforms.Meta", "Assembly-CSharp",
            "DOTween", "DOTween.Modules", "Sirenix.OdinInspector.Attributes", "Sirenix.Serialization", "Sirenix.Serialization.Config",
            "Sirenix.Utilities", "I2.Runtime", "TechniePhysicsCreator", "LoopScrollRect.Runtime", "BrewedInk.MarkdownSupport",
            "BrewedInk.MarkdownSupport.Highlight", "BrewedInk.MarkdownSupport.Markdig", "Oculus.Haptics", "atmoky.truespatialfmod.runtime",
            "BrainCloud", "BrainCloudPlugin", "Oculus.Platform", "Oculus.VR",
            "PortTest.Game",   // ours, but compiled against the game: the converter builds it
        };
        static readonly string[] VendorAssemblies = { "FMODUnity", "FMODUnityResonance", "FMODUnityHaptics" };
        static readonly string[] VendorNative = { "fmodstudio.dll", "fmod.dll", "resonanceaudio.dll", "atmokytruespatial.dll", "haptics_sdk.dll", "fmod_haptics.dll" };

        static string Env(string name, string fallback)
        {
            var v = Environment.GetEnvironmentVariable(name);
            return string.IsNullOrEmpty(v) ? fallback : v;
        }

        // RECOMP_VENDOR: 0 = no vendor files in the project (FMOD settings asset missing: needs kit_changes/FmodPluginsRuntime.cs);
        // 1 = vendor files built in and shipped (private use); strip = built with the vendor files (so the FMOD settings asset,
        // our configuration, is serialized against FMODUnity.Settings) and every vendor binary deleted from the output -
        // assemble.py --vendor puts the player's own copies back (recomp/player/build_vendor.py). strip is the public variant.
        static string VendorMode => Env("RECOMP_VENDOR", "0");
        static bool Vendor => VendorMode == "1" || VendorMode == "strip";
        static bool SettingsFromApk => Env("RECOMP_GAME_SETTINGS", "shipped") == "apk";
        static string VersionPlaceholder => Env("RECOMP_VERSION_PLACEHOLDER", "000000000");

        public static List<string> Preflight()
        {
            var problems = new List<string>();
            var player = CompilationPipeline.GetAssemblies(AssembliesType.PlayerWithoutTestAssemblies).Select(a => a.name).ToList();
            foreach (var n in player.Where(n => GameAssemblies.Contains(n)))
                problems.Add($"assembly {n} would be built into the player (game-derived)");
            if (!Vendor)
                foreach (var n in player.Where(n => VendorAssemblies.Contains(n)))
                    problems.Add($"assembly {n} (vendor) would be built into the player; set RECOMP_VENDOR=1 for the vendor variant");
            foreach (var imp in PluginImporter.GetAllImporters())
            {
                if (!imp.GetCompatibleWithPlatform(BuildTarget.StandaloneWindows64) && !imp.GetCompatibleWithAnyPlatform()) continue;
                var file = Path.GetFileName(imp.assetPath);
                var stem = Path.GetFileNameWithoutExtension(imp.assetPath);
                if (imp.isNativePlugin)
                {
                    if (!Vendor && VendorNative.Contains(file.ToLowerInvariant()))
                        problems.Add($"native plugin {imp.assetPath} (vendor) would be in the player");
                }
                else if (GameAssemblies.Contains(stem))
                    problems.Add($"precompiled assembly {imp.assetPath} would be in the player (game-derived)");
                else if (!Vendor && VendorAssemblies.Contains(stem))
                    problems.Add($"precompiled assembly {imp.assetPath} (vendor) would be in the player");
            }
            foreach (var dir in new[] { "Assets/Recovered", "Assets/Plugins/RewindStubs" })
                if (Directory.Exists(dir)) problems.Add($"{dir} exists (game code)");
            if (Directory.Exists("Assets/PortTest/Game"))
                foreach (var cs in Directory.GetFiles("Assets/PortTest/Game", "*.cs", SearchOption.AllDirectories))
                    problems.Add($"{cs}: kit code compiled against the game (only Game/Resources belongs in the empty project)");
            if (!File.Exists(BootScene)) problems.Add($"{BootScene} missing");
            // the port's package changes the game DLLs rely on
            var tonemapping = Type.GetType("UnityEngine.Rendering.Universal.Tonemapping, Unity.RenderPipelines.Universal.Runtime");
            if (tonemapping?.GetField("gtContrast") == null)
                problems.Add("URP is not patched (Tonemapping.gtContrast missing): run port/unity_test_kit/tools/urp_port_patch.py");
            var entities = AppDomain.CurrentDomain.GetAssemblies().FirstOrDefault(a => a.GetName().Name == "Unity.Entities");
            if (entities == null || !entities.GetCustomAttributes<System.Runtime.CompilerServices.InternalsVisibleToAttribute>().Any(x => x.AssemblyName == "Footlong"))
                problems.Add("Unity.Entities has no InternalsVisibleTo(\"Footlong\"): run port/unity_test_kit/tools/embed_packages_ivt.py");
            // settings mode against the project
            bool hasJson = File.Exists(GameSettingsJson);
            bool gameLayers = LayerMask.LayerToName(6) == "CharacterController";
            if (SettingsFromApk && (hasJson || gameLayers))
                problems.Add("RECOMP_GAME_SETTINGS=apk but the project still has the game's settings (prepare_empty_project.py --settings apk)");
            if (!SettingsFromApk && !hasJson)
                problems.Add($"{GameSettingsJson} missing: settings path (a) needs it (or set RECOMP_GAME_SETTINGS=apk)");
            return problems;
        }

        static void SetDefine(NamedBuildTarget t, string define, bool on)
        {
            var defs = PlayerSettings.GetScriptingDefineSymbols(t).Split(';').Where(d => d.Length > 0).ToList();
            if (on && !defs.Contains(define)) defs.Add(define);
            if (!on) defs.RemoveAll(d => d == define);
            PlayerSettings.SetScriptingDefineSymbols(t, string.Join(";", defs));
        }

        static void ApplyRecompSettings()
        {
            var t = NamedBuildTarget.Standalone;
            PlayerSettings.productName = Env("RECOMP_PRODUCT", "RETUBED");
            PlayerSettings.companyName = Env("RECOMP_COMPANY", "RETUBED");
            PlayerSettings.SplashScreen.show = false;            // Unity 6: allowed on Unity Personal
            PlayerSettings.SplashScreen.showUnityLogo = false;
            PlayerSettings.SetScriptingBackend(t, ScriptingImplementation.Mono2x);
            // no managed code stripping: the game DLLs added later call engine / package APIs nothing in this build uses
            PlayerSettings.SetManagedStrippingLevel(t, ManagedStrippingLevel.Disabled);
            PlayerSettings.gcIncremental = true;
            PlayerSettings.graphicsJobs = Env("RECOMP_GRAPHICS_JOBS", "1") != "0";
            SetDefine(t, "UNITY_DOTS_DEBUG", Env("RECOMP_DOTS_DEBUG", "0") == "1");
            SetDefine(t, "DISABLE_TYPEMANAGER_ILPP", Env("RECOMP_TYPEMANAGER_REFLECTION", "0") == "1");
            SetDefine(t, "PORTTEST_FMOD", false);   // the FMOD bank smoke test is a developer tool
            if (SettingsFromApk) PlayerSettings.bundleVersion = VersionPlaceholder;
            AssetDatabase.SaveAssets();
        }

        // as PortTestSetup.PrepareXrSettings (private there): register the OpenXR settings, then the kit's XrSetup
        // (OpenXR loader for Standalone, interaction profiles incl. PortTest.OpenXR's)
        static void PrepareXrSettings()
        {
            var ty = AppDomain.CurrentDomain.GetAssemblies()
                .Select(a => a.GetType("UnityEditor.XR.OpenXR.OpenXRPackageSettings", false)).FirstOrDefault(x => x != null);
            ty?.GetMethod("GetOrCreateInstance", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static)?.Invoke(null, null);
            AssetDatabase.SaveAssets();
            var xr = AppDomain.CurrentDomain.GetAssemblies()
                .Select(a => a.GetType("PortTest.Editor.XrSetup", false)).FirstOrDefault(x => x != null);
            if (xr == null) Debug.LogWarning("[Recomp] PortTest.Editor.XrSetup not found - OpenXR profiles not configured");
            xr?.GetMethod("Configure")?.Invoke(null, null);
        }

        // the converter's build-time inputs that come from Unity packages (as this editor compiled / unpacked them)
        static List<string> ExportBuildTools(string dest)
        {
            var copied = new List<string>();
            void Copy(string src, string sub)
            {
                if (!File.Exists(src)) { Debug.LogWarning("[Recomp] build tools: not found " + src); return; }
                var d = Path.Combine(dest, sub); Directory.CreateDirectory(d);
                File.Copy(src, Path.Combine(d, Path.GetFileName(src)), true);
                copied.Add(sub + "/" + Path.GetFileName(src));
            }
            foreach (var n in new[] { "Unity.Burst.CodeGen", "Unity.Collections.CodeGen", "Unity.Entities.CodeGen" })
                Copy(Path.Combine("Library/ScriptAssemblies", n + ".dll"), "ilpp-codegen");
            Copy("Packages/com.unity.entities/Unity.Entities.CodeGen/Unity.Cecil.Awesome.dll", "ilpp-probe");
            if (Directory.Exists("Library/PackageCache"))
            {
                foreach (var dir in Directory.GetDirectories("Library/PackageCache", "com.unity.nuget.mono-cecil@*"))
                    foreach (var f in Directory.GetFiles(dir, "Mono.Cecil*.dll", SearchOption.AllDirectories)) Copy(f, "ilpp-probe");
                foreach (var dir in Directory.GetDirectories("Library/PackageCache", "com.unity.burst@*"))
                {
                    if (Directory.Exists(Path.Combine(dir, "Unity.Burst.CodeGen")))
                        foreach (var f in Directory.GetFiles(Path.Combine(dir, "Unity.Burst.CodeGen"), "Unity.Burst.Cecil*.dll")) Copy(f, "ilpp-probe");
                    var runtimeDir = Path.Combine(dir, ".Runtime");
                    if (Directory.Exists(runtimeDir))
                    {
                        foreach (var f in Directory.GetFiles(runtimeDir))
                        {
                            string fn = Path.GetFileName(f).ToLowerInvariant();
                            if (fn.EndsWith(".so") || fn.EndsWith(".dylib") || fn.Contains("-hostosx") || fn.Contains("-hostlinux"))
                                continue;
                            if (fn.StartsWith("bcl.") || fn.StartsWith("burst-llvm") || fn.StartsWith("burst-lld") || fn.EndsWith(".dll") || fn.EndsWith(".json"))
                                Copy(f, "burst");
                        }
                    }
                }
            }
            foreach (var f in Directory.GetFiles("Packages/com.unity.entities/Unity.Entities/SourceGenerators", "*.dll"))
                Copy(f, "gen-entities");
            File.WriteAllText(Path.Combine(dest, "README.txt"),
                "Unity package binaries for recomp/convert.py (Unity Companion License; Mono.Cecil: MIT), copied by\n" +
                "Recomp.Editor.RecompEmptyPlayer from the empty-player project:\n" +
                "  --ilpp-codegen ilpp-codegen  --ilpp-probe ilpp-probe  --gen-entities gen-entities\n" +
                string.Join("\n", copied) + "\n");
            return copied;
        }

        // strip mode: delete the vendor binaries from the built player (their names stay in ScriptingAssemblies.json:
        // assemble.py refuses to assemble without the player's own copies)
        static List<string> StripVendor(string dir)
        {
            var removed = new List<string>();
            var data = Path.Combine(dir, PlayerSettings.productName + "_Data");
            foreach (var f in Directory.GetFiles(Path.Combine(data, "Managed"), "*.dll"))
                if (VendorAssemblies.Contains(Path.GetFileNameWithoutExtension(f))) { File.Delete(f); removed.Add("Managed/" + Path.GetFileName(f)); }
            var plugins = Path.Combine(data, "Plugins");
            if (Directory.Exists(plugins))
                foreach (var f in Directory.GetFiles(plugins, "*.dll", SearchOption.AllDirectories))
                    if (VendorNative.Contains(Path.GetFileName(f).ToLowerInvariant()))
                    {
                        File.Delete(f);
                        removed.Add(f.Substring(data.Length + 1).Replace('\\', '/'));
                    }
            Debug.Log("[Recomp] vendor binaries removed from the build: " + string.Join(", ", removed));
            return removed;
        }

        [MenuItem("RETUBED/Build empty player")]
        public static void Build()
        {
            int code = 1;
            try
            {
                PortTest.Editor.PortTestSetup.Configure();   // the kit's project set-up (see the header)
                ApplyRecompSettings();
                PrepareXrSettings();
                var problems = Preflight();
                if (problems.Count > 0)
                {
                    foreach (var p in problems) Debug.LogError("[Recomp] preflight: " + p);
                    Debug.LogError($"[Recomp] empty player NOT built: {problems.Count} problem(s)");
                    code = 2;
                    return;
                }
                var dir = Env("RECOMP_PLAYER_OUT", "Builds/RETUBED");
                var exe = Path.Combine(dir, PlayerSettings.productName + ".exe");
                Directory.CreateDirectory(dir);
                var report = BuildPipeline.BuildPlayer(new BuildPlayerOptions
                {
                    scenes = new[] { BootScene },
                    locationPathName = exe,
                    target = BuildTarget.StandaloneWindows64,
                    options = BuildOptions.None,
                });
                var defines = PlayerSettings.GetScriptingDefineSymbols(NamedBuildTarget.Standalone);
                Debug.Log($"[Recomp] empty player build {report.summary.result}: {report.summary.totalErrors} errors, {exe}; " +
                          $"vendor {VendorMode}, settings {(SettingsFromApk ? "apk" : "shipped")}, defines {defines}");
                code = report.summary.result == BuildResult.Succeeded ? 0 : 1;
                if (code == 0)
                {
                    var bootCfg = Path.Combine(dir, PlayerSettings.productName + "_Data", "boot.config");
                    EnsureBootConfigSlice(bootCfg, Env("RECOMP_GC_MAX_TIME_SLICE", "3"));
                    File.WriteAllText(Path.Combine(dir, "recomp_empty_player.json"), JsonUtility.ToJson(new Info
                    {
                        unity = Application.unityVersion, product = PlayerSettings.productName, company = PlayerSettings.companyName,
                        vendor = VendorMode, vendorRemoved = VendorMode == "strip" ? StripVendor(dir).ToArray() : new string[0], settings = SettingsFromApk ? "apk" : "shipped",
                        versionPlaceholder = SettingsFromApk ? VersionPlaceholder : "", defines = defines,
                        xrRenderMode = Env("RECOMP_XR_RENDER_MODE", "MultiPass"),
                    }, true));
                    if (Env("RECOMP_EXPORT_BUILDTOOLS", "1") == "1")
                        Debug.Log("[Recomp] build tools: " + ExportBuildTools(dir.TrimEnd('/', '\\') + "_buildtools").Count + " files");
                }
            }
            finally
            {
                if (Application.isBatchMode) EditorApplication.Exit(code);
            }
        }

        static void EnsureBootConfigSlice(string bootPath, string sliceMs)
        {
            if (string.IsNullOrEmpty(sliceMs) || !int.TryParse(sliceMs, out int ms) || ms <= 0 || !File.Exists(bootPath)) return;
            var lines = File.ReadAllLines(bootPath).ToList();
            string target = "gc-max-time-slice=" + ms;
            int idx = lines.FindIndex(l => l.StartsWith("gc-max-time-slice=", StringComparison.Ordinal));
            if (idx >= 0) lines[idx] = target;
            else lines.Add(target);
            File.WriteAllLines(bootPath, lines);
        }

        [Serializable]
        class Info { public string unity, product, company, vendor, settings, versionPlaceholder, defines, xrRenderMode; public string[] vendorRemoved; }
    }
}
