"""Embed URP 17.3.0 in a Unity project and apply the game's own URP modifications (H3VR2 v200584).

    python urp_port_patch.py <unity project dir> [--check]

The game ships a modified com.unity.render-pipelines.universal 17.3.0 (Rewind's rebuilt Unity.RenderPipelines.Universal
.Runtime vs the stock package, ApiDiff: _analysis/work/render/out/apidiff_urp.txt). What it changes, with the evidence:

  * TonemappingMode.GT (= 3) and five parameters right after `mode` (Tonemapping .ctor 0x96D7E2C: defaults and ranges
    gtContrast 1 [0.2, 2], gtLinearStart 0.22 [0.01, 0.99], gtLinearLength 0.4 [0.01, 0.9], gtBlackTightness 1.33
    [1, 3], gtBlackLevel 0 [0, 1]); ShaderKeywordStrings.TonemapGT "_TONEMAP_GT".
    The game's DEFAULT VOLUME PROFILE (URP global settings, globalgamemanagers.assets 4696) sets mode = GT with those
    values, so every camera with post-processing (the player's Head camera has it on) is GT-tonemapped on Quest.
  * ColorAdjustments.colorFade (ColorParameter(0,0,0,0), hdr false, showAlpha true, showEyeDropper true) after
    `contrast` (.ctor 0x96D5BF8); IsActive also when colorFade.a > 0 (0x96D5AE8).
  * colorFilter moved out of the LUT: ColorGradingLutPass.ExecutePass (0x9737C5C) sets every LUT constant except
    _ColorFilter, and the game's LutBuilderLdr has no _ColorFilter; the uber pass applies it instead as _Color_Tint.
  * Uber post (RenderUberPost 0x96EAED0 and its render function 0x96F341C; OnTilePostProcessPass the same):
    _Color_Tint = ColorAdjustments active ? colorFilter : white, _Color_Fade = active ? colorFade : clear (SetColor),
    GT: keyword _TONEMAP_GT, _Tonemap_GT_Params1 = (1, contrast, linearStart, linearLength),
    _Tonemap_GT_Params2 = (blackTightness, blackLevel, 0, 0).
  * Shader math, read from the game's OnTileUberPost _TONEMAP_GT program (SPIR-V, decompiled): after post exposure,
    x = lerp(x * tint, fade.rgb, fade.a), then Uchimura's GT curve (T * w0 + L * w1 + S * w2, T with saturate(x / m),
    S saturated), saturate, then user LUT and internal LUT as stock.
  Not ported (no effect on the picture): the LUT cache (ColorGradingLutPass.ComputeLutHash), PlatformAutoDetect XR-mobile
  detection, URPReflectionProbeSettings.isAvailableInPlayerBuild (the kit's KeepReflectionProbeSettings does it).

The PC player uses URP's standard post-processing path (PostProcessPassRenderGraph + UberPost); the Quest runs the same
grading in OnTilePostProcessFeature. Both paths call the same grading function in the game.

Copies Library/PackageCache/com.unity.render-pipelines.universal@*/ (with its .meta files, so asset GUIDs stay) to
Packages/com.unity.render-pipelines.universal/, then edits it. Safe to run twice; fails if an anchor is not found once.
"""
import os, sys, glob, json, shutil

MARK = 'PORT (render'


def _same(t):
    return t.replace('colour', 'color').replace('Colour', 'Color')


def edit(path, old, new, count=1):
    s = open(path, encoding='utf-8', newline='').read()
    # already in, also when a project was patched by an earlier wording of this text
    if new in s or _same(new) in _same(s):
        return False
    n = s.count(old)
    if n != count:
        raise SystemExit(f'{path}: expected {count} x {old[:70]!r}, found {n}')
    s = s.replace(old, new)
    open(path, 'w', encoding='utf-8', newline='').write(s)
    return True


def nl(path):
    return '\r\n' if '\r\n' in open(path, encoding='utf-8', newline='').read() else '\n'


