"""Unit tests for RETUBED lag-spike & performance optimizations (no game files, Unity, or network).

    python -m unittest recomp.tests.test_perf_optimizations -v
"""
import importlib.util
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import types
import unittest

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
RECOMP = os.path.join(ROOT, 'recomp')
TOOLS = os.path.join(ROOT, 'port', 'unity_test_kit', 'tools')
PATCHES = os.path.join(ROOT, 'port', 'patches')

sys.path.insert(0, RECOMP)
sys.path.insert(0, TOOLS)

import convert  # noqa: E402
from recomplib import burst  # noqa: E402
from recomplib import compile as C  # noqa: E402
import bench_compare  # noqa: E402
import check_stereo_shaders  # noqa: E402
import pc_transcode  # noqa: E402


def _load_assemble():
    spec = importlib.util.spec_from_file_location('retubed_assemble', os.path.join(RECOMP, 'player', 'assemble.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ASSEMBLE = _load_assemble()


def put(path, data, mode='w'):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, mode, **({} if 'b' in mode else {'encoding': 'utf-8', 'newline': ''})) as f:
        f.write(data)


def check_balanced_braces(cs_text):
    depth_brace = 0
    depth_paren = 0
    i, n = 0, len(cs_text)
    interp_brace_stack = []
    while i < n:
        c = cs_text[i]
        if c == '/' and cs_text.startswith('//', i):
            nl = cs_text.find('\n', i)
            i = n if nl < 0 else nl + 1
            continue
        if c == '/' and cs_text.startswith('/*', i):
            end = cs_text.find('*/', i + 2)
            i = n if end < 0 else end + 2
            continue
        if c == '$' and i + 1 < n and cs_text[i + 1] == '"':
            i += 2
            while i < n:
                if cs_text[i] == '\\':
                    i += 2
                    continue
                if cs_text[i] == '"':
                    i += 1
                    break
                if cs_text[i] == '{':
                    if i + 1 < n and cs_text[i + 1] == '{':
                        i += 2
                        continue
                    interp_brace_stack.append(depth_brace)
                    depth_brace += 1
                    i += 1
                    break
                i += 1
            continue
        if c == '"':
            verbatim = i > 0 and cs_text[i - 1] == '@'
            i += 1
            while i < n:
                if not verbatim and cs_text[i] == '\\':
                    i += 2
                    continue
                if cs_text[i] == '"':
                    if verbatim and i + 1 < n and cs_text[i + 1] == '"':
                        i += 2
                        continue
                    break
                i += 1
            i += 1
            continue
        if c == "'":
            i += 1
            while i < n and cs_text[i] != "'":
                i += 2 if cs_text[i] == '\\' else 1
            i += 1
            continue
        if c == '{':
            depth_brace += 1
        elif c == '}':
            depth_brace -= 1
            if depth_brace < 0:
                return False, 'negative brace depth'
            if interp_brace_stack and depth_brace == interp_brace_stack[-1]:
                interp_brace_stack.pop()
                i += 1
                while i < n:
                    if cs_text[i] == '\\':
                        i += 2
                        continue
                    if cs_text[i] == '"':
                        i += 1
                        break
                    if cs_text[i] == '{':
                        if i + 1 < n and cs_text[i + 1] == '{':
                            i += 2
                            continue
                        interp_brace_stack.append(depth_brace)
                        depth_brace += 1
                        i += 1
                        break
                    i += 1
                continue
        elif c == '(':
            depth_paren += 1
        elif c == ')':
            depth_paren -= 1
            if depth_paren < 0:
                return False, 'negative paren depth'
        i += 1
    if depth_brace != 0:
        return False, f'unclosed braces ({depth_brace})'
    if depth_paren != 0:
        return False, f'unclosed parens ({depth_paren})'
    return True, 'ok'


class BenchCompareTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.t = self._td.name

    def tearDown(self):
        self._td.cleanup()

    def test_compare_hitch_logs_and_json_export(self):
        before = (
            '[PortTest] hitch: SUMMARY phase | pass | frames>15ms | worst ms\n'
            '[PortTest] hitch: wo: 20 WorkOrderDefinitions; ReloadWorkorders x5, stack traces None: ms 200 210 (median 205.0); heap delta MB 41.0; collections 5\n'
            '[PortTest] hitch: HITCH hub load | pass 1 | 210.0 ms, alloc 41.0 MB, gc +5\n'
            '[PortTest] hitch: HITCH gun | pass 1 | 35.0 ms, alloc 1.0 MB, gc +0\n'
            '[PortTest] hitch: SUMMARY hub load | 1 | 1 | 210.0 | attributed: shader 0.0 ms\n'
            '[PortTest] hitch: TOTAL pass 1 | in-play hitches 2 = 245.0 ms: shader 35.0 ms, gc 210.0 ms, loading 0 = 0.0 ms, other 0 = 0.0 ms | loading-screen hitches 0 = 0.0 ms | new PSOs 5, new variants 2, GC collections 5\n'
            '[PortTest] hitch: TOTAL pass 2 | in-play hitches 1 = 22.0 ms: shader 0 = 0.0 ms, gc 22.0 ms, loading 0 = 0.0 ms, other 0 = 0.0 ms | loading-screen hitches 0 = 0.0 ms | new PSOs 0, new variants 0, GC collections 1\n'
        )
        # Keep regex pattern matchable cleanly (Fix shader/gc pairs)
        before = before.replace('shader 35.0 ms, gc 210.0 ms', 'shader 1 = 35.0 ms, gc 1 = 210.0 ms')
        after = (
            '[PortTest] hitch: SUMMARY phase | pass | frames>15ms | worst ms\n'
            '[PortTest] hitch: wo: 20 WorkOrderDefinitions; ReloadWorkorders x5, stack traces None: ms 11 12 (median 11.5); heap delta MB 1.2; collections 0\n'
            '[PortTest] hitch: HITCH hub load | pass 1 | 16.0 ms, alloc 1.2 MB, gc +0\n'
            '[PortTest] hitch: SUMMARY hub load | 1 | 1 | 16.0 | attributed: shader 0.0 ms\n'
            '[PortTest] hitch: TOTAL pass 1 | in-play hitches 1 = 16.0 ms: shader 0 = 0.0 ms, gc 0 = 0.0 ms, loading 1 = 16.0 ms, other 0 = 0.0 ms | loading-screen hitches 0 = 0.0 ms | new PSOs 0, new variants 0, GC collections 0\n'
            '[PortTest] hitch: TOTAL pass 2 | in-play hitches 0 = 0.0 ms: shader 0 = 0.0 ms, gc 0 = 0.0 ms, loading 0 = 0.0 ms, other 0 = 0.0 ms | loading-screen hitches 0 = 0.0 ms | new PSOs 0, new variants 0, GC collections 0\n'
        )
        b_path = os.path.join(self.t, 'before.txt')
        a_path = os.path.join(self.t, 'after.txt')
        out_json = os.path.join(self.t, 'cmp.json')
        put(b_path, before)
        put(a_path, after)
        rc = bench_compare.main(['--before', b_path, '--after', a_path, '--json', out_json])
        self.assertEqual(rc, 0)
        res = json.load(open(out_json, encoding='utf-8'))
        by_m = {r['metric']: r for r in res['rows']}
        self.assertEqual(by_m['workorder_reload_ms']['before'], 205.0)
        self.assertEqual(by_m['workorder_reload_ms']['after'], 11.5)
        self.assertLess(by_m['pass1_hitch_ms']['delta'], 0)
        self.assertLess(by_m['worst_frame_ms']['delta'], 0)

    def test_parse_perf_report_json(self):
        rep = {
            'frames': 1000,
            'session': {'median_frame_ms': 8.2},
            'slow_frames_gameplay': 12,
            'slow_pct': 1.2,
            'episodes_gameplay': 2,
            'xr_dropped_total': 4,
            'ranking': [{'cause': 'gc', 'lost_ms': 42.5}],
            'episodes': [
                {'transition': False, 'quitting': False, 'worst_ms': 28.0, 'gc_collections': 1,
                 'worst_frame': {'GC Allocated In Frame': 4 * 1024 * 1024}},
            ],
        }
        p = os.path.join(self.t, 'perf.json')
        put(p, json.dumps(rep))
        parsed = bench_compare.load_capture(p)
        self.assertEqual(parsed['median_frame_ms'], 8.2)
        self.assertEqual(parsed['worst_frame_alloc_mb'], 4.0)
        self.assertEqual(parsed['gameplay_lost_ms'], 42.5)


class PatchTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.t = self._td.name

    def tearDown(self):
        self._td.cleanup()

    def test_workorder_batch_patch_applies_and_is_idempotent(self):
        save_cs = (
            'namespace Synth.Save {\n'
            '\tpublic class SyntheticSaveData {\n'
            '\t\tpublic class NestedData {\n'
            '\t\t\tpublic int Version { get; set; }\n'
            '\t\t}\n'
            '\t\tpublic void SaveImmediate()\n'
            '\t\t{\n'
            '\t\t\tWriteNow();\n'
            '\t\t}\n'
            '\t}\n'
            '}\n'
        )
        wom_cs = (
            'namespace Synth.Game {\n'
            '\tpublic class WorkOrderManager {\n'
            '\t\tpublic void UpdateWorkorderUI()\n'
            '\t\t{\n'
            '\t\t\tRedrawDelayed();\n'
            '\t\t}\n'
            '\t\tpublic void UpdateWorkorderUIImmediate()\n'
            '\t\t{\n'
            '\t\t\tRedraw();\n'
            '\t\t}\n'
            '\t\tpublic void ReloadWorkorders()\n'
            '\t\t{\n'
            '\t\t\tforeach (var d in defs) { Load(); UpdateWorkorderUI(); UpdateWorkorderUIImmediate(); }\n'
            '\t\t}\n'
            '\t}\n'
            '}\n'
        )
        put(os.path.join(self.t, 'Footlong.Save', 'SaveData.cs'), save_cs)
        put(os.path.join(self.t, 'Footlong', 'WorkOrderManager.cs'), wom_cs)
        env = dict(os.environ, PORT_SRC=self.t, PYTHONDONTWRITEBYTECODE='1')
        p = os.path.join(PATCHES, '580_WorkOrderManager_batch_reload_save.py')
        r1 = subprocess.run([sys.executable, p], env=env, capture_output=True, text=True)
        self.assertEqual(r1.returncode, 0, r1.stderr)
        patched_save = open(os.path.join(self.t, 'Footlong.Save', 'SaveData.cs'), encoding='utf-8').read()
        patched_wom = open(os.path.join(self.t, 'Footlong', 'WorkOrderManager.cs'), encoding='utf-8').read()
        self.assertIn('_PortBatchSaveDepth', patched_save)
        self.assertIn('_PortFlushPendingImmediateSaves', patched_save)
        self.assertIn('_portBatchUiDepth', patched_wom)
        self.assertIn('_PortBatchEnabled', patched_wom)
        self.assertIn('-port-no-batch-workorders', patched_wom)
        self.assertIn('#580', patched_wom)
        self.assertIn('_portPendingUi', patched_wom)
        self.assertIn('_portPendingUiRegular', patched_wom)
        self.assertIn('finally', patched_wom)
        ok_s, msg_s = check_balanced_braces(patched_save)
        ok_w, msg_w = check_balanced_braces(patched_wom)
        self.assertTrue(ok_s, msg_s)
        self.assertTrue(ok_w, msg_w)

        r2 = subprocess.run([sys.executable, p], env=env, capture_output=True, text=True)
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertEqual(open(os.path.join(self.t, 'Footlong.Save', 'SaveData.cs'), encoding='utf-8').read(), patched_save)
        self.assertEqual(open(os.path.join(self.t, 'Footlong', 'WorkOrderManager.cs'), encoding='utf-8').read(), patched_wom)

    def test_workorder_patch_skips_cleanly_when_missing(self):
        env = dict(os.environ, PORT_SRC=self.t, PYTHONDONTWRITEBYTECODE='1')
        p = os.path.join(PATCHES, '580_WorkOrderManager_batch_reload_save.py')
        r = subprocess.run([sys.executable, p], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('skipped', r.stdout)

    def test_procclusion_relift_uses_persistent_scratch_and_frame_dedup(self):
        text = open(os.path.join(PATCHES, '130_PROcclusionWorld_relift.py'), encoding='utf-8').read()
        self.assertIn('EnsureScratchArray', text)
        self.assertIn('DisposeScratch', text)
        self.assertIn('_scratchLastFrame', text)
        self.assertNotIn('Allocator.TempJob', text)


class BurstAndBuildTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.t = self._td.name

    def tearDown(self):
        self._td.cleanup()

    def test_dots_debug_removed_from_default_compile_and_opt_in(self):
        desc = C.load_description()
        self.assertNotIn('UNITY_DOTS_DEBUG', desc['defines'])
        rsp = C.response_file(desc, desc['assemblies'][0], ['a.cs'], 'a.dll', [], [], extra_defines=['UNITY_DOTS_DEBUG'])
        self.assertIn('-define:UNITY_DOTS_DEBUG', rsp)

    def test_find_bcl_and_response_file(self):
        pk = os.path.join(self.t, 'packages')
        bcl = os.path.join(pk, 'com.unity.burst', '.Runtime', 'bcl.exe')
        put(bcl, b'MZ', 'wb')
        self.assertEqual(burst.find_bcl(unity_packages=pk), os.path.abspath(bcl))
        rsp = burst.build_response_file(
            [os.path.join(self.t, 'Footlong.Ballistics.dll')],
            [os.path.join(self.t, 'Managed')],
            os.path.join(self.t, 'out', 'lib_burst_generated'),
            os.path.join(self.t, 'cache'),
        )
        self.assertIn('--platform=Windows', rsp)
        self.assertIn('--backend=burst-llvm-19', rsp)
        self.assertIn('--target=X64_SSE2', rsp)
        self.assertIn('--root-assembly=', rsp)

    def test_burst_response_file_quotes_spaces(self):
        rsp = burst.build_response_file(
            [os.path.join(self.t, 'dir with space', 'Footlong.Ballistics.dll')],
            [os.path.join(self.t, 'managed dir')],
            os.path.join(self.t, 'out dir', 'lib_burst_generated'),
            os.path.join(self.t, 'cache dir'),
            targets=('X64_SSE2',),
        )
        self.assertIn('--output="', rsp)
        self.assertIn('--output="', rsp)
        self.assertIn('--assembly-folder="', rsp)
        self.assertIn('--root-assembly="', rsp)

    def test_convert_fingerprints_react_to_shader_warmup_and_hdr_format(self):
        data_file = os.path.join(self.t, 'footlong.base.hdog')
        sw_dir = os.path.join(self.t, 'warmup')
        put(data_file, 'hdog')
        put(os.path.join(sw_dir, 'vulkan.graphicsstate'), 'v1')
        stages = {
            'verify': {'output': 'v0'},
            'stubs': {'output': 's0'},
            'burst': {'output': 'skipped'},
            'content': {'output': 'c0'},
            'textures': {'output': 't0'},
        }
        ctx = types.SimpleNamespace(
            root=ROOT,
            out=os.path.join(self.t, 'out'),
            m=types.SimpleNamespace(stage=lambda k: stages.get(k)),
            a=types.SimpleNamespace(
                data=data_file,
                content_jobs=None,
                empty_player=None,
                vendor=None,
                settings_from_apk=False,
                content_mode='link',
                shader_warmup=sw_dir,
            ),
        )
        fp_asm_1 = convert.assemble_fp(ctx)
        put(os.path.join(sw_dir, 'vulkan.graphicsstate'), 'v2')
        fp_asm_2 = convert.assemble_fp(ctx)
        self.assertNotEqual(fp_asm_1, fp_asm_2)

        prev_hdr = os.environ.get('RECOMP_HDR_FORMAT')
        try:
            os.environ['RECOMP_HDR_FORMAT'] = 'rgbahalf'
            fp_cnt_1 = convert.content_fp(ctx)
            os.environ['RECOMP_HDR_FORMAT'] = 'bc6h'
            fp_cnt_2 = convert.content_fp(ctx)
            self.assertNotEqual(fp_cnt_1, fp_cnt_2)
        finally:
            if prev_hdr is None:
                os.environ.pop('RECOMP_HDR_FORMAT', None)
            else:
                os.environ['RECOMP_HDR_FORMAT'] = prev_hdr

    def test_convert_burst_stage_skipped_by_default_and_enabled_by_flag(self):
        c_off = types.SimpleNamespace(a=types.SimpleNamespace(burst_aot=False, ilpp_burst='off', dots_debug=False))
        self.assertFalse(convert.burst_enabled(c_off))
        self.assertEqual(convert.compile_defines(c_off), [])
        c_on = types.SimpleNamespace(a=types.SimpleNamespace(burst_aot=True, ilpp_burst='aot', dots_debug=True))
        self.assertTrue(convert.burst_enabled(c_on))
        self.assertEqual(convert.compile_defines(c_on), ['UNITY_DOTS_DEBUG'])

    def test_tune_boot_config_creates_and_updates_slice(self):
        bc = os.path.join(self.t, 'boot.config')
        put(bc, 'gfx-enable-gfx-jobs=1\n')
        self.assertTrue(ASSEMBLE.tune_boot_config(bc, 3))
        self.assertIn('gc-max-time-slice=3', open(bc, encoding='utf-8').read())
        self.assertFalse(ASSEMBLE.tune_boot_config(bc, 3))
        put(bc, 'gfx-enable-gfx-jobs=1\ngc-max-time-slice=10\n')
        self.assertTrue(ASSEMBLE.tune_boot_config(bc, 3))
        txt = open(bc, encoding='utf-8').read()
        self.assertIn('gc-max-time-slice=3', txt)
        self.assertNotIn('gc-max-time-slice=10', txt)

    def test_burst_target_detection_and_windows_subset_copy(self):
        detected = burst.detect_host_target()
        self.assertIn(detected, ('X64_SSE2', 'X64_SSE4', 'AVX2'))
        self.assertEqual(burst.resolve_targets('auto'), (detected,))
        self.assertEqual(burst.resolve_targets('AVX2'), ('AVX2',))

        src = os.path.join(self.t, 'burst_src')
        dst = os.path.join(self.t, 'burst_dst')
        put(os.path.join(src, 'Unity.Burst.CodeGen', 'Burst.cs'), '// cg')
        put(os.path.join(src, 'package.json'), '{}')
        put(os.path.join(src, '.Runtime', 'bcl.exe'), b'MZ', 'wb')
        put(os.path.join(src, '.Runtime', 'burst-llvm-19.dll'), b'MZ', 'wb')
        put(os.path.join(src, '.Runtime', 'libburst-llvm-19.so'), b'ELF', 'wb')
        put(os.path.join(src, '.Runtime', 'libburst-llvm-19.dylib'), b'MACHO', 'wb')
        put(os.path.join(src, '.Runtime', 'burst-llvm-19-arm64.dll'), b'MZ', 'wb')
        put(os.path.join(src, '.Runtime', 'burst-llvm-B4B9E3881B00232E_19.dll'), b'MZ', 'wb')
        put(os.path.join(src, '.Runtime', 'libs', 'burstRTL_w64.lib'), b'!<arch>\n', 'wb')
        n = burst.copy_burst_windows_x64(src, dst)
        self.assertEqual(n, 5)
        self.assertTrue(os.path.isfile(os.path.join(dst, '.Runtime', 'bcl.exe')))
        self.assertTrue(os.path.isfile(os.path.join(dst, '.Runtime', 'burst-llvm-19.dll')))
        self.assertTrue(os.path.isfile(os.path.join(dst, '.Runtime', 'libs', 'burstRTL_w64.lib')))
        self.assertFalse(os.path.exists(os.path.join(dst, '.Runtime', 'libburst-llvm-19.so')))
        self.assertFalse(os.path.exists(os.path.join(dst, '.Runtime', 'burst-llvm-19-arm64.dll')))
        self.assertFalse(os.path.exists(os.path.join(dst, '.Runtime', 'burst-llvm-B4B9E3881B00232E_19.dll')))

    def test_rl_build_stagemap_and_burst_detection(self):
        sys.path.insert(0, os.path.join(RECOMP, 'release'))
        import rl_build as RB
        sm = RB.StageMap()
        self.assertTrue(sm.feed('12:00:00 burst: running'))
        self.assertEqual(sm.stage, 'burst')
        self.assertIn('Burst', sm.text())

        install = os.path.join(self.t, 'install')
        put(os.path.join(install, 'release.json'), json.dumps({
            'layout': {'player': 'player/RETUBED'},
        }))
        os.makedirs(os.path.join(install, 'player', 'RETUBED'), exist_ok=True)
        tools_json = os.path.join(self.t, 'tools.json')
        pk_dir = os.path.join(self.t, 'upkg')
        put(tools_json, json.dumps({'unity_packages': pk_dir}))
        b = RB.Build(types.SimpleNamespace(install=install, datadir=os.path.join(self.t, 'data'), no_burst_aot=False), RB.Protocol())
        self.assertFalse(b._burst_aot_available(tools_json))
        put(os.path.join(pk_dir, 'com.unity.burst', '.Runtime', 'bcl.exe'), b'MZ', 'wb')
        self.assertTrue(b._burst_aot_available(tools_json))


class TranscodeAndStereoTests(unittest.TestCase):
    def test_pad4_f16_and_clamp_negative_and_nan(self):
        # 2x2 RGBA16F: pixel (0,0) has negative and NaN half-float values; pixel (1,0) valid +1.0 (0x3C00)
        px_bad = struct.pack('<4H', 0xBC00, 0x7E00, 0x3C00, 0x3C00)
        px_ok = struct.pack('<4H', 0x3C00, 0x4000, 0x4200, 0x3C00)
        raw = px_bad + px_ok + px_ok + px_ok
        clamped = pc_transcode._clamp_f16_unsigned(raw)
        vals = struct.unpack('<4H', clamped[:8])
        self.assertEqual(vals[:2], (0, 0))
        self.assertEqual(vals[2:], (0x3C00, 0x3C00))
        padded, pw, ph = pc_transcode._pad4_f16(clamped, 2, 2)
        self.assertEqual((pw, ph), (4, 4))
        self.assertEqual(len(padded), 4 * 4 * 8)

    def test_make_and_extract_dx10_dds(self):
        payload = bytes(range(32))
        dds = pc_transcode._make_dds_rgba16f(payload, 2, 2)
        self.assertEqual(dds[:4], b'DDS ')
        extracted = pc_transcode._extract_dds_payload(dds, len(payload))
        self.assertEqual(extracted, payload)

    def test_stereo_shader_classification(self):
        s1 = check_stereo_shaders.classify_shader_keywords('LitA', ['_MAIN_LIGHT_SHADOWS', 'STEREO_MULTIVIEW_ON'])
        s2 = check_stereo_shaders.classify_shader_keywords('CustomB', ['FOG_EXP'])
        res_partial = check_stereo_shaders.summarize_audit([s1, s2])
        self.assertEqual(res_partial['verdict'], 'PARTIAL')
        self.assertEqual(res_partial['missing_shaders'], ['CustomB'])
        res_ready = check_stereo_shaders.summarize_audit([s1])
        self.assertEqual(res_ready['verdict'], 'READY')


class CSharpSyntaxAndSeamTests(unittest.TestCase):
    FILES = [
        'port/unity_test_kit/Assets/PortTest/Game/RecompUiInput.cs',
        'port/unity_test_kit/Assets/PortTest/Game/RecompPsvr2.cs',
        'port/unity_test_kit/Assets/PortTest/Game/RecompSenseThumb.cs',
        'port/unity_test_kit/Assets/PortTest/Game/RecompRuntime.cs',
        'port/unity_test_kit/Assets/PortTest/Game/RecompCursorHide.cs',
        'port/unity_test_kit/Assets/PortTest/Game/RecompTrackingGuard.cs',
        'port/unity_test_kit/Assets/PortTest/Game/RecompGpuMemory.cs',
        'port/unity_test_kit/Assets/PortTest/Game/RecompHapticClips.cs',
        'port/unity_test_kit/Assets/PortTest/Game/RecompSpectatorLens.cs',
        'port/unity_test_kit/Assets/PortTest/Game/RecompSpectatorFx.cs',
        'port/unity_test_kit/Assets/PortTest/Game/RecompObjectMotion.cs',
        'port/unity_test_kit/Assets/PortTest/Game/RecompPlayerAttached.cs',
        'port/unity_test_kit/Assets/PortTest/Game/RecompFoveation.cs',
        'port/unity_test_kit/Assets/PortTest/Game/ShaderWarmup.cs',
        'port/unity_test_kit/Assets/PortTest/Editor/PortTestSetup.cs',
        'port/unity_test_kit/Assets/PortTest/Editor/RenderParity.cs',
        'port/unity_test_kit/Assets/PortTest/XrEditor/XrSetup.cs',
        'recomp/player/unity_editor/Editor/RecompEmptyPlayer.cs',
        'port/patches/353_ControllerProfiles.cs',
    ]

    def test_all_edited_cs_files_balanced(self):
        for rel in self.FILES:
            text = open(os.path.join(ROOT, *rel.split('/')), encoding='utf-8').read()
            ok, msg = check_balanced_braces(text)
            self.assertTrue(ok, f'{rel}: {msg}')

    def test_spectator_lens_uses_context_execute_command_buffer(self):
        rel = 'port/unity_test_kit/Assets/PortTest/Game/RecompSpectatorLens.cs'
        text = open(os.path.join(ROOT, *rel.split('/')), encoding='utf-8').read()
        self.assertIn('context.ExecuteCommandBuffer(resolveCmd);', text)
        self.assertIn('context.Submit();', text)
        self.assertNotIn('Graphics.ExecuteCommandBuffer', text)

    def test_probe_seams_preserved(self):
        required = {
            'port/unity_test_kit/Assets/PortTest/Game/RecompUiInput.cs': ['TestOverride', 'PollNow', 'Limited', 'Applies', 'DeviceList'],
            'port/unity_test_kit/Assets/PortTest/Game/RecompPsvr2.cs': ['TestBackend', 'Restart', 'Available', 'Status'],
            'port/unity_test_kit/Assets/PortTest/Game/RecompSenseThumb.cs': ['SetTestSystem', 'SenseSystem', 'IsSenseSystemName'],
            'port/unity_test_kit/Assets/PortTest/Game/RecompTrackingGuard.cs': ['TestSource', 'TestRebuild', 'SimulateOriginEvent', 'ResetForTest'],
            'port/unity_test_kit/Assets/PortTest/Game/RecompFoveation.cs': ['DebugLogPasses', 'DebugHarsh', 'DebugGazeHeadLocal', 'LastPatchedNames', 'FramesApplied'],
            'port/unity_test_kit/Assets/PortTest/Game/RecompCursorHide.cs': ['TestSource', 'SetEnabledForTest', 'Hidden'],
            'port/patches/353_ControllerProfiles.cs': ['FakeSource', 'DeviceSource', 'Read'],
        }
        for rel, symbols in required.items():
            text = open(os.path.join(ROOT, *rel.split('/')), encoding='utf-8').read()
            for sym in symbols:
                self.assertIn(sym, text, f'{rel} missing symbol {sym}')


if __name__ == '__main__':
    unittest.main()
