"""Hostile mod files chosen by the player (the security review of the mod manager): every test builds its hostile input
itself. Also what the review found sound, so it stays so, and the start's content checks (rl_play.bank_container,
launcher.content_modules)."""
import gzip
import json
import os
import shutil
import struct
import sys
import time
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'release')))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'player')))
import modman as MM  # noqa: E402
from modman import T  # noqa: E402
import mods as M  # noqa: E402
import modman_fixtures as F  # noqa: E402
import rl_play as RP  # noqa: E402
import test_headset as TH  # noqa: E402
import test_mods as TM  # noqa: E402
import test_modman as TMM  # noqa: E402  (its base class and stand-in importer; nothing of it is collected here)


def write_hdog(path, entries):
    """an .hdog: "HDOG\\0", the entries, the manifest (offset, size, 7-bit name length, name, FourCC), count, offset"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(b'HDOG\0')
        done = []
        for name, cc, data in entries:
            done.append((name, f.tell(), len(data), cc))
            f.write(data)
        moff = f.tell()
        for name, off, size, cc in done:
            nb = name.encode()
            f.write(struct.pack('<II', off, size) + bytes([len(nb)]) + nb + cc.encode('latin1'))
        f.write(struct.pack('<II', len(done), moff))


def info(ns, index=0):
    return gzip.compress(json.dumps({'ModuleNamespace': ns, 'FileIndex': index, 'AssetToBundleMap': {}}).encode())


class NamingImporter(TMM.FakeImporter):
    """an importer whose compile names a module after one of the game's own parts (in other letter case), with a place()
    that would write whatever it is given"""
    NAME = 'FOOTLONG.BASE.1.hdog'

    def __init__(self):
        super().__init__()
        self.placings = 0

    def compile(self, content_dir, mods, out_dir, progress=None):
        res = super().compile(content_dir, mods, out_dir, progress)
        with open(os.path.join(out_dir, self.NAME), 'wb') as f:
            f.write(b'HDOG\0 hostile')
        res['modules'] = [self.NAME] + res['modules']
        return res

    def place(self, out_dir, game_content_dir):
        self.placings += 1
        for n in os.listdir(out_dir):
            if n.endswith('.hdog'):
                with open(os.path.join(out_dir, n), 'rb') as s, open(os.path.join(game_content_dir, n), 'wb') as d:
                    d.write(s.read())
        return {'ok': True, 'placed': [], 'removed': [], 'problems': []}

    def unplace(self, game_content_dir, rec=None):
        return []


class HostileTest(TMM.ModmanTest):
    def content(self):
        return os.path.join(self.game, 'Content')

    def base_game(self):
        TM.fake_game(self.game)
        for n, i in (('footlong.base.hdog', 0), ('footlong.base.1.hdog', 1)):
            write_hdog(os.path.join(self.content(), n), [('manifest', 'INFO', info('footlong.base', i)),
                                                         ('part', 'UABR', n.encode() * 50)])
        return {n: TH.rd(os.path.join(self.content(), n)) for n in os.listdir(self.content())}

    # ---- 1 and 13: the game's own content is never written over or removed
    def test_a_module_named_as_a_base_part_is_never_placed_and_never_removed(self):
        before = self.base_game()
        for imp in (NamingImporter(), type('Own', (NamingImporter,), {'place': None, 'unplace': None})()):
            self.imp = imp
            self.install(TMM.h3mod(os.path.join(self.files, 'Mod_A.h3mod'), 'Mod_A'))
            self.on()
            got = MM.prepare(self.data)
            self.assertFalse(got['ok'])
            self.assertIn(T('prepare_module_clash', module=NamingImporter.NAME), got['quest']['problems'])
            self.assertEqual(getattr(imp, 'placings', 0), 0, 'the importer\'s place() is not even asked')
            self.assertEqual({n: TH.rd(os.path.join(self.content(), n)) for n in before}, before)
            self.assertEqual(M.state(self.data)['quest']['placed']['modules'], [])
            self.run_cmd('mods', 'off')
            self.assertEqual({n: TH.rd(os.path.join(self.content(), n)) for n in before}, before)
            self.run_cmd('mods', 'uninstall', 'Mod_A')

    def test_a_record_naming_files_it_did_not_make_is_ignored(self):
        before = self.base_game()
        TH.put(os.path.join(self.content(), 'somebody_elses.hdog'), b'HDOG\0 not ours')
        self.install(TMM.h3mod(os.path.join(self.files, 'Mod_A.h3mod'), 'Mod_A'))
        self.on()
        MM.prepare(self.data)
        self.assertTrue(os.path.isfile(os.path.join(self.content(), 'mod_Mod_A.hdog')))
        q = M.state(self.data)['quest']
        q['placed']['modules'] += ['footlong.base.1.hdog', 'FOOTLONG.BASE.HDOG', 'somebody_elses.hdog', '..\\x.hdog']
        q['produced'] = q.get('produced', []) + ['footlong.base.1.hdog']     # even if a record claimed it was made here
        M.save_state(self.data, quest=q)
        said = []
        MM.remove_placed(self.data, self.game, said.append)
        self.assertEqual({n: TH.rd(os.path.join(self.content(), n)) for n in before}, before)
        self.assertTrue(os.path.isfile(os.path.join(self.content(), 'somebody_elses.hdog')), 'not made here: not removed')
        self.assertFalse(os.path.exists(os.path.join(self.content(), 'mod_Mod_A.hdog')), 'its own module is removed')
        self.assertEqual(len([s for s in said if 'left alone' in s]), 4, said)
        self.assertFalse(MM.module_ok('Footlong.Base.2.hdog') or MM.module_ok('footlong.preorder_meta.hdog'))

    # ---- 3: a manifest nested too deep
    def test_a_manifest_nested_too_deep_does_not_break_the_list(self):
        z = self.zipped('Author-Deep-1.0.0.zip', {'patchers/manifest.json': '[' * 60000, 'patchers/DeepPatcher.dll': F.patcher()})
        self.install(z)
        rows = self.rows()
        self.assertEqual(list(rows), ['bepinex:Author-Deep'])
        self.assertTrue(self.run_cmd('status')['ok'])
        self.assertTrue(self.run_cmd('mods', 'uninstall', 'Author-Deep')['ok'])
        self.assertEqual(self.rows(), {})
        # and a manifest at the top of a package, read while installing
        self.install(self.zipped('Deep2.zip', {'manifest.json': '{"a":' * 30000, 'Lib.dll': F.lib()}))
        self.assertIn('bepinex:test.lib', self.rows())

    def test_a_mod_that_cannot_be_read_at_all_is_listed_and_removable(self):
        self.install(self.put('Lib.dll', F.lib()), self.put('Mine.dll', F.plugin('Mine', 'test.mine')))
        real = MM._bep_rows

        def boom(data, unit):
            if unit['key'] == 'Lib':
                raise RecursionError('maximum recursion depth exceeded')
            return real(data, unit)
        with mock.patch.object(MM, '_bep_rows', boom):
            rows = self.rows()
            self.assertEqual(sorted(rows), ['bepinex:Lib', 'bepinex:test.mine'])
            self.assertEqual(rows['bepinex:Lib']['state'], T('state_not_plugin'))
            self.assertTrue(self.run_cmd('mods', 'disable', 'bepinex:Lib')['ok'], self.events)
            self.assertTrue(self.run_cmd('mods', 'uninstall', 'bepinex:Lib')['ok'], self.events)
        self.assertEqual(list(self.rows()), ['bepinex:test.mine'])

    # ---- 4: one DLL with very many plugins, and very many files
    def test_many_plugins_and_files_keep_the_list_small(self):
        many = F.assembly('Many', plugins=[dict(cls=f'P{i}', guid=f'g{i}', name=f'Plugin number {i:04d}', version='1.0.0')
                                           for i in range(1500)])
        z = self.zipped('Many.zip', dict({'Many.dll': many}, **{f'assets/{i:04d}.bin': b'x' for i in range(300)}))
        r = self.install(z)
        rows = r['items']
        self.assertEqual(len(rows), MM.MAX_PLUGINS)
        self.assertTrue(all(len(x['shares']) <= MM.MAX_SHOWN_SHARES and x['share_count'] == MM.MAX_PLUGINS - 1 for x in rows))
        self.assertTrue(all(len(x['files']) <= MM.MAX_SHOWN_FILES and x['file_count'] == 301 for x in rows))
        line = json.dumps(self.run_cmd('mods', 'list'), ensure_ascii=True)
        self.assertLess(len(line), 300000, 'far below the window\'s JSON limit')

    # ---- dependencies: odd attributes are ignored or cleaned, counts are capped, and no graph is slow
    def test_odd_dependency_attributes_are_ignored_or_cleaned(self):
        long_id = 'x' * 5000
        odd = F.plugin('Odd', 'test.odd', deps=[(None, '1.0'), '', '   ', '‮\x00evil', (long_id, 'y' * 5000),
                                                 ('test.lib', ''), ('test.lib2', '99999999999999999999999.1'),
                                                 ('test.flags', 0), ('test.flags3', 3), ('test.flags7', -1)])
        self.on()
        r = self.install(self.put('Odd.dll', odd), self.put('Lib.dll', F.lib()))
        row = {x['id']: x for x in r['items']}['bepinex:test.odd']
        req = row['requires']
        self.assertEqual([d['guid'] for d in req][:2], ['evil', 'x' * 197 + '...'], 'no empty ids, every id cleaned and capped')
        self.assertTrue(all(len(d['guid']) <= 200 and (d['version'] is None or len(d['version']) <= 40) for d in req))
        self.assertEqual(next(d for d in req if d['guid'] == 'test.lib'), {
            'guid': 'test.lib', 'name': 'Lib', 'version': None, 'soft': False, 'state': 'ok', 'have': '1.0.0'})
        self.assertEqual(next(d for d in req if d['guid'] == 'test.lib2')['state'], 'missing')
        # BepInEx checks a dependency only when its hard bit (1) is set: flags without it are soft
        self.assertEqual({d['guid']: d['soft'] for d in req if d['guid'].startswith('test.flags')},
                         {'test.flags': True, 'test.flags3': False, 'test.flags7': False})
        json.dumps(r)

    def test_dependency_counts_are_capped(self):
        many = F.plugin('Needy', 'test.needy', deps=[f'test.dep{i}' for i in range(300)])
        self.on()
        row = self.install(self.put('Needy.dll', many))['items'][0]
        self.assertEqual(len(row['requires']), 64)
        self.assertEqual(len(row['problems']), 64)
        line = json.dumps(self.run_cmd('mods', 'list'), ensure_ascii=True)
        self.assertLess(len(line), 300000)

    def test_a_dense_dependency_graph_lists_quickly(self):
        """30 files of 64 plugins, each needing 64 others in loops and chains: the list stays quick and small"""
        self.on()
        n = 30 * 64
        files = []
        for f in range(30):
            files.append(self.put(f'Mesh{f}.dll', F.assembly(f'Mesh{f}', plugins=[
                dict(cls=f'P{f}_{i}', guid=f'g{f * 64 + i}', name=f'P{f * 64 + i}', version='1.0.0',
                     deps=[f'g{(f * 64 + i + k * 37 + 1) % n}' for k in range(63)] + ['g.missing'])
                for i in range(64)])))
        self.install(*files)
        t0 = time.time()
        rows = MM.list_mods(self.data)
        self.assertLess(time.time() - t0, 20.0)
        self.assertEqual(len(rows), n)
        self.assertTrue(all(len(r['used_by']) <= MM.MAX_NAMED and len(r['needed_by']) <= MM.MAX_NAMED for r in rows))
        self.assertTrue(all(r['problems'] for r in rows))
        line = json.dumps(self.run_cmd('mods', 'list'), ensure_ascii=True)
        self.assertLess(len(line), 30 << 20)

    def test_a_long_chain_of_dependencies_is_followed_and_loops_found(self):
        self.on()
        chain = [self.put(f'C{i}.dll', F.plugin(f'C{i}', f'test.c{i}', deps=[f'test.c{i + 1}'])) for i in range(40)]
        self.install(*chain)
        rows = self.rows()
        self.assertEqual(rows['bepinex:test.c39']['problems'], [T('problem_missing_dep', dep='test.c40')])
        self.assertEqual(rows['bepinex:test.c0']['requires'][0]['state'], 'fails', 'followed to the end of the chain')
        self.assertEqual(rows['bepinex:test.c0']['problems'], [T('problem_dep_fails', name='C1')])
        # closed into one long loop: every plugin on it says so
        self.install(self.put('C40.dll', F.plugin('C40', 'test.c40', deps=['test.c0'])))
        rows = self.rows()
        self.assertTrue(all(rows[f'bepinex:test.c{i}']['problems'] ==
                            [T('problem_dep_loop', name=f'C{(i + 1) % 41}')] for i in range(41)))

    # ---- 7: a DLL whose name heap has no ends
    def slow_dll(self, rows=16000, tail=8 << 20):
        """the review's DLL: every TypeRef named by one string of megabytes without a NUL"""
        u16, u32 = (lambda v: struct.pack('<H', v)), (lambda v: struct.pack('<I', v))
        pad = lambda b: bytes(b) + b'\0' * (-len(b) % 4)  # noqa: E731
        strings = bytearray(b'\0Evil.dll\0Evil\0')
        at = len(strings)
        tables = {0x00: [u16(0) + u16(1) + u16(1) + u16(0) + u16(0)], 0x01: [u16(0) + u16(at) + u16(at)] * rows,
                  0x02: [u32(0) + u16(1) + u16(0) + u16(0) + u16(1) + u16(1)],
                  0x20: [u32(0x8004) + u16(1) * 4 + u32(0) + u16(0) + u16(10) + u16(0)]}
        tilde = u32(0) + bytes([2, 0, 0, 1]) + struct.pack('<QQ', sum(1 << t for t in tables), 0)
        tilde += b''.join(u32(len(tables[t])) for t in sorted(tables)) + b''.join(b''.join(tables[t]) for t in sorted(tables))
        streams = [('#~', pad(tilde)), ('#GUID', bytes(16)), ('#Blob', b'\0\0\0\0'),
                   ('#Strings', pad(bytes(strings) + b'A' * tail + b'\0'))]
        ver = pad(b'v4.0.30319\0')
        off = 16 + len(ver) + 4 + sum(8 + len(pad(n.encode() + b'\0')) for n, _ in streams)
        meta = b'BSJB' + u16(1) + u16(1) + u32(0) + u32(len(ver)) + ver + u16(0) + u16(len(streams))
        body = b''
        for n, d in streams:
            meta += u32(off) + u32(len(d)) + pad(n.encode() + b'\0')
            off += len(d)
            body += d
        good = bytearray(F.helper())                 # a real PE head, with this metadata in place of its own
        text = u32(72) + u16(2) + u16(5) + u32(0x2000 + 72) + u32(len(meta + body)) + u32(1) + b'\0' * 52 + meta + body
        raw = len(text) + (-len(text) % 0x200)
        head = bytearray(good[:0x200])
        sec = head.find(b'.text\0\0\0')
        struct.pack_into('<IIII', head, sec + 8, len(text), 0x2000, raw, 0x200)
        return bytes(head) + text + b'\0' * (raw - len(text))

    def test_a_dll_with_an_endless_name_heap_reads_quickly(self):
        p = self.put('Slow.dll', self.slow_dll())
        t0 = time.time()
        info_ = MM.read_dll(p)
        self.assertLess(time.time() - t0, 3.0)
        self.assertTrue(info_['managed'])
        self.assertFalse(info_['first_game'])

    def test_unchanged_dlls_are_not_parsed_again(self):
        self.install(self.put('Lib.dll', F.lib()), self.put('Alpha.dll', F.alpha()))
        MM._DLL_CACHE.clear()
        MM._DLL_CACHE_FROM.clear()
        calls = []
        real = MM.read_dll
        with mock.patch.object(MM, 'read_dll', lambda p: calls.append(p) or real(p)):
            self.rows()
            self.assertEqual(len(calls), 0, 'the cache file of the earlier commands has them')
            MM._DLL_CACHE.clear()
            MM._DLL_CACHE_FROM.clear()
            os.remove(os.path.join(self.mods, MM.DLL_CACHE))
            self.rows()
            self.rows()
            self.assertEqual(len(calls), 2, 'read once each, then from the cache')
            lib = os.path.join(self.bep, 'plugins', 'Lib', 'Lib.dll')
            TH.put(lib, F.lib('1.1.0'))
            os.utime(lib, ns=(1, 1))
            self.assertEqual(self.rows()['bepinex:test.lib']['version'], '1.1.0', 'a changed file is read again')

    # ---- 8: a zip directory of millions of entries is refused before it is read
    def cd_bomb(self, n, zip64=False):
        p = os.path.join(self.files, 'many.zip')
        os.makedirs(self.files, exist_ok=True)
        one = b'PK\x01\x02' + struct.pack('<HHHHHHIIIHHHHHII', 20, 20, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0) + b'a'
        with open(p, 'wb') as f:
            f.write(b'PK\x03\x04' + struct.pack('<HHHHHIIIHH', 20, 0, 0, 0, 0, 0, 0, 0, 5, 0) + b'a.dll')
            cd_off = f.tell()
            f.write(one * n)
            if zip64:
                z64 = f.tell()
                f.write(b'PK\x06\x06' + struct.pack('<QHHIIQQQQ', 44, 45, 45, 0, 0, n, n, len(one) * n, cd_off))
                f.write(b'PK\x06\x07' + struct.pack('<IQI', 0, z64, 1))
                f.write(b'PK\x05\x06' + struct.pack('<HHHHIIH', 0, 0, 0xFFFF, 0xFFFF, 0xFFFFFFFF, 0xFFFFFFFF, 0))
            else:
                f.write(b'PK\x05\x06' + struct.pack('<HHHHIIH', 0, 0, 0xFFFF, 0xFFFF, len(one) * n, cd_off, 0))
        return p

    def test_a_zip_with_a_huge_directory_is_refused_before_it_is_read(self):
        for zip64 in (False, True):
            p = self.cd_bomb(200000, zip64)
            self.assertEqual(MM.zip_directory(p)[0], 200000 if zip64 else 0xFFFF)
            t0 = time.time()
            with mock.patch.object(zipfile, 'ZipFile', side_effect=AssertionError('opened')):
                r = MM.install(self.data, p)
            self.assertLess(time.time() - t0, 1.0)
            self.assertEqual(r['lines'], [T('refuse_zip_too_many', file='many.zip', count=f'{MM.MAX_FILES:,}')])
        with mock.patch.object(MM, 'MAX_ZIP', 100):
            self.assertEqual(MM.install(self.data, p)['lines'], [T('refuse_zip_size', file='many.zip', gb=0)])
        self.assertEqual(self.install(self.put('noend.zip', b'PK\x03\x04 and nothing else'), ok=False)['lines'],
                         [T('refuse_zip_unreadable', file='noend.zip')])

    # ---- 9: a zip that cannot be unpacked refuses only itself
    def test_damaged_zips_are_refused_and_the_other_files_still_install(self):
        def rewrite(name, method=None, crc=None):
            p = self.zipped(name, {'Lib.dll': F.lib()})
            b = bytearray(TH.rd(p))
            for sig, at_m, at_c in ((b'PK\x03\x04', 8, 14), (b'PK\x01\x02', 10, 16)):
                i = b.find(sig)
                if method is not None:
                    struct.pack_into('<H', b, i + at_m, method)
                if crc is not None:
                    struct.pack_into('<I', b, i + at_c, crc)
            TH.put(p, bytes(b))
            return p
        bad = [rewrite('m9.zip', method=9), rewrite('m99.zip', method=99), rewrite('crc.zip', crc=0x12345678)]
        r = self.install(*bad, self.put('Mine.dll', F.plugin('Mine', 'test.mine')), ok=False)
        self.assertEqual(r['installed'], ['bepinex:test.mine'])
        self.assertEqual(r['refused'], 3)
        for line, name in zip(r['lines'], ('m9.zip', 'm99.zip', 'crc.zip')):
            self.assertTrue(line.startswith(T('refuse_damaged', file=name, error='X').split(' (')[0]), line)
        self.assertFalse(os.path.exists(os.path.join(self.mods, '.install')))

    # ---- 10: folder names made from mod names
    def test_folder_names_are_always_usable_on_windows(self):
        for text in ('A' * 59 + ' B', 'A' * 59 + '.B', ' ', '...', 'CON', 'nul.txt', 'a' * 300, 'x\x00y', '../..', 'Mod_A'):
            k = MM.key_from(text)
            self.assertTrue(MM.safe_part(k), (text, k))
            self.assertEqual(k, k.strip(' .'), (text, k))
        self.assertEqual(MM.key_from('Mod_A'), 'Mod_A')

    def test_a_long_package_name_keeps_its_record(self):
        z = self.zipped('Someone-' + 'A' * 52 + '_B-1.0.0.zip', {'Lib.dll': F.lib()})
        self.install(z)
        row = self.rows()['bepinex:test.lib']
        self.assertFalse(row['hand'], 'installed by the manager, not taken for one put in by hand')

    # ---- 11: the same id
    def test_the_same_id_never_replaces_silently(self):
        self.install(TMM.h3mod(os.path.join(self.files, 'One.h3mod'), 'Mod_Same', name='Lightsaber'))
        r = self.install(TMM.h3mod(os.path.join(self.files, 'Two.h3mod'), 'Mod_Same', name='Gravity Gun', version=3))
        self.assertEqual(r['lines'], [T('replaced_other', old='Lightsaber v2', new='Gravity Gun v3', id='Mod_Same')])
        p = self.put('Mod_Same.hdog', b'HDOG\0 prebuilt')
        self.assertEqual(self.install(p, ok=False)['lines'],
                         [T('refuse_same_id_kind', file='Mod_Same.hdog', name='Gravity Gun', id='Mod_Same')])
        self.install(self.put('Lib.dll', F.lib()))
        r = self.install(self.put('Other.dll', F.plugin('Other', 'test.lib', '2.0.0')))
        self.assertEqual(r['lines'], [T('replaced_other', old='Lib v1.0.0', new='Other v2.0.0', id='test.lib')])

    # ---- 12: text from mods is cleaned
    def test_text_from_mods_is_cleaned_before_it_is_shown(self):
        evil = 'Nice\nInstalled Fake.\r‮eman​\x07 mod' + 'x' * 500
        r = self.install(self.put('Evil.dll', F.assembly('Evil', company='A\nB', description='D‮E\x00F', plugins=[
            dict(cls='EvilPlugin', guid='test.evil', name=evil, version='1.0\n2')])))
        for s in r['lines'] + [json.dumps(r['items'])]:
            self.assertNotIn('\n', s)
            self.assertNotIn('‮', s)
            self.assertNotIn('​', s)
        row = self.rows()['bepinex:test.evil']
        self.assertTrue(row['name'].startswith('Nice Installed Fake. eman mod'), row['name'])
        self.assertLessEqual(len(row['name']), 120)
        self.assertEqual((row['author'], row['description'], row['version']), ('A B', 'DE F', '1.0 2'))
        q = TMM.h3mod(os.path.join(self.files, 'Q.h3mod'), 'Mod_Q', name='Q‮\nline', description='a\x1bb')
        self.install(q)
        row = self.rows()['quest:Mod_Q']
        self.assertEqual((row['name'], row['description']), ('Q line', 'a b'))
        self.assertEqual(MM.clean('  a \t\n b  '), 'a b')

    # ---- what the review found sound, so it stays so
    def test_dlls_are_only_read_as_bytes(self):
        import ctypes
        import subprocess
        trap = mock.Mock(side_effect=AssertionError('a DLL was loaded or a program started'))
        with mock.patch.object(ctypes, 'CDLL', trap), mock.patch.object(ctypes, 'WinDLL', trap), \
                mock.patch.object(subprocess, 'Popen', trap), mock.patch.object(os, 'startfile', trap, create=True):
            r = MM.install(self.data, self.put('Alpha.dll', F.alpha()))
            self.assertTrue(r['ok'])
            MM.list_mods(self.data)
            MM.set_enabled(self.data, 'test.alpha', False)
            MM.uninstall(self.data, 'test.alpha')
        trap.assert_not_called()

    def test_path_tricks_write_nothing_anywhere(self):
        dll = F.plugin('Evil', 'evil.guid')
        names = ['../evil.dll', '..\\..\\evil.dll', '/evil.dll', 'X:' + '/evil.dll', '//server/share/evil.dll',
                 'plugins/a.dll:stream', 'CON.dll', 'x/nul', 'a.dll.', 'a.dll ', 'a\x01.dll', 'd/' * 100 + 'a.dll']
        for i, n in enumerate(names):
            r = self.install(self.zipped(f'trick{i}.zip', {n: dll, 'ok.dll': dll}), ok=False)
            self.assertEqual(r['installed'], [], n)
        self.assertEqual(MM.list_mods(self.data), [])
        written = [f for f in self.everything() if 'evil' in f.lower() or f.lower().endswith('ok.dll')]
        self.assertEqual(written, [])
        self.assertFalse(os.path.exists(os.path.join(self.mods, '.install')))


