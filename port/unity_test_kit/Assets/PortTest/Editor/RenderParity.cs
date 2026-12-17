using System;
using System.IO;
using System.Linq;
using System.Reflection;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace PortTest.Editor
{
    // The Quest player's render settings on the PC project (render package, REPAIRS #330-#349 era).
    // Values: Assets/PortTest/Editor/render_settings.json, decoded from the APK by _analysis/work/render/dump_quest_urp.py
    // (globalgamemanagers.assets: Mobile_RPAsset 4697, Mobile_Renderer 4698, URP global settings 4700, DefaultVolumeProfile
    // 4696; QualitySettings level "Mobile").
    //
    // Why: the PC project still had the URP template's PC_RPAsset, whose own volume profile (template SampleSceneProfile)
    // adds Neutral tonemapping, Bloom 0.25 and Vignette 0.2 to every camera, and whose default volume profile has no
    // tonemapping. The game's default profile applies its GT tonemapper (needs the URP patch, kit/urp_port_patch.py) and its
    // asset profile is empty. Neutral lifts the darks and flattens the highlights; GT crushes the darks and keeps the
    // mid-tones: the "brighter corners" and the flat hands / guns. The asset and renderer also differed in keyword-relevant
    // settings (reflection-probe atlas, light layers, cookies, main/additional light shadows, MSAA, SSAO renderer feature,
    // bicubic lightmap sampling, reflection-probe rotation): every shipped Footlong Standard forward variant has
    // LIGHTMAP_BICUBIC_SAMPLING and REFLECTION_PROBE_ROTATION and none has _REFLECTION_PROBE_ATLAS, so with the template
    // settings no exact variant exists and Unity picks the nearest one.
    //
    // Run from PortTestSetup.Configure() after the URP patch (Tonemapping.mode GT = 3 and the gt* parameters must exist).
    public static class RenderParity
    {
        [Serializable] class Entry { public string name, type; public int i; public float f; public bool b; public float[] v; }
        [Serializable] class Tm { public string name, type; public bool overrideState; public int i; public float f; }
        [Serializable]
        class Settings
        {
            public string build;
            public Entry[] asset, renderer, quality;
            public bool assetVolumeProfileEmpty, reflectionProbeRotation, bicubicLightmapSampling;
            public string[] rendererFeatures;
            public Tm[] tonemapping;
        }

        const string JsonPath = "Assets/PortTest/Editor/render_settings.json";

        public static void Apply()
        {
            if (!File.Exists(JsonPath)) { Debug.LogWarning("[PortTest] no " + JsonPath + " - render settings not applied"); return; }
            var s = JsonUtility.FromJson<Settings>(File.ReadAllText(JsonPath));
            var problems = 0;

            // every URP asset the Standalone build can use (default + quality levels): normally PC_RPAsset only
            var assets = new[] { GraphicsSettings.defaultRenderPipeline }
                .Concat(Enumerable.Range(0, QualitySettings.count).Select(QualitySettings.GetRenderPipelineAssetAt))
                .OfType<UniversalRenderPipelineAsset>().Distinct().ToArray();
            foreach (var asset in assets)
            {
                var so = new SerializedObject(asset);
                foreach (var e in s.asset) problems += Set(so, e, asset.name);
                // the Quest's asset volume profile is empty (SampleSceneProfile 4699 has no components): none here
                if (s.assetVolumeProfileEmpty) so.FindProperty("m_VolumeProfile").objectReferenceValue = null;
                so.ApplyModifiedPropertiesWithoutUndo();
                EditorUtility.SetDirty(asset);

                foreach (var rd in asset.rendererDataList.ToArray().OfType<UniversalRendererData>())
                {
                    var rso = new SerializedObject(rd);
                    foreach (var e in s.renderer) problems += Set(rso, e, rd.name);
                    rso.ApplyModifiedPropertiesWithoutUndo();
                    // the Quest renderer has one feature, OnTilePostProcessFeature (its post-processing; the PC keeps URP's
                    // standard post path, same grading after the URP patch). Anything else (the template's SSAO) is off:
                    // the shipped lit shaders have no _SCREEN_SPACE_OCCLUSION keyword at all.
                    foreach (var f in rd.rendererFeatures.Where(f => f != null && !s.rendererFeatures.Contains(f.GetType().Name)))
                    {
                        f.SetActive(false);
                        EditorUtility.SetDirty(f);
                        Debug.Log($"[PortTest] render parity: renderer feature {f.name} ({f.GetType().Name}) disabled (not on Quest)");
                    }
                    EditorUtility.SetDirty(rd);
                }
            }

            // URP global settings
            var rot = GraphicsSettings.GetRenderPipelineSettings<URPReflectionProbeSettings>();
            if (rot != null)
            {
                var setter = typeof(URPReflectionProbeSettings).GetProperty("UseReflectionProbeRotation")?.GetSetMethod(true);
                if (setter != null) setter.Invoke(rot, new object[] { s.reflectionProbeRotation });
                else { Debug.LogError("[PortTest] render parity: URPReflectionProbeSettings.UseReflectionProbeRotation has no setter"); problems++; }
            }
            var lm = GraphicsSettings.GetRenderPipelineSettings<LightmapSamplingSettings>();
            if (lm != null) lm.useBicubicLightmapSampling = s.bicubicLightmapSampling;

            // the default volume profile: the game's GT tonemapping (every other component stays at the URP defaults,
            // as the game's: compare_default_profile.py)
            var dv = GraphicsSettings.GetRenderPipelineSettings<URPDefaultVolumeProfileSettings>();
            var profile = dv?.volumeProfile;
            if (profile == null) { Debug.LogError("[PortTest] render parity: no default volume profile"); problems++; }
            else
            {
                if (!profile.TryGet<Tonemapping>(out var tm)) tm = profile.Add<Tonemapping>(false);
                var tso = new SerializedObject(tm);
                foreach (var t in s.tonemapping)
                {
                    var ovr = tso.FindProperty(t.name + ".m_OverrideState");
                    var val = tso.FindProperty(t.name + ".m_Value");
                    if (ovr == null || val == null)
                    {
                        Debug.LogError($"[PortTest] render parity: Tonemapping.{t.name} not found - is URP patched (kit/urp_port_patch.py)?");
                        problems++; continue;
                    }
                    ovr.boolValue = t.overrideState;
                    if (val.propertyType == SerializedPropertyType.Float) val.floatValue = t.f;
                    else if (val.propertyType == SerializedPropertyType.Boolean) val.boolValue = t.i != 0;
                    else val.intValue = t.i;   // int and enum (raw value)
                }
                tso.ApplyModifiedPropertiesWithoutUndo();
                EditorUtility.SetDirty(tm);
                EditorUtility.SetDirty(profile);
            }

            // the texture mipmap limit group Texture Quality moves (PortTest.RecompGraphics.GroupName). Its offset stays 0
            // in every level, so the build's picture is unchanged; only world textures the content build tags (recomp/player/
            // mipgroups.py) are in it. A player's QualitySettings can only get groups here: CreateGroup is editor-only.
            const string textureGroup = "RecompWorld";
            if (!TextureMipmapLimitGroups.HasGroup(textureGroup))
            {
                TextureMipmapLimitGroups.CreateGroup(textureGroup);
                Debug.Log($"[PortTest] render parity: texture mipmap limit group {textureGroup} created");
            }
            if (!TextureMipmapLimitGroups.HasGroup(textureGroup)) { Debug.LogError($"[PortTest] render parity: group {textureGroup} could not be created"); problems++; }

            // quality: the Quest's single level "Mobile" into every level the Standalone build can pick,
            // then widen the async texture/mesh upload ring buffer for PC PC/Vulkan asset sizes.
            bool keepQuestUpload = Environment.GetEnvironmentVariable("RECOMP_QUEST_UPLOAD_BUFFER") == "1";
            int uploadMb = int.TryParse(Environment.GetEnvironmentVariable("RECOMP_ASYNC_UPLOAD_MB"), out int umb) && umb > 0 ? umb : 64;
            int uploadMs = int.TryParse(Environment.GetEnvironmentVariable("RECOMP_ASYNC_UPLOAD_MS"), out int ums) && ums > 0 ? ums : 4;
            var qs = new SerializedObject(AssetDatabase.LoadAllAssetsAtPath("ProjectSettings/QualitySettings.asset")[0]);
            var levels = qs.FindProperty("m_QualitySettings");
            for (int li = 0; li < levels.arraySize; li++)
            {
                var level = levels.GetArrayElementAtIndex(li);
                var excluded = level.FindPropertyRelative("excludedTargetPlatforms");
                bool standalone = true;
                for (int k = 0; excluded != null && k < excluded.arraySize; k++)
                    if (excluded.GetArrayElementAtIndex(k).stringValue == "Standalone") standalone = false;
                if (!standalone) continue;
                foreach (var e in s.quality)
                {
                    var p = level.FindPropertyRelative(e.name);
                    if (p == null) { Debug.LogWarning($"[PortTest] render parity: quality field {e.name} not found"); continue; }
                    Assign(p, e);
                }
                if (!keepQuestUpload)
                {
                    var pBuf = level.FindPropertyRelative("asyncUploadBufferSize");
                    if (pBuf != null) pBuf.intValue = uploadMb;
                    var pSlice = level.FindPropertyRelative("asyncUploadTimeSlice");
                    if (pSlice != null) pSlice.intValue = uploadMs;
                    var pPersist = level.FindPropertyRelative("asyncUploadPersistentBuffer");
                    if (pPersist != null) pPersist.boolValue = true;
                }
            }
            qs.ApplyModifiedPropertiesWithoutUndo();

            // diagnostic build: a missing shader variant renders pink and logs its keywords instead of using the nearest one
            PlayerSettings.strictShaderVariantMatching = Environment.GetEnvironmentVariable("PORTTEST_STRICT_VARIANTS") == "1";

            AssetDatabase.SaveAssets();
            Debug.Log($"[PortTest] render parity ({s.build}) applied to {string.Join(", ", assets.Select(a => a.name))}: " +
                      $"{s.asset.Length} asset fields, {s.renderer.Length} renderer fields, GT tonemapping in the default profile, " +
                      $"reflection-probe rotation {s.reflectionProbeRotation}, bicubic lightmaps {s.bicubicLightmapSampling}, " +
                      $"strict variants {PlayerSettings.strictShaderVariantMatching}; {problems} problem(s)");
        }

        static int Set(SerializedObject so, Entry e, string owner)
        {
            var p = so.FindProperty(e.name);
            if (p == null) { Debug.LogWarning($"[PortTest] render parity: {owner}.{e.name} not found"); return 1; }
            return Assign(p, e) ? 0 : 1;
        }

        static bool Assign(SerializedProperty p, Entry e)
        {
            switch (p.propertyType)
            {
                case SerializedPropertyType.Boolean: p.boolValue = e.type == "bool" ? e.b : e.i != 0; return true;
                case SerializedPropertyType.Integer:
                case SerializedPropertyType.LayerMask:
                case SerializedPropertyType.Enum: p.intValue = e.type == "bool" ? (e.b ? 1 : 0) : e.i; return true;   // raw value
                case SerializedPropertyType.Float: p.floatValue = e.type == "float" ? e.f : e.i; return true;
                case SerializedPropertyType.Vector2: p.vector2Value = new Vector2(e.v[0], e.v[1]); return true;
                case SerializedPropertyType.Vector3: p.vector3Value = new Vector3(e.v[0], e.v[1], e.v[2]); return true;
                default:
                    Debug.LogWarning($"[PortTest] render parity: {p.propertyPath} has type {p.propertyType}, not set");
                    return false;
            }
        }
    }
}
