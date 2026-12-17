"""Hostile folders and backup files picked on the Saves page ("From a folder or file..."): headset.find_saves and the
found-json / place-found commands. Every test builds its hostile input itself, in a temporary folder, and checks that
nothing is written outside the private working folder, that the hostile entry is never made, and that the limits
hold (headset.FOUND_MAX_*). Model: test_modman_hostile.py."""
import gzip
import io
import json
import os
import shutil
import stat
import tarfile
import tempfile
import time
import unittest
import zipfile
from unittest import mock

import test_headset as TH
from test_headset import H, put, files_under
from test_saves_found import gz, make_slot

GOOD = 'files/SaveData/Profile0/footlong.base/PlayStats.json.gz'
SAVE = gz({'Version': 1, 'Data': {'PlaytimeSeconds': 60}})


def tar_with(path, entries, mode='w', fmt=tarfile.PAX_FORMAT):
    """entries: (TarInfo fields as a dict, data or None)"""
    with tarfile.open(path, mode, format=fmt) as t:
        for fields, data in entries:
            ti = tarfile.TarInfo(fields.pop('name'))
            for k, v in fields.items():
                setattr(ti, k, v)
            if data is not None:
                ti.size = len(data)
            t.addfile(ti, io.BytesIO(data) if data is not None else None)
    return path


def zip_with(path, entries):
    """entries: (ZipInfo or name, data)"""
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for zi, data in entries:
            z.writestr(zi, data)
    return path


class HostileTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='retubed_found_hostile_')
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.outside = os.path.join(self.tmp, 'outside')       # what a hostile entry aims at
        put(os.path.join(self.outside, 'keep.txt'), b'mine')
        self.work = os.path.join(self.tmp, 'work')
        os.makedirs(self.work)
        self.before = self.snapshot()

    def snapshot(self):
        return {k: v for k, v in files_under(self.tmp).items() if not k.startswith('work/')}

    def find(self, path):
        """find_saves into a fresh working folder: (result or Refused.why, every file it made)"""
        w = tempfile.mkdtemp(dir=self.work)
        self.before = self.snapshot()
        try:
            got = H.find_saves(path, w)
        except H.Refused as r:
            got = r.why
        return got, files_under(w)

    def assert_contained(self, made):
        self.assertEqual(self.snapshot(), self.before, 'nothing is written outside the working folder')
        self.assertEqual(files_under(self.outside), {'keep.txt': b'mine'})
        for k in made:
            self.assertTrue(k.startswith(('use/SaveData/', 'use/Vault/', 'found/')), k)
            self.assertTrue(k.endswith('.json.gz'), 'only save files are taken out: ' + k)

    # ---- names that point outside: absolute, "..", a drive letter, a device name
    def test_tar_names_that_point_outside_are_never_written(self):
        out = self.outside.replace('\\', '/')
        bad = ['/' + out.lstrip('/') + '/SaveData/Profile0/footlong.base/PlayStats.json.gz',
               '../../outside/SaveData/Profile1/footlong.base/PlayStats.json.gz',
               'files/../../../outside/x/footlong.base/PlayStats.json.gz',
               out + '/y/footlong.base/PlayStats.json.gz',                         # C:/... a drive letter
               'C:evil/footlong.base/PlayStats.json.gz',
               'files\\..\\..\\outside\\z\\footlong.base\\PlayStats.json.gz',
               'files/SaveData/Profile1/NUL/PlayStats.json.gz',
               'files/SaveData/CON.txt/footlong.base/PlayStats.json.gz',
               'files/SaveData/Profile2/footlong.base/AUX.json.gz',
               'files/SaveData/Profile2/footlong.base/a:b.json.gz']
        p = tar_with(os.path.join(self.tmp, 'a.tar'), [({'name': n}, SAVE) for n in bad] + [({'name': GOOD}, SAVE)])
        got, made = self.find(p)
        self.assertEqual(sorted(made), ['use/SaveData/Profile0/footlong.base/PlayStats.json.gz'])
        self.assert_contained(made)
        for n in bad:
            self.assertIsNone(H.safe_parts(n), n)

    def test_zip_names_that_point_outside_are_never_written(self):
        out = self.outside.replace('\\', '/')
        bad = ['../outside/SaveData/Profile0/footlong.base/PlayStats.json.gz', '/abs/SaveData/Profile0/footlong.base/P.json.gz',
               out + '/footlong.base/P.json.gz', 'a/../../outside/footlong.base/P.json.gz', 'x/LPT1/footlong.base/P.json.gz']
        p = zip_with(os.path.join(self.tmp, 'a.zip'), [(n, SAVE) for n in bad] + [(GOOD, SAVE)])
        got, made = self.find(p)
        self.assertEqual(sorted(made), ['use/SaveData/Profile0/footlong.base/PlayStats.json.gz'])
        self.assert_contained(made)

    # ---- links and device entries are never made
    def test_tar_links_and_devices_are_never_made(self):
        target = os.path.join(self.outside, 'keep.txt')
        p = tar_with(os.path.join(self.tmp, 'l.tar'), [
            ({'name': 'files/SaveData/Profile1', 'type': tarfile.SYMTYPE, 'linkname': self.outside}, None),
            ({'name': 'files/SaveData/Profile1/footlong.base/PlayStats.json.gz'}, SAVE),   # through the "link"
            ({'name': 'files/SaveData/Profile2/footlong.base/Hard.json.gz', 'type': tarfile.LNKTYPE, 'linkname': target}, None),
            ({'name': 'files/SaveData/Profile2/footlong.base/Sym.json.gz', 'type': tarfile.SYMTYPE, 'linkname': target}, None),
            ({'name': 'files/SaveData/Profile2/footlong.base/Chr.json.gz', 'type': tarfile.CHRTYPE, 'devmajor': 1, 'devminor': 3}, None),
            ({'name': 'files/SaveData/Profile2/footlong.base/Blk.json.gz', 'type': tarfile.BLKTYPE, 'devmajor': 8}, None),
            ({'name': 'files/SaveData/Profile2/footlong.base/Fifo.json.gz', 'type': tarfile.FIFOTYPE}, None),
            ({'name': GOOD}, SAVE)])
        got, made = self.find(p)
        self.assertEqual(got['damaged'], 0)
        self.assertEqual(sorted(made), ['use/SaveData/Profile0/footlong.base/PlayStats.json.gz',
                                        'use/SaveData/Profile1/footlong.base/PlayStats.json.gz'])
        self.assertEqual(os.listdir(self.outside), ['keep.txt'])
        self.assert_contained(made)

    def test_zip_links_and_devices_are_never_made(self):
        entries = []
        for name, kind in (('Lnk', stat.S_IFLNK), ('Chr', stat.S_IFCHR), ('Blk', stat.S_IFBLK), ('Fifo', stat.S_IFIFO),
                           ('Sock', stat.S_IFSOCK)):
            zi = zipfile.ZipInfo(f'files/SaveData/Profile1/footlong.base/{name}.json.gz')
            zi.create_system = 3
            zi.external_attr = (kind | 0o777) << 16
            entries.append((zi, self.outside.encode() if kind == stat.S_IFLNK else SAVE))
        enc = 'files/SaveData/Profile2/footlong.base/Enc.json.gz'
        p = zip_with(os.path.join(self.tmp, 'l.zip'), entries + [(enc, SAVE), (GOOD, SAVE)])
        with open(p, 'rb') as f:
            blob = bytearray(f.read())
        for sig, at, flag in ((b'PK\x03\x04', 26, 6), (b'PK\x01\x02', 28, 8)):    # mark it encrypted (zipfile cannot)
            i = blob.find(sig)
            while i >= 0:
                n = int.from_bytes(blob[i + at:i + at + 2], 'little')
                head = 30 if sig == b'PK\x03\x04' else 46
                if blob[i + head:i + head + n] == enc.encode():
                    blob[i + flag] |= 1
                i = blob.find(sig, i + 4)
        with open(p, 'wb') as f:
            f.write(blob)
        got, made = self.find(p)
        self.assertEqual(sorted(made), ['use/SaveData/Profile0/footlong.base/PlayStats.json.gz'])
        self.assert_contained(made)

    def test_folder_links_are_not_followed(self):
        picked = os.path.join(self.tmp, 'picked')
        make_slot(os.path.join(picked, 'files', 'SaveData', 'Profile0'))
        make_slot(os.path.join(self.outside, 'SaveData', 'Profile1'))
        link = os.path.join(picked, 'files', 'link')
        try:
            os.symlink(self.outside, link, target_is_directory=True)
        except OSError:
            import subprocess                                          # no symlink right: a junction instead
            if subprocess.run(['cmd', '/c', 'mklink', '/J', link, self.outside], capture_output=True).returncode:
                self.skipTest('neither a link nor a junction can be made here')
        self.before = self.snapshot()
        got, made = self.find(picked)
        self.assertEqual(sorted(k.split('/')[2] for k in made), ['Profile0'] * 4, 'only the picked folder\'s own slot')

    # ---- the limits: entries, one file, everything, header sizes, folder depth
    def test_too_many_entries(self):
        with mock.patch.object(H, 'FOUND_MAX_ENTRIES', 50):
            names = [({'name': f'junk/{i}.txt'}, b'x') for i in range(60)] + [({'name': GOOD}, SAVE)]
            self.assertEqual(self.find(tar_with(os.path.join(self.tmp, 'm.tar'), names))[0], 'too_many')
            self.assertEqual(self.find(zip_with(os.path.join(self.tmp, 'm.zip'), [(f'j/{i}', b'x') for i in range(60)]))[0],
                             'too_many', 'from the zip\'s own count, before its directory is read')
            many = os.path.join(self.tmp, 'many')
            for i in range(60):
                put(os.path.join(many, f'{i}.txt'), b'x')
            self.assertEqual(self.find(many)[0], 'too_many')
        self.assertEqual(self.snapshot(), self.before, 'nothing written outside the working folder')

    def test_one_file_too_large(self):
        big = gz({'Version': 1, 'Data': {'pad': os.urandom(3000).hex()}})
        with mock.patch.object(H, 'FOUND_MAX_FILE', 2000):
            for p in (tar_with(os.path.join(self.tmp, 'b.tar'), [({'name': GOOD}, big)]),
                      zip_with(os.path.join(self.tmp, 'b.zip'), [(GOOD, big)])):
                got, made = self.find(p)
                self.assertEqual(got, 'too_big', p)
            put(os.path.join(self.tmp, 'bf', *GOOD.split('/')), big)
            self.assertEqual(self.find(os.path.join(self.tmp, 'bf'))[0], 'too_big')
            # a large file that is no save is passed over, not read
            p = tar_with(os.path.join(self.tmp, 'obb.tar'), [({'name': 'obb/main.obb'}, b'\0' * 50_000), ({'name': GOOD}, SAVE)])
            self.assertEqual(sorted(self.find(p)[1]), ['use/SaveData/Profile0/footlong.base/PlayStats.json.gz'])

    def test_all_files_together_too_large(self):
        with mock.patch.object(H, 'FOUND_MAX_TOTAL', 5000):
            entries = [({'name': f'files/SaveData/Profile0/footlong.base/F{i}.json.gz'}, SAVE + b'\0' * 300) for i in range(20)]
            self.assertEqual(self.find(tar_with(os.path.join(self.tmp, 't.tar'), entries))[0], 'too_big')

    def test_a_save_that_unpacks_huge_or_nests_deep_is_left_out(self):
        bomb = gzip.compress(b'{"Data": "' + b'A' * 5_000_000 + b'"}')        # 5 MB from a few KB
        deep = gzip.compress(b'[' * 100_000 + b']' * 100_000)
        with mock.patch.object(H, 'SAVE_MAX_UNPACKED', 1_000_000):
            p = tar_with(os.path.join(self.tmp, 'z.tar'), [
                ({'name': 'files/SaveData/Profile1/footlong.base/PlayStats.json.gz'}, bomb),
                ({'name': 'files/SaveData/Profile2/footlong.base/PlayStats.json.gz'}, deep), ({'name': GOOD}, SAVE)])
            got, made = self.find(p)
        self.assertEqual(got['damaged'], 2)
        self.assertEqual(sorted(made), ['use/SaveData/Profile0/footlong.base/PlayStats.json.gz'])

    def test_a_header_that_claims_a_huge_name_is_not_read_into_memory(self):
        with mock.patch.object(H, 'FOUND_MAX_HEADER', 4096):
            p = tar_with(os.path.join(self.tmp, 'h.tar'), [({'name': 'x/' * 4000 + 'footlong.base/P.json.gz'}, SAVE),
                                                           ({'name': GOOD}, SAVE)])
            self.assertEqual(self.find(p)[0], 'too_big')
            p = tar_with(os.path.join(self.tmp, 'g.tar'), [({'name': 'y/' * 4000 + 'P.json.gz'}, SAVE)], fmt=tarfile.GNU_FORMAT)
            self.assertEqual(self.find(p)[0], 'too_big')

    def test_deep_folders_stop_at_the_limit(self):
        deep = os.path.join(self.tmp, 'deep')
        with mock.patch.object(H, 'FOUND_MAX_DEPTH', 3):
            make_slot(os.path.join(deep, 'a', 'b', 'c', 'd', 'e', 'Profile0'))
            self.assertEqual(self.find(deep)[0], 'none')
            p = tar_with(os.path.join(self.tmp, 'd.tar'), [({'name': 'a/b/c/d/e/' + GOOD}, SAVE)])
            self.assertEqual(self.find(p)[0], 'none')

    # ---- a picked folder searched for backup files (it holds no slot of its own)
    def link_to(self, link, target):
        try:
            os.symlink(target, link, target_is_directory=True)
        except OSError:
            import subprocess                                          # no symlink right: a junction instead
            if subprocess.run(['cmd', '/c', 'mklink', '/J', link, target], capture_output=True).returncode:
                self.skipTest('neither a link nor a junction can be made here')

    def test_a_folder_of_backups_thousands_of_json_files(self):
        picked = os.path.join(self.tmp, 'picked')
        os.makedirs(picked)
        tar_with(os.path.join(picked, 'good.tar'), [({'name': GOOD}, SAVE)])
        for i in range(2000):                                         # none of them is a backup's .json
            put(os.path.join(picked, 'j', f'{i}.json'), json.dumps({'package': H.PACKAGE, 'archive': f'{i}.tar'}).encode())
        got, made = self.find(picked)
        self.assertEqual(got, 'too_many', 'more .json files than are read')
        self.assertEqual(made, {})
        shutil.rmtree(os.path.join(picked, 'j'))
        with mock.patch.object(H, 'FOUND_MAX_BACKUP_SEEN', 100):
            for i in range(120):
                put(os.path.join(picked, 'k', f'{i}.txt'), b'x')
            self.assertEqual(self.find(picked)[0], 'too_many', 'more files than are looked at')
        shutil.rmtree(os.path.join(picked, 'k'))
        put(os.path.join(picked, 'big.json'), b' ' * (H.FOUND_MAX_SIDECAR + 1))     # too big to be read: not one
        got, made = self.find(picked)
        self.assertEqual((got['name'], sorted(made)), ('good.tar', ['use/SaveData/Profile0/footlong.base/PlayStats.json.gz']))
        self.assert_contained(made)

    def test_backups_deeper_than_two_folders_or_behind_a_link_are_not_used(self):
        picked = os.path.join(self.tmp, 'picked')
        os.makedirs(os.path.join(picked, 'a', 'b', 'c'))
        tar_with(os.path.join(picked, 'a', 'b', 'c', 'deep.tar'), [({'name': GOOD}, SAVE)])
        elsewhere = os.path.join(self.tmp, 'elsewhere')
        os.makedirs(elsewhere)
        tar_with(os.path.join(elsewhere, 'out.tar'), [({'name': GOOD}, SAVE)])
        self.link_to(os.path.join(picked, 'link'), elsewhere)
        self.before = self.snapshot()
        self.assertEqual(self.find(picked)[0], 'none')
        put(os.path.join(picked, 'a', 'aim.json'), json.dumps({'package': H.PACKAGE, 'archive': '..'}).encode())
        put(os.path.join(picked, 'b.json'), json.dumps({'package': H.PACKAGE, 'archive': 'link'}).encode())
        self.assertEqual(self.find(picked)[0], 'none', 'a .json names only a file beside it, never a folder or link')
        os.replace(os.path.join(picked, 'a', 'b', 'c', 'deep.tar'), os.path.join(picked, 'a', 'b', 'two.tar'))
        got, made = self.find(picked)
        self.assertEqual((got['name'], got['more']), ('two.tar', 0))
        self.assert_contained(made)

    def test_many_damaged_backups_stop_after_a_few(self):
        picked = os.path.join(self.tmp, 'picked')
        os.makedirs(picked)
        tar_with(os.path.join(picked, 'oldest.tar'), [({'name': GOOD}, SAVE)])
        os.utime(os.path.join(picked, 'oldest.tar'), (1, 1))
        for i in range(H.FOUND_BACKUP_TRIES):
            put(os.path.join(picked, f'bad{i}.tar.gz'), b'\x1f\x8b\x08\x00' + os.urandom(500))
        with mock.patch.object(H, 'take_file', wraps=H.take_file) as opened:
            self.assertEqual(self.find(picked)[0], 'backups_untried')
            self.assertEqual(opened.call_count, H.FOUND_BACKUP_TRIES)

    def test_backup_times_and_their_json_files_cannot_break_the_search(self):
        """a .json beside a backup is read within FOUND_MAX_SIDECAR whatever it claims; any time it gives that cannot be
        right shows nothing; two .json files that disagree about the game: ours counts"""
        picked = os.path.join(self.tmp, 'picked')
        os.makedirs(picked)
        tar_with(os.path.join(picked, 'a.tar'), [({'name': GOOD, 'mtime': 0}, SAVE)])
        os.utime(os.path.join(picked, 'a.tar'), (5, 5))                   # 1970: not believed either
        bodies = {'x.json': {'package': H.PACKAGE, 'archive': 'a.tar', 'created': 1e308 * 10},
                  'y.json': {'package': 'com.example.other', 'archive': 'a.tar', 'created': 1060000000},
                  'z.json': '[' * 20_000 + ']' * 20_000,                  # nests past what json reads
                  'w.json': {'package': H.PACKAGE, 'archive': 'a.tar', 'created': 'x' * (H.FOUND_MAX_SIDECAR + 10)}}
        for name, body in bodies.items():
            put(os.path.join(picked, name), (body if isinstance(body, str) else json.dumps(body)).encode())
        got, made = self.find(picked)
        self.assertEqual((got['name'], got['backups'], got['made']), ('a.tar', 1, None), 'ours wins; no believable time')
        self.assert_contained(made)
        # a zip whose saves are dated past 2099 (zip times reach 2107): their time is not believed
        zi = zipfile.ZipInfo(GOOD, date_time=(2107, 12, 31, 23, 59, 58))
        z = zip_with(os.path.join(self.tmp, 'late.zip'), [(zi, SAVE)])
        os.utime(z, (1080000000, 1080000000))
        got, made = self.find(z)
        self.assertEqual(got['made'], 1080000000.0)
        # the .json beside a picked archive is read only if it names that archive
        tar_with(os.path.join(self.tmp, 'b.tar'), [({'name': GOOD, 'mtime': 0}, SAVE)])
        os.utime(os.path.join(self.tmp, 'b.tar'), (1090000000, 1090000000))
        put(os.path.join(self.tmp, 'b.json'), json.dumps({'package': H.PACKAGE, 'archive': 'late.zip',
                                                          'created': 1000000000}).encode())
        self.assertEqual(self.find(os.path.join(self.tmp, 'b.tar'))[0]['made'], 1090000000.0)

    # ---- not an archive at all, a damaged one, nothing run, the working folder removed
    def test_garbage_and_damage(self):
        for name, data in (('a.tar', os.urandom(5000)), ('b.zip', b'PK\x03\x04' + os.urandom(4000)),
                           ('c.tar.gz', b'\x1f\x8b\x08\x00' + os.urandom(3000)), ('d.tar', b''),
                           ('e.zip', b'PK\x05\x06' + b'\0' * 18)):
            put(os.path.join(self.tmp, name), data)
            got, made = self.find(os.path.join(self.tmp, name))
            self.assertIn(got, ('unreadable', 'none'), name)
            self.assertEqual(made, {}, name)
        good = tar_with(os.path.join(self.tmp, 'cut.tar'), [({'name': GOOD}, SAVE), ({'name': 'more.bin'}, b'z' * 20000)])
        with open(good, 'r+b') as f:
            f.truncate(1700)
        self.assertIn(self.find(good)[0], ('unreadable',))

    def test_nothing_is_run_and_the_working_folder_is_removed(self):
        p = tar_with(os.path.join(self.tmp, 'r.tar'), [({'name': 'files/SaveData/Profile0/footlong.base/run.py'}, b'raise SystemExit(9)'),
                                                       ({'name': 'files/SaveData/Profile0/footlong.base/x.exe'}, b'MZ'),
                                                       ({'name': 'files/SaveData/Profile0/footlong.base/x.json.gz.bat'}, b'@echo'),
                                                       ({'name': GOOD}, SAVE)])
        got, made = self.find(p)
        self.assertEqual(sorted(made), ['use/SaveData/Profile0/footlong.base/PlayStats.json.gz'])
        work = os.path.join(self.tmp, 'cmdwork')
        out = io.StringIO()
        import contextlib
        with contextlib.redirect_stdout(out):
            self.assertEqual(H.main(['found-json', '--path', p, '--work-dir', work]), H.EXIT_OK)
        self.assertTrue(json.loads(out.getvalue())['found'])
        self.assertEqual(os.listdir(work), [])
        # a working folder left by a run that did not finish is removed by the next one
        os.makedirs(os.path.join(work, 'wold', 'x'))
        old = time.time() - H.FOUND_STALE - 60
        os.utime(os.path.join(work, 'wold'), (old, old))
        with contextlib.redirect_stdout(io.StringIO()):
            H.main(['found-json', '--path', p, '--work-dir', work])
        self.assertEqual(os.listdir(work), [])


if __name__ == '__main__':
    unittest.main()