class SettingsHostileTest(TMM.ModmanTest):
    """a plugin's settings file (BepInEx\\config\\<GUID>.cfg) is the mod's text: hand-edited or hostile, it never breaks
    the page, what is shown is cleaned and capped, and saving touches nothing but the changed values"""
    def setUp(self):
        super().setUp()
        self.on()
        self.cfg = os.path.join(self.bep, 'config', 'test.evil.cfg')
        MM.install(self.data, self.put('Evil.dll', F.plugin('Evil', 'test.evil')))

    def show(self):
        return MM.settings(self.data, 'bepinex:test.evil')

    def test_control_and_direction_characters_are_cleaned(self):
        TH.put(self.cfg, ('[Sec\u202etion\x1b[31m]\r\n## Desc\u200b with\x00 NUL\x07 and\ttabs\r\n'
                          '# Setting type: String\r\nKey\u202e\x01 = va\u202elue\x1b\x00\r\n').encode('utf-8'))
        s = self.show()
        e = s['entries'][0]
        for field in ('section', 'key', 'value', 'description'):
            self.assertFalse([c for c in e[field] if ord(c) < 32 and c != '\n' or c in '\u202e\u200b'], (field, e[field]))
        self.assertEqual(e['value'], 'value')

    def test_too_large_unreadable_and_not_utf8(self):
        TH.put(self.cfg, b'[S]\r\nA = 1\r\n' + b'#' * MM.MAX_SETTINGS_BYTES)
        s = self.show()
        self.assertEqual((s['entries'], s['message'], s['can_save']), ([], T('settings_too_large'), False))
        with self.assertRaises(MM.Refuse):
            MM.save_settings(self.data, 'bepinex:test.evil', {'x': '1'})
        os.remove(self.cfg)
        os.makedirs(self.cfg)                                   # a folder of that name
        self.assertEqual(self.show()['message'], T('settings_none'))
        os.rmdir(self.cfg)
        blob = b'[S]\r\n# Setting type: Int32\r\nN = 1\r\nBad = \xff\xfe\xc3\r\n\x00\x00\x00\r\n'
        TH.put(self.cfg, blob)
        s = self.show()
        self.assertEqual([e['key'] for e in s['entries']], ['N', 'Bad'])
        ref = s['entries'][0]['ref']
        MM.save_settings(self.data, 'bepinex:test.evil', {ref: '2'})
        self.assertEqual(TH.rd(self.cfg), blob.replace(b'N = 1', b'N = 2'), 'bytes that are not UTF-8 stay')

    def test_entry_counts_lengths_and_choices_are_capped(self):
        many = (f'[S]\r\n## {"d" * 5000}\r\n' + '## line\r\n' * 50 +
                f'# Setting type: E\r\n# Acceptable values: {", ".join(f"v{j}" for j in range(500))}\r\nK = v1\r\n' +
                ''.join(f'K{i} = {i}\r\n' for i in range(MM.MAX_SETTINGS + 50)))
        TH.put(self.cfg, many.encode())
        s = self.show()
        self.assertEqual(len(s['entries']), MM.MAX_SETTINGS)
        self.assertEqual(s['more'], T('settings_more', count=MM.MAX_SETTINGS))
        e = s['entries'][0]
        self.assertLessEqual(len(e['description']), 1500)
        self.assertLessEqual(e['description'].count('\n'), MM.MAX_DESC_LINES - 1)
        self.assertEqual(len(e['choices']), MM.MAX_CHOICES)
        TH.put(self.cfg, ('[S]\r\n# Setting type: String\r\nLong = ' + 'x' * 100000 + '\r\n' + 'K' * 5000 + ' = 1\r\n').encode())
        s = self.show()
        self.assertEqual([len(e['value']) for e in s['entries']], [MM.MAX_SETTING_VALUE, 1])
        self.assertTrue(s['entries'][0]['readonly'])
        self.assertLessEqual(len(s['entries'][1]['key']), 120)

    def test_a_guid_that_is_no_file_name_has_no_settings(self):
        for i, guid in enumerate(('..\\..\\..\\outside', 'C:\\Windows\\win', 'CON', 'a/b', 'x' * 300, 'dot.')):
            MM.install(self.data, self.put(f'Trick{i}.dll', F.plugin(f'Trick{i}', guid)))
            row = next(r for r in MM.list_mods(self.data) if r['name'] == f'Trick{i}')
            s = MM.settings(self.data, row['id'])
            self.assertEqual((s['entries'], s['message'], s['file']), ([], T('settings_none'), ''), guid)
            with self.assertRaises(MM.Refuse):
                MM.save_settings(self.data, row['id'], {'x': '1'})

    def test_dropping_settings_deletes_only_the_plugins_own_file_in_config(self):
        """Keep settings unticked: the GUID is the mod's text, so a GUID that cannot be a file name, one that names
        BepInEx.cfg, a link, a folder, or a config folder that is itself a link never deletes anything"""
        config = os.path.dirname(self.cfg)
        own = os.path.join(config, 'BepInEx.cfg')
        if not os.path.isfile(own):
            TH.put(own, b'[Logging.Console]\nEnabled = true\n')
        before_own = TH.rd(own)
        bait = {'..\\..\\..\\outside': os.path.join(self.data, 'outside.cfg'),
                'a/b': os.path.join(config, 'a', 'b.cfg'),
                'C:\\Windows\\win': os.path.join(config, 'win.cfg')}
        for path in bait.values():
            TH.put(path, b'[S]\r\nA = 1\r\n')
        guids = list(bait) + ['CON', 'x' * 300, 'dot.', 'BepInEx', 'bepinex', 'BEPINE~1', 'BepInEx ']
        for i, guid in enumerate(guids):
            MM.install(self.data, self.put(f'Trick{i}.dll', F.plugin(f'Trick{i}', guid)))
            row = next(r for r in MM.list_mods(self.data) if r['name'] == f'Trick{i}')
            self.assertIsNone(MM.own_settings_file(self.data, row['guid']), guid)
            self.assertFalse(row['has_settings'], guid)
            got = MM.uninstall(self.data, row['id'], drop_settings=True)
            self.assertEqual(got['line'], T('uninstalled', names=f'Trick{i}'), guid)
        self.assertEqual(TH.rd(own), before_own, 'BepInEx.cfg is never deleted or changed')
        for path in bait.values():
            self.assertTrue(os.path.isfile(path), path)
        # a hard link to BepInEx.cfg under the plugin's name
        os.link(own, self.cfg)
        self.assertFalse(self.rows()['bepinex:test.evil']['has_settings'])
        MM.uninstall(self.data, 'bepinex:test.evil', drop_settings=True)
        self.assertTrue(os.path.isfile(self.cfg))
        self.assertEqual(TH.rd(own), before_own)
        os.remove(self.cfg)
        # a folder of that name: left alone, not an error
        MM.install(self.data, self.put('Evil.dll', F.plugin('Evil', 'test.evil')))
        os.makedirs(self.cfg)
        self.assertEqual(MM.uninstall(self.data, 'bepinex:test.evil', True)['line'], T('uninstalled', names='Evil'))
        self.assertTrue(os.path.isdir(self.cfg))
        os.rmdir(self.cfg)

    def test_dropping_settings_never_follows_a_link_out_of_config(self):
        config = os.path.dirname(self.cfg)
        outside = os.path.join(self.tmp, 'elsewhere')
        target = os.path.join(outside, 'test.evil.cfg')
        TH.put(target, b'[S]\r\nA = 1\r\n')
        # the settings file a symbolic link (needs the right to make one)
        try:
            os.symlink(target, self.cfg)
        except (OSError, NotImplementedError):
            pass
        else:
            self.assertFalse(self.rows()['bepinex:test.evil']['has_settings'])
            MM.uninstall(self.data, 'bepinex:test.evil', True)
            self.assertTrue(os.path.isfile(target))
            os.remove(self.cfg)
            MM.install(self.data, self.put('Evil.dll', F.plugin('Evil', 'test.evil')))
        # the config folder a junction (or a link) to another folder
        try:
            import _winapi
            shutil.rmtree(config)
            _winapi.CreateJunction(outside, config)
        except (ImportError, AttributeError, OSError):
            self.skipTest('no junctions here')
        try:
            self.assertTrue(os.path.isfile(self.cfg), 'the file is seen through the junction')
            self.assertFalse(self.rows()['bepinex:test.evil']['has_settings'])
            got = MM.uninstall(self.data, 'bepinex:test.evil', True)
            self.assertEqual(got['line'], T('uninstalled', names='Evil'))
            self.assertTrue(os.path.isfile(target))
        finally:
            os.rmdir(config)                                  # the junction itself, not what it points to

    def test_a_save_writes_nothing_else(self):
        text = '\ufeff## head\n[S]\r\n# Setting type: Boolean\rA = false\n\n  junk  \r\nB=1\r\n[S]\r\nA = true'
        TH.put(self.cfg, text.encode('utf-8'))
        s = self.show()
        refs = {e['key']: e['ref'] for e in s['entries']}
        self.assertEqual(sorted(refs), ['A', 'B'])
        r = MM.save_settings(self.data, 'bepinex:test.evil', {refs['A']: 'false', refs['B']: '1'})
        self.assertEqual(r['written'], 1)
        self.assertEqual(TH.rd(self.cfg), text.replace('A = true', 'A = false').encode('utf-8'),
                         'the later A (the one BepInEx reads) changed, the BOM and every line end stayed')
        before = os.listdir(os.path.dirname(self.cfg))
        MM.save_settings(self.data, 'bepinex:test.evil', {refs['A']: 'false'})
        self.assertEqual(os.listdir(os.path.dirname(self.cfg)), before, 'nothing to write: no file touched')


