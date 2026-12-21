"""Unit tests for the converter's pure-Python pieces (synthetic input only; no game files, no Unity, no network).

    python -m unittest discover -s recomp/tests -v
"""
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import types
import unittest
import zipfile

RECOMP = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, RECOMP)

from recomplib import manifest, pins, procmon  # noqa: E402
from recomplib import compile as C  # noqa: E402
import bootstrap  # noqa: E402
import convert  # noqa: E402


def write(path, data, mode='w'):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, mode, **({} if 'b' in mode else {'encoding': 'utf-8', 'newline': ''})) as f:
        f.write(data)


class TempDir(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.t = self._td.name

    def tearDown(self):
        self._td.cleanup()


class ManifestTests(TempDir):
    def test_tree_digest_is_order_independent_and_content_sensitive(self):
        write(os.path.join(self.t, 'a', 'x.cs'), 'one')
        write(os.path.join(self.t, 'a', 'B', 'y.cs'), 'two')
        d1, n, size = manifest.tree_digest(os.path.join(self.t, 'a'))
        self.assertEqual((n, size), (2, 6))
        write(os.path.join(self.t, 'b', 'B', 'y.cs'), 'two')
        write(os.path.join(self.t, 'b', 'x.cs'), 'one')
        self.assertEqual(d1, manifest.tree_digest(os.path.join(self.t, 'b'))[0])
        write(os.path.join(self.t, 'b', 'x.cs'), 'One')
        self.assertNotEqual(d1, manifest.tree_digest(os.path.join(self.t, 'b'))[0])

    def test_tree_digest_suffix_filter(self):
        write(os.path.join(self.t, 'x.dll'), 'a')
        write(os.path.join(self.t, 'x.pdb'), 'b')
        self.assertEqual(manifest.tree_digest(self.t, ('.dll',))[1], 1)

    def test_file_sha256_known_value(self):
        p = os.path.join(self.t, 'f')
        write(p, b'abc', 'wb')
        self.assertEqual(manifest.file_sha256(p), 'BA7816BF8F01CFEA414140DE5DAE2223B00361A396177A9CB410FF61F20015AD')

    def test_manifest_roundtrip_and_drop(self):
        m = manifest.Manifest(self.t)
        m.set_stage('a', {'output': '1'})
        m.set_stage('b', {'output': '2'})
        m2 = manifest.Manifest(self.t)
        self.assertEqual(m2.stage('a')['output'], '1')
        m2.drop_from(['b'])
        self.assertIsNone(manifest.Manifest(self.t).stage('b'))


class PinsTests(TempDir):
    def test_parts_digest(self):
        write(os.path.join(self.t, 'G', 'a.dll'), 'x')
        write(os.path.join(self.t, 'G', 'a.txt'), 'y')
        d, n = pins.parts_digest(self.t, [['G', ['.dll']]])
        self.assertEqual(n, 1)
        write(os.path.join(self.t, 'G', 'a.txt'), 'changed')   # not a pinned part
        self.assertEqual(pins.parts_digest(self.t, [['G', ['.dll']]])[0], d)
        self.assertEqual(pins.parts_digest(self.t, [['missing', []]]), (None, 0))


class CompileTests(TempDir):
    def test_unity_generated(self):
        self.assertTrue(C.unity_generated('x/UnitySourceGeneratedAssemblyMonoScriptTypes_v1.cs'))
        self.assertTrue(C.unity_generated('x/__JobReflectionRegistrationOutput__123.cs'))
        self.assertTrue(C.unity_generated(os.path.join('A', 'Unity', 'Entities', 'CodeGeneratedRegistry', 'AssemblyTypeRegistry.cs')))
        self.assertFalse(C.unity_generated('x/AssemblyTypeRegistry.cs'))
        self.assertFalse(C.unity_generated('x/Footlong.cs'))

    def test_sources_use_unitys_order(self):
        # ordinal ignore-case as .NET's OrdinalIgnoreCase (upper case): '_' sorts after letters
        for n in ('eLanguage.cs', 'EventCallback.cs', '_Private.cs', 'Zeta.cs', 'sub/a.cs'):
            write(os.path.join(self.t, 'Asm', n), '')
        got = [os.path.relpath(p, os.path.join(self.t, 'Asm')).replace(os.sep, '/') for p in C.sources(self.t, 'Asm')]
        self.assertEqual(got, ['eLanguage.cs', 'EventCallback.cs', 'sub/a.cs', 'Zeta.cs', '_Private.cs'])

    def test_resolve_refs_order(self):
        player, extra, core = (os.path.join(self.t, d) for d in ('player', 'extra', 'core'))
        for d, names in ((player, ['Stub', 'UnityEngine', 'mscorlib', 'netstandard', 'System', 'System.Core']),
                         (extra, ['Stub']), (core, ['netstandard', 'System.Runtime'])):
            for n in names:
                write(os.path.join(d, n + '.dll'), 'x')
        entry = {'name': 'Me', 'references': ['Dep', 'Stub', 'UnityEngine', 'System.Runtime', 'System.Collections', 'Nowhere', 'Me']}
        refs = C.resolve_refs(entry, {'Dep': '/out/Dep.dll'}, [extra], player)
        origin = {n: o for n, _, o in refs}
        self.assertEqual(origin['Dep'], 'compiled')
        self.assertEqual(origin['Stub'], 'extra')
        self.assertEqual(origin['UnityEngine'], 'player')
        self.assertEqual(origin['System.Collections'], 'facade')
        self.assertEqual(origin['Nowhere'], 'missing')
        self.assertNotIn('Me', origin)
        self.assertEqual([n for n, _, _ in refs][:4], ['mscorlib', 'netstandard', 'System', 'System.Core'])
        refs = C.resolve_refs(entry, {}, [extra], player, [core])
        origin = {n: o for n, _, o in refs}
        self.assertEqual(origin['netstandard'], 'core')
        self.assertEqual(origin['System.Runtime'], 'core')
        self.assertNotIn('mscorlib', origin)

    def test_response_file(self):
        desc = {'defines': ['A', 'B'], 'options': ['-langversion:9.0', '/unsafe+']}
        entry = {'defines_add': ['C'], 'defines_remove': ['A'], 'options_add': ['/x']}
        rsp = C.response_file(desc, entry, ['s.cs'], 'o.dll', [('R', '/r.dll', 'player'), ('F', None, 'facade')], ['g.dll'], ['/y'])
        lines = rsp.splitlines()
        self.assertIn('-define:B', lines); self.assertIn('-define:C', lines); self.assertNotIn('-define:A', lines)
        self.assertIn('-r:"/r.dll"', lines); self.assertIn('-analyzer:"g.dll"', lines)
        self.assertIn('/x', lines); self.assertIn('/y', lines); self.assertEqual(lines[-1], '"s.cs"')
        self.assertNotIn('-noconfig', lines)   # only valid on the command line

    def test_description_is_complete(self):
        d = C.load_description()
        self.assertEqual(d['order'][-2:], ['Assembly-CSharp', 'PortTest.Game'])
        self.assertEqual(len(d['order']), 24)
        for a in d['assemblies']:
            self.assertTrue(a['references'])
            for r in a['references']:
                self.assertNotIn('/', r)   # names only, no paths
        self.assertEqual(d['by_name']['PortTest.Game']['dir'], 'Assets/PortTest/Game')


class ConvertTests(TempDir):
    def test_normalize_paths(self):
        run = os.path.join(self.t, 'runs', 'g00')
        win = run.replace('/', '\\')
        write(os.path.join(self.t, 'src', 'a.cs'), f'// in assembly "{win}\\assemblies\\X.dll"\n// {run.replace(os.sep, "/")}/y\n')
        n = convert.normalize_paths(os.path.join(self.t, 'src'), run)
        text = open(os.path.join(self.t, 'src', 'a.cs'), encoding='utf-8').read()
        self.assertGreaterEqual(n, 2)
        self.assertNotIn(self.t.replace('/', '\\'), text)
        self.assertIn('<rewind-out>\\assemblies\\X.dll', text)

    def test_verify_refuses_other_apk(self):
        apk = os.path.join(self.t, 'x.apk')
        write(apk, b'not the game', 'wb')
        c = types.SimpleNamespace(apk=apk)
        with self.assertRaises(SystemExit) as e:
            convert.verify_run(c)
        self.assertIn('not the supported build', str(e.exception))

    def recover_ctx(self, verify='v200599'):
        """a context whose recover stage is a fake: each run writes the next of self.trees into <work>/recover"""
        work = os.path.join(self.t, 'work')
        stages = {'verify': {'build': verify}}
        c = types.SimpleNamespace(p=lambda *parts: os.path.join(work, *parts),
                                  m=types.SimpleNamespace(stage=lambda s: stages.get(s)))
        self.runs = 0

        def once(_c):
            text = self.trees[min(self.runs, len(self.trees) - 1)]
            self.runs += 1
            write(c.p('recover', 'src', 'Game', 'A.cs'), text)
            write(c.p('recover', 'assemblies', 'Game.dll'), 'dll')
            write(c.p('recover', 'stubs', 'Stub.dll'), 'stub')
            write(c.p('recover', 'runs', 'g00.log'), f'run {self.runs}')
            write(c.p('recover', 'runs', 'g00' + convert.UNEMITTED), f'not emitted\tA::M{self.runs}\twhy\n')
            return {'rewind': 'x', 'output': convert.recover_out(c)}
        return c, stages, once

    def test_recover_is_checked_against_the_reference(self):
        from unittest import mock
        self.trees = ['class A {}']
        c, stages, once = self.recover_ctx()
        ref = once(c)['output']
        game = dict(convert.SUPPORTED['game'], recover_output=ref)
        with mock.patch.dict(convert.SUPPORTED, {'game': game}), mock.patch.object(convert, 'recover_once', once), \
                mock.patch.object(convert, 'log', lambda *a: None):
            # the reference at once: one run, nothing listed
            self.runs = 0
            rec = convert.recover_run(c)
            self.assertEqual((self.runs, rec['reference'], rec.get('first_output')), (1, 'same', None))
            self.assertFalse(os.path.exists(c.p('recover', 'files.tsv')))
            self.assertFalse(convert.recover_again(c, rec))
            # another result first, the reference on the second run
            self.trees, self.runs = ['class A { int extra; }', 'class A {}'], 0
            rec = convert.recover_run(c)
            self.assertEqual((self.runs, rec['reference'], rec['output']), (2, 'same', ref))
            self.assertNotEqual(rec['first_output'], ref)
            self.assertEqual(open(c.p('recover', 'runs', 'g00.first.log')).read(), 'run 1')
            self.assertEqual(open(c.p('recover', 'runs', 'g00.first.unemitted.tsv')).read(), 'not emitted\tA::M1\twhy\n')
            self.assertFalse(os.path.exists(c.p('recover', 'files.tsv')))
            # another result twice: the conversion goes on, the files are listed (names, sizes, hashes), and a failed
            # repair says so
            self.trees, self.runs = ['class A { int extra; }'], 0
            rec = convert.recover_run(c)
            self.assertEqual((self.runs, rec['reference']), (2, 'differs'))
            rows = open(c.p('recover', 'files.tsv'), encoding='utf-8').read().splitlines()
            self.assertEqual(rows[0], 'path\tbytes\tsha256')
            self.assertEqual([r.split('\t')[0] for r in rows[1:]], ['src/Game/A.cs', 'assemblies/Game.dll', 'stubs/Stub.dll'])
            self.assertNotIn('extra', '\n'.join(rows))
            self.assertEqual(convert.recover_differs_note(c), '')
            stages['recover'] = rec
            self.assertIn(convert.RECOVER_DIFFERS, convert.recover_differs_note(c))
            self.assertFalse(convert.recover_again(c, rec), 'a second run was made: the next setup does not make a third')
            # a record from before the check (no 'reference') that is not the reference: run again once
            self.assertTrue(convert.recover_again(c, {'output': rec['output']}))
            self.assertFalse(convert.recover_again(c, {'output': ref}))
            # another build (the check bypassed by the player), or no reference pinned: no check
            stages['verify'] = {'build': 'unsupported'}
            self.assertFalse(convert.recover_again(c, {'output': 'other'}))
            self.runs = 0
            self.assertNotIn('reference', convert.recover_run(c))
            self.assertEqual(self.runs, 1)
        stages['verify'] = {'build': 'v200599'}
        with mock.patch.dict(convert.SUPPORTED, {'game': {k: v for k, v in game.items() if k != 'recover_output'}}):
            self.assertFalse(convert.recover_again(c, {'output': 'other'}))

    def test_recover_keeps_the_methods_left_as_stubs(self):
        out = os.path.join(self.t, 'runs', 'g00')
        self.assertEqual(convert.keep_unemitted(out), 0)            # no report: nothing written
        self.assertFalse(os.path.exists(out + convert.UNEMITTED))
        write(os.path.join(out, 'recovery-report.tsv'),
              'gaps\tA::B\tlift: not modelled\n'
              'generic, gaps\tA`1::C\ta reference used as a number\n'
              'not emitted\tA/<D>d__1::MoveNext\ttry regions could not be laid out\r\n'
              'generic, not emitted\tA`1::E\twhy\n')
        self.assertEqual(convert.keep_unemitted(out), 2)
        self.assertEqual(open(out + convert.UNEMITTED, encoding='utf-8').read(),
                         'not emitted\tA/<D>d__1::MoveNext\ttry regions could not be laid out\n'
                         'generic, not emitted\tA`1::E\twhy\n')

    def test_supported_pins(self):
        self.assertEqual(len(convert.SUPPORTED['game']['recover_output']), 64)
        s = convert.SUPPORTED
        self.assertEqual(len(s['game']['apk_sha256']), 64)
        self.assertEqual(len(s['patch']['guided_order']), 16)
        self.assertNotIn('BrewedInk.MarkdownSupport.Markdig', s['patch']['guided_order'])
        groups = [a for g in s['rewind']['groups'] for a in g]
        self.assertEqual(len(groups), len(set(groups)))
        self.assertEqual(set(groups), set(C.load_description()['order']) - {'PortTest.Game'})

    def test_stage_order(self):
        self.assertEqual(convert.STAGES, ['verify', 'unpack', 'recover', 'sanitize', 'derive', 'patch', 'compile', 'ilpp', 'stubs',
                                          'content', 'textures', 'assemble'])
        for s in convert.STAGES:
            self.assertIn(s, convert.FUNCS)

    def test_vendor_managed_dir(self):
        player, vendor = os.path.join(self.t, 'Managed'), os.path.join(self.t, 'vendor')
        os.makedirs(player)
        c = types.SimpleNamespace(a=types.SimpleNamespace(vendor=None), need=lambda k, w: player, player_info=lambda: {'vendor': 'strip'})
        with self.assertRaises(SystemExit) as e:
            convert.vendor_managed_dir(c)
        self.assertIn('FMOD is required', str(e.exception))
        for n in convert.VENDOR_MANAGED:
            write(os.path.join(vendor, n + '.dll'), 'x')
        c.a.vendor = vendor
        self.assertEqual(convert.vendor_managed_dir(c), os.path.abspath(vendor))
        for n in convert.VENDOR_MANAGED:
            write(os.path.join(player, n + '.dll'), 'x')
        self.assertIsNone(convert.vendor_managed_dir(c))   # the player's own copy wins

    def test_ilpp_processors_exclude_burst_by_default(self):
        c = types.SimpleNamespace(a=types.SimpleNamespace(ilpp_burst='off'))
        self.assertNotIn('Unity.Burst.CodeGen', convert.ilpp_codegen(c))
        c.a.ilpp_burst = 'fallback'
        self.assertIn('Unity.Burst.CodeGen', convert.ilpp_codegen(c))


class UgateShimTests(unittest.TestCase):
    def test_guided_order(self):
        from recomplib import ugate_shim
        self.assertEqual(len(ugate_shim.ORDER), 16)
        self.assertEqual(ugate_shim.THIRD_PARTY[-1], 'Sirenix.Serialization')
        self.assertEqual(ugate_shim.ORDER[-1], 'Assembly-CSharp')


class PatchRunTests(TempDir):
    def test_shim_is_installed_and_bee_check_answered(self):
        port = os.path.join(self.t, 'port')
        write(os.path.join(port, 'gamever.py'), 'VERSION = "v0"\nLIBIL2CPP = "x"\nMETADATA = "y"\nREWIND_OUT = "z"\nGAME_BIN = "w"\n')
        patch = os.path.join(port, 'patches', '001_probe.py')
        write(patch, 'import os, sys, json\nROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))\n'
                     'sys.path.insert(0, os.path.join(ROOT, "_analysis", "compile_gate"))\nimport ugate, gamever\n'
                     'print(json.dumps([os.path.isdir(os.path.join(ROOT, "unity", "PortT3", "Library", "Bee")), len(ugate.ORDER), gamever.LIBIL2CPP]))\n')
        env = dict(os.environ, RECOMP_UGATE='shim', RECOMP_LIBIL2CPP=os.path.join(self.t, 'lib.so'), PYTHONDONTWRITEBYTECODE='1')
        r = subprocess.run([sys.executable, os.path.join(RECOMP, 'recomplib', 'patchrun.py'), patch], env=env,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        bee, n, lib = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertTrue(bee)
        self.assertEqual(n, 16)
        self.assertEqual(lib, os.path.join(self.t, 'lib.so'))


class ProcmonTests(unittest.TestCase):
    def test_run_measures_a_child(self):
        r = procmon.run([sys.executable, '-c', 'x = bytearray(50 * 2**20); print(len(x))'], min_free_gb=0)
        self.assertEqual(r['rc'], 0)
        self.assertFalse(r['killed'])
        if sys.platform == 'win32':
            self.assertGreater(r['peak_private'], 40 * 2**20)

    def test_machine_memory(self):
        total, free = procmon.machine_memory()
        if sys.platform == 'win32':
            self.assertGreater(total, free)
            self.assertGreater(free, 0)


class BootstrapTests(TempDir):
    def test_safe_join_rejects_escape(self):
        with self.assertRaises(SystemExit):
            bootstrap.safe_join(self.t, '../evil.txt')
        self.assertTrue(bootstrap.safe_join(self.t, 'ok/x.txt').startswith(self.t))

    def test_extract_tgz_strips_package_folder(self):
        tgz = os.path.join(self.t, 'p.tgz')
        with tarfile.open(tgz, 'w:gz') as t:
            data = b'hello'
            ti = tarfile.TarInfo('package/Sub/a.dll'); ti.size = len(data)
            t.addfile(ti, io.BytesIO(data))
        bootstrap.extract(tgz, 'tgz', os.path.join(self.t, 'out'), 'package/')
        self.assertEqual(open(os.path.join(self.t, 'out', 'Sub', 'a.dll'), 'rb').read(), b'hello')

    def test_extract_nupkg_skips_package_metadata(self):
        nupkg = os.path.join(self.t, 'p.nupkg')
        with zipfile.ZipFile(nupkg, 'w') as z:
            z.writestr('tasks/netcore/bincore/csc.dll', 'x')
            z.writestr('_rels/.rels', 'x')
            z.writestr('[Content_Types].xml', 'x')
        bootstrap.extract(nupkg, 'nupkg', os.path.join(self.t, 'out'))
        self.assertEqual(sorted(os.listdir(os.path.join(self.t, 'out'))), ['tasks'])

    def test_install_local_folder_checks_the_pin(self):
        src = os.path.join(self.t, 'src')
        write(os.path.join(src, 'Gen', 'a.dll'), 'gen')
        write(os.path.join(src, 'Other', 'big.bin'), 'not needed')
        digest, _ = pins.parts_digest(src, [['Gen', ['.dll']]])
        pin = {'version': '1.0', 'kind': 'tgz', 'sha256': None, 'folder': {'parts': [['Gen', ['.dll']]], 'digest': digest}}
        cache = os.path.join(self.t, 'cache')
        self.assertIsNone(bootstrap.install_local(cache, 'com.unity.x', pin, src, lambda m: None))
        dest = bootstrap.dest_of(cache, 'com.unity.x')
        self.assertTrue(os.path.exists(os.path.join(dest, 'Gen', 'a.dll')))
        self.assertFalse(os.path.exists(os.path.join(dest, 'Other')))   # only the pinned parts are copied
        self.assertIsNotNone(bootstrap.check_installed(cache, 'com.unity.x', pin))
        write(os.path.join(dest, 'Gen', 'a.dll'), 'tampered')
        self.assertIsNone(bootstrap.check_installed(cache, 'com.unity.x', pin))
        pin['folder']['digest'] = '0' * 64
        self.assertIn('does not match', bootstrap.install_local(cache, 'com.unity.y', pin, src, lambda m: None))

    def test_unpinned_archive_and_download_refused(self):
        arc = os.path.join(self.t, 'a.nupkg')
        with zipfile.ZipFile(arc, 'w') as z:
            z.writestr('x', 'y')
        pin = {'version': '1', 'kind': 'nupkg', 'sha256': None, 'url': 'https://example.invalid/a.nupkg'}
        self.assertIn('no archive hash is pinned', bootstrap.install_local(self.t, 'roslyn', pin, arc, lambda m: None))
        self.assertIn('not downloaded', bootstrap.download(self.t, 'roslyn', pin, lambda m: None))

    def test_pins_file(self):
        for name, pin in bootstrap.PINS.items():
            self.assertIn('version', pin)
            self.assertTrue(pin['url'].startswith('https://'))
            if pin.get('sha256'):
                self.assertEqual(len(pin['sha256']), 64)


class DeriveTests(TempDir):
    def test_parse_rsp(self):
        sys.path.insert(0, os.path.join(RECOMP, 'dev'))
        import derive_assemblies as D
        rsp = os.path.join(self.t, 'A.rsp')
        write(rsp, '-target:library\n-out:"x/A.dll"\n-define:X\n-r:"' + 'C:' + '/somewhere/UnityEngine.CoreModule.dll"\n'
                   '-r:"Library/Bee/artifacts/1/B.ref.dll"\n-r:"p/nunit.framework.dll"\n'
                   '-analyzer:"E/Tools/BuildPipeline/Unity.SourceGenerators/Unity.SourceGenerators.dll"\n'
                   '-langversion:9.0\n"Assets/Recovered/A/x.cs"\n')
        refs, defines, options, gens = D.parse(rsp)
        self.assertEqual(refs, ['UnityEngine.CoreModule', 'B'])
        self.assertEqual(defines, ['X'])
        self.assertEqual(options, ['-langversion:9.0'])
        self.assertEqual(gens, ['unity'])


class MakeDiffTests(TempDir):
    def test_keeps_line_endings(self):
        a = os.path.join(self.t, 'a.py'); b = os.path.join(self.t, 'b.py')
        write(a, b'x = 1\r\ny = 2\r\n', 'wb'); write(b, b'x = 1\r\ny = 3\r\n', 'wb')
        r = subprocess.run([sys.executable, os.path.join(RECOMP, 'dev', 'make_diff.py'), a, b], capture_output=True, cwd=self.t)
        self.assertIn(b'-y = 2\r\n+y = 3\r\n', r.stdout)


if __name__ == '__main__':
    unittest.main()