def main():
    proj = os.path.abspath(sys.argv[1])
    dst = os.path.join(proj, 'Packages', 'com.unity.render-pipelines.universal')
    if not os.path.isdir(dst):
        src = glob.glob(os.path.join(proj, 'Library', 'PackageCache', 'com.unity.render-pipelines.universal@*'))
        if len(src) != 1: raise SystemExit(f'URP package cache not found (or ambiguous) in {proj}: {src}')
        ver = json.load(open(os.path.join(src[0], 'package.json'), encoding='utf-8'))['version']
        if ver != '17.3.0': raise SystemExit(f'URP {ver}: this patch is for 17.3.0 (the game build)')
        shutil.copytree(src[0], dst)
        print('embedded', src[0], '->', dst)
    ver = json.load(open(os.path.join(dst, 'package.json'), encoding='utf-8'))['version']
    if ver != '17.3.0': raise SystemExit(f'embedded URP is {ver}, not 17.3.0')
    R = lambda *p: os.path.join(dst, *p)
    changed = []

    # ---- Tonemapping: GT mode and parameters
    p = R('Runtime', 'Overrides', 'Tonemapping.cs'); e = nl(p)
    if edit(p, '        ACES, // ACES Filmic reference tonemapper (custom approximation)' + e + '    }',
            '        ACES, // ACES Filmic reference tonemapper (custom approximation)' + e + e +
            '        /// <summary>' + e +
            '        /// PORT (render): the game\'s Gran Turismo (Uchimura) tonemapper - H3VR2 v200584 ships a modified URP (value 3).' + e +
            '        /// </summary>' + e +
            '        GT,' + e + '    }'): changed.append(p)
    old = '        public TonemappingModeParameter mode = new TonemappingModeParameter(TonemappingMode.None);' + e
    if edit(p, old, old + e +
            '        // PORT (render): the game\'s URP declares these right after mode (Tonemapping .ctor 0x96D7E2C: defaults, ranges).' + e +
            '        [Tooltip("Contrast for GT tonemapper.")]' + e +
            '        public ClampedFloatParameter gtContrast = new ClampedFloatParameter(1f, 0.2f, 2f);' + e +
            '        [Tooltip("Start of linear section, or foot size, for GT tonemapper.")]' + e +
            '        public ClampedFloatParameter gtLinearStart = new ClampedFloatParameter(0.22f, 0.01f, 0.99f);' + e +
            '        [Tooltip("Length of linear section, or inverse shoulder size, for GT tonemapper.")]' + e +
            '        public ClampedFloatParameter gtLinearLength = new ClampedFloatParameter(0.4f, 0.01f, 0.9f);' + e +
            '        [Tooltip("Black tightness, or foot strength, for GT tonemapper.")]' + e +
            '        public ClampedFloatParameter gtBlackTightness = new ClampedFloatParameter(1.33f, 1f, 3f);' + e +
            '        [Tooltip("Black level for GT tonemapper.")]' + e +
            '        public ClampedFloatParameter gtBlackLevel = new ClampedFloatParameter(0f, 0f, 1f);' + e): changed.append(p)

    # ---- ColorAdjustments: colorFade, IsActive
    p = R('Runtime', 'Overrides', 'ColorAdjustments.cs'); e = nl(p)
    old = '        public ClampedFloatParameter contrast = new ClampedFloatParameter(0f, -100f, 100f);' + e
    if edit(p, old, old + e +
            '        /// <summary>' + e +
            '        /// PORT (render): the game\'s URP (v200584) - fades the render to a color, strength = alpha (.ctor 0x96D5BF8).' + e +
            '        /// </summary>' + e +
            '        [Tooltip("Tint the render by fading to a color. Strength is color alpha")]' + e +
            '        public ColorParameter colorFade = new ColorParameter(new Color(0f, 0f, 0f, 0f), false, true, true);' + e): changed.append(p)
    if edit(p, '                || colorFilter != Color.white' + e,
            '                || colorFilter != Color.white' + e +
            '                || colorFade.value.a > 0f   // PORT (render): IsActive 0x96D5AE8' + e): changed.append(p)

    # ---- keyword
    p = R('Runtime', 'UniversalRenderPipelineCore.cs'); e = nl(p)
    old = '        public const string TonemapNeutral = "_TONEMAP_NEUTRAL";' + e
    if edit(p, old, old + e +
            '        /// <summary> PORT (render): keyword used for the game\'s GT Tonemapping. </summary>' + e +
            '        public const string TonemapGT = "_TONEMAP_GT";' + e): changed.append(p)

    # ---- LUT pass: no color filter in the LUT (the uber pass tints)
    p = R('Runtime', 'Passes', 'ColorGradingLutPass.cs'); e = nl(p)
    if edit(p, '                material.SetVector(ShaderConstants._ColorFilter, colorAdjustments.colorFilter.value.linear);',
            '                // PORT (render): the game\'s ExecutePass (0x9737C5C) sets no _ColorFilter and its LutBuilderLdr has none;' + e +
            '                // the uber pass applies colorFilter as _Color_Tint before tonemapping. White = no filter here.' + e +
            '                material.SetVector(ShaderConstants._ColorFilter, Vector4.one);'): changed.append(p)

    # ---- uber pass: tint, fade, GT
    p = R('Runtime', 'Passes', 'PostProcessPassRenderGraph.cs'); e = nl(p)
    old = '            public static readonly int _UserLut_Params = Shader.PropertyToID("_UserLut_Params");' + e
    if edit(p, old, old + e +
            '            // PORT (render): the game\'s uber constants' + e +
            '            public static readonly int _Tonemap_GT_Params1 = Shader.PropertyToID("_Tonemap_GT_Params1");' + e +
            '            public static readonly int _Tonemap_GT_Params2 = Shader.PropertyToID("_Tonemap_GT_Params2");' + e +
            '            public static readonly int _Color_Tint = Shader.PropertyToID("_Color_Tint");' + e +
            '            public static readonly int _Color_Fade = Shader.PropertyToID("_Color_Fade");' + e): changed.append(p)
    old = '            internal Vector4 userLutParams;' + e + '            internal Material material;' + e
    if edit(p, old,
            '            internal Vector4 userLutParams;' + e +
            '            internal Color colorTint;   // PORT (render)' + e +
            '            internal Color colorFade;   // PORT (render)' + e +
            '            internal Material material;' + e): changed.append(p)
    old = '            internal TonemappingMode toneMappingMode;' + e + '            internal bool isHdrGrading;' + e
    if edit(p, old,
            '            internal TonemappingMode toneMappingMode;' + e +
            '            internal Vector4 tonemapGTParams1;   // PORT (render)' + e +
            '            internal Vector4 tonemapGTParams2;   // PORT (render)' + e +
            '            internal bool isHdrGrading;' + e): changed.append(p)
    old = '                passData.toneMappingMode = m_Tonemapping.mode.value;' + e
    if edit(p, old, old +
            '                // PORT (render): the game\'s RenderUberPost (0x96EAED0)' + e +
            '                bool colorAdjustmentsActive = m_ColorAdjustments.IsActive();' + e +
            '                passData.colorTint = colorAdjustmentsActive ? m_ColorAdjustments.colorFilter.value : Color.white;' + e +
            '                passData.colorFade = colorAdjustmentsActive ? m_ColorAdjustments.colorFade.value : Color.clear;' + e +
            '                if (m_Tonemapping.mode.value == TonemappingMode.GT)' + e +
            '                {' + e +
            '                    passData.tonemapGTParams1 = new Vector4(1f, m_Tonemapping.gtContrast.value, m_Tonemapping.gtLinearStart.value, m_Tonemapping.gtLinearLength.value);' + e +
            '                    passData.tonemapGTParams2 = new Vector4(m_Tonemapping.gtBlackTightness.value, m_Tonemapping.gtBlackLevel.value, 0f, 0f);' + e +
            '                }' + e): changed.append(p)
    old = '                    material.SetVector(ShaderConstants._UserLut_Params, data.userLutParams);' + e
    if edit(p, old, old +
            '                    material.SetColor(ShaderConstants._Color_Tint, data.colorTint);   // PORT (render): 0x96F35B0' + e +
            '                    material.SetColor(ShaderConstants._Color_Fade, data.colorFade);   // PORT (render): 0x96F35D0' + e): changed.append(p)
    old = '                            case TonemappingMode.ACES: CoreUtils.SetKeyword(material, ShaderKeywordStrings.TonemapACES, true); break;' + e
    if edit(p, old, old +
            '                            case TonemappingMode.GT:   // PORT (render): 0x96F3830' + e +
            '                                CoreUtils.SetKeyword(material, ShaderKeywordStrings.TonemapGT, true);' + e +
            '                                material.SetVector(ShaderConstants._Tonemap_GT_Params1, data.tonemapGTParams1);' + e +
            '                                material.SetVector(ShaderConstants._Tonemap_GT_Params2, data.tonemapGTParams2);' + e +
            '                                break;' + e): changed.append(p)

    # ---- shaders
    p = R('Shaders', 'PostProcessing', 'UberPost.shader'); e = nl(p)
    if edit(p, '        #pragma multi_compile_local_fragment _ _HDR_GRADING _TONEMAP_ACES _TONEMAP_NEUTRAL' + e,
            '        #pragma multi_compile_local_fragment _ _HDR_GRADING _TONEMAP_ACES _TONEMAP_NEUTRAL _TONEMAP_GT   // PORT (render)' + e): changed.append(p)
    old = '        #include "Packages/com.unity.render-pipelines.universal/Shaders/PostProcessing/Common.hlsl"' + e
    if edit(p, old, '        #define PORT_GAME_GRADING 1   // PORT (render): the game\'s tint / fade / GT grading (Common.hlsl)' + e + old): changed.append(p)

    p = R('Shaders', 'PostProcessing', 'Common.hlsl'); e = nl(p)
    old = '#include "Packages/com.unity.render-pipelines.core/Runtime/Utilities/Blit.hlsl"' + e
    if edit(p, old, old + e +
            '// PORT (render): H3VR2 v200584 ships a modified URP. Its uber post grades with a color tint (ColorAdjustments.colorFilter,' + e +
            '// moved out of the LUT), a color fade (ColorAdjustments.colorFade) and a GT (Uchimura) tonemapper - read from the' + e +
            '// game\'s OnTileUberPost _TONEMAP_GT program (SPIR-V) and RenderUberPost (0x96EAED0). Only UberPost defines PORT_GAME_GRADING.' + e +
            '#if defined(PORT_GAME_GRADING)' + e +
            'float4 _Tonemap_GT_Params1;   // P (1), a (gtContrast), m (gtLinearStart), l (gtLinearLength)' + e +
            'float4 _Tonemap_GT_Params2;   // c (gtBlackTightness), b (gtBlackLevel), 0, 0' + e +
            'float4 _Color_Tint;' + e +
            'float4 _Color_Fade;' + e + e +
            'float3 PortTonemapGT(float3 x)' + e +
            '{' + e +
            '    float P = _Tonemap_GT_Params1.x, a = _Tonemap_GT_Params1.y, m = _Tonemap_GT_Params1.z, l = _Tonemap_GT_Params1.w;' + e +
            '    float c = _Tonemap_GT_Params2.x, b = _Tonemap_GT_Params2.y;' + e +
            '    float S0 = (P - m) * l / a + m;          // start of the shoulder' + e +
            '    float S1 = (P - m) * l + m;' + e +
            '    float CP = -(P * a / (P - S1)) / P;' + e +
            '    float3 u = saturate(1.0 - x / m);' + e +
            '    float3 w0 = u * u * (3.0 - 2.0 * u);     // 1 - smoothstep(0, m, x)' + e +
            '    float3 w2 = step((float3)S0, x);         // x >= S0' + e +
            '    float3 w1 = 1.0 - w0 - w2;' + e +
            '    float3 T = m * exp2(log2(saturate(x / m)) * c) + b;' + e +
            '    float3 S = saturate(P - (P - S1) * exp(CP * (x - S0)));' + e +
            '    float3 L = a * (x - m) + m;' + e +
            '    return saturate(T * w0 + L * w1 + S * w2);' + e +
            '}' + e +
            '#endif' + e): changed.append(p)
    old = '#elif _TONEMAP_NEUTRAL' + e + '    input = NeutralTonemap(input);' + e
    if edit(p, old, old +
            '#elif defined(_TONEMAP_GT) && defined(PORT_GAME_GRADING)   // PORT (render)' + e +
            '    input = PortTonemapGT(input);' + e): changed.append(p)
    old = '    input *= postExposure;' + e
    if edit(p, old, old +
            '#if defined(PORT_GAME_GRADING)   // PORT (render): tint, then fade, before tonemapping (game OnTileUberPost)' + e +
            '    input = lerp(input * _Color_Tint.rgb, _Color_Fade.rgb, _Color_Fade.a);' + e +
            '#endif' + e): changed.append(p)

    print('changed:' if changed else 'already patched', *sorted(set(os.path.relpath(c, dst) for c in changed)), sep='\n  ')


if __name__ == '__main__':
    main()