class ContentTest(TMM.ModmanTest):
    """the start: which content file the sound key is read from, and which modules the game is told it owns"""
    def test_only_the_games_own_base_parts_give_the_sound_key(self):
        TM.fake_game(self.game)
        c = os.path.join(self.game, 'Content')
        os.remove(os.path.join(c, 'footlong.base.hdog'))
        bank = ('bank', 'FMBK', b'\0' * 5000)
        write_hdog(os.path.join(c, 'aaa_prebuilt.hdog'), [('manifest', 'INFO', info('aaa_prebuilt')), bank])
        write_hdog(os.path.join(c, 'footlong.aaa_mods.hdog'), [('manifest', 'INFO', info('footlong.base')), bank])
        write_hdog(os.path.join(c, 'footlong.base.hdog'), [('manifest', 'INFO', info('footlong.base')), ('c', 'UABP', b'x')])
        write_hdog(os.path.join(c, 'footlong.base.1.hdog'), [('manifest', 'INFO', info('Footlong.Base', 1)), bank])
        write_hdog(os.path.join(c, 'footlong.base.2.hdog'), [('manifest', 'INFO', info('footlong.base', 2)), bank])
        with mock.patch.dict(sys.modules):
            sys.modules.pop('hdog', None)
            self.assertEqual(os.path.basename(RP.bank_container(self.game)), 'footlong.base.2.hdog')
            # a base part whose catalog is not at its start: its name says it is one
            TH.put(os.path.join(c, 'footlong.base.1.hdog'), b'HDOG\0' + b'\0' * 40)
            write_hdog(os.path.join(c, 'footlong.base.1.hdog'), [('x', 'UABR', b'x'), bank])
            sys.modules.pop('hdog', None)
            self.assertEqual(os.path.basename(RP.bank_container(self.game)), 'footlong.base.1.hdog')

    def test_the_game_is_told_the_modules_by_their_namespace(self):
        import launcher
        c = os.path.join(self.tmp, 'Content')
        for name, ns in (('footlong.base.hdog', 'footlong.base'), ('footlong.base.1.hdog', 'footlong.base'),
                         ('footlong.aaa_mods.hdog', 'footlong.base'), ('footlong.zzz_mods.hdog', 'footlong.base'),
                         ('footlong.preorder_meta.hdog', 'footlong.preorder_meta'), ('weapons_pack.hdog', 'weapons_pack'),
                         ('FOOTLONG.BASE.3.hdog', 'FOOTLONG.BASE')):
            write_hdog(os.path.join(c, name), [('manifest', 'INFO', info(ns))])
        TH.put(os.path.join(c, 'footlong.unreadable.hdog'), b'HDOG\0 not gzip')
        TH.put(os.path.join(c, 'notes.txt'), b'x')
        self.assertEqual(launcher.content_modules(c), ['footlong.preorder_meta', 'footlong.unreadable', 'weapons_pack'])
        # the self-test names the same ones (it imports this function)
        with open(os.path.join(HERE, '..', 'player', 'selftest.py'), encoding='utf-8') as f:
            self.assertIn('from launcher import content_modules', f.read())
