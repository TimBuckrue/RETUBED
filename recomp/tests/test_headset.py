"""recomp/headset.py against a fake adb (a small Python script answering devices / shell / pull from a fixture folder).

Run: python -m unittest discover -s recomp/tests
"""
import contextlib
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')))
import headset as H  # noqa: E402

FAKE_ADB = r'''
import json, os, shlex, shutil, sys, hashlib
state = json.load(open(os.environ['FAKE_ADB_STATE'], encoding='utf-8'))
argv = sys.argv[1:]
with open(state['log'], 'a', encoding='utf-8') as f:
    f.write(json.dumps(argv) + '\n')
fs = state['fs']
def local(p):
    return os.path.join(fs, *[x for x in p.split('/') if x])
def dev_path(l):
    return '/' + os.path.relpath(l, fs).replace(os.sep, '/')
if argv[:1] == ['version']:
    print('Android Debug Bridge version 1.0.41'); sys.exit(0)
if argv[:1] == ['devices']:
    print('List of devices attached')
    for d in state['devices']:
        print(d['serial'] + '\t' + d['state'] + ('  product:eureka model:' + d.get('model', 'Quest_3') + ' device:eureka transport_id:1' if d['state'] == 'device' else ''))
    print(); sys.exit(0)
if argv[:1] == ['connect']:
    print('connected to ' + argv[1]); sys.exit(0)
if argv[:1] == ['-s']:
    serial = argv[1]; argv = argv[2:]
    if not any(d['serial'] == serial and d['state'] == 'device' for d in state['devices']):
        sys.stderr.write("adb: device '%s' not found\n" % serial); sys.exit(1)
if argv[:1] == ['shell']:
    w = shlex.split(' '.join(argv[1:]))
    cmd = w[0]
    if cmd == 'getprop':
        print(state.get('props', {}).get(w[1], '')); sys.exit(0)
    if cmd == 'pm' and w[1] == 'path':
        if state.get('installed', True):
            for a in state.get('apks', ['/data/app/~~x1/com.rustltd.h3vr2-y2/base.apk']):
                print('package:' + a)
            sys.exit(0)
        sys.exit(1)
    if cmd == 'dumpsys':
        if state.get('installed', True):
            print('Packages:\n  Package [com.rustltd.h3vr2] (1a2b):\n    versionCode=%d minSdk=32 targetSdk=32\n    versionName=%s' % (state.get('versionCode', 200584), state.get('versionName', '20261204E')))
        sys.exit(0)
    if cmd == 'pidof':
        if state.get('running'):
            print('4242'); sys.exit(0)
        sys.exit(1)
    if cmd == 'stat':
        p = local(w[-1])
        if not os.path.exists(p):
            sys.stderr.write('stat: %s: No such file or directory\n' % w[-1]); sys.exit(1)
        print(os.path.getsize(p)); sys.exit(0)
    if cmd == 'sha256sum':
        if not state.get('sha256sum', True):
            sys.stderr.write('sha256sum: not found\n'); sys.exit(127)
        p = local(w[1])
        print(hashlib.sha256(open(p, 'rb').read()).hexdigest() + '  ' + w[1]); sys.exit(0)
    if cmd == 'find':
        roots, i = [], 1
        while i < len(w) and not w[i].startswith('-'):
            roots.append(w[i]); i += 1
        name = w[w.index('-name') + 1] if '-name' in w else None
        rc = 0
        for r in roots:
            if not os.path.isdir(local(r)):
                sys.stderr.write('find: %s: No such file or directory\n' % r); rc = 1; continue
            for dp, _, fns in os.walk(local(r)):
                for fn in sorted(fns):
                    if name and fn != name:
                        continue
                    p = os.path.join(dp, fn)
                    if '-exec' in w:
                        print('%d %d %s' % (os.path.getsize(p), int(os.path.getmtime(p)), dev_path(p)))
                    else:
                        print(dev_path(p))
        sys.exit(rc)
    if cmd == 'ls' and w[1] == '-d':
        if os.path.exists(local(w[2])):
            print(w[2]); sys.exit(0)
        sys.stderr.write('ls: %s: No such file or directory\n' % w[2]); sys.exit(1)
    if cmd in ('mkdir', 'mv', 'rm', 'touch', 'chmod') and state.get('fail_shell') == cmd:
        sys.stderr.write('%s: Permission denied\n' % cmd); sys.exit(1)
    if cmd == 'mkdir' and w[1] == '-p':
        os.makedirs(local(w[2]), exist_ok=True); sys.exit(0)
    if cmd == 'mv' and w[1] == '-f':
        src, dst = local(w[2]), local(w[3])
        if not os.path.exists(src) or not os.path.isdir(os.path.dirname(dst)):
            sys.stderr.write('mv: bad path\n'); sys.exit(1)
        if os.path.isfile(dst):
            os.remove(dst)
        if os.path.isdir(dst):
            sys.stderr.write('mv: target directory exists\n'); sys.exit(1)
        os.replace(src, dst); sys.exit(0)
    if cmd == 'rm' and w[1] == '-r':
        shutil.rmtree(local(w[2])); sys.exit(0)
    if cmd == 'chmod' and w[1] == '660':
        if not os.path.isfile(local(w[2])):
            sys.stderr.write('chmod: no such file\n'); sys.exit(1)
        open(local(w[2]) + '.mode660', 'w').close() if state.get('mark_chmod') else None; sys.exit(0)
    if cmd == 'touch' and w[1:3] == ['-m', '-d']:
        t = int(w[3][1:]); os.utime(local(w[4]), (t, t)); sys.exit(0)
    sys.stderr.write('fake adb: unknown shell command %r\n' % w); sys.exit(2)
if argv[:1] == ['pull']:
    src, dst = local(argv[1]), argv[2]
    if not os.path.isfile(src):
        sys.stderr.write("adb: error: failed to stat remote object '%s': No such file or directory\n" % argv[1]); sys.exit(1)
    shutil.copyfile(src, dst)
    if os.path.basename(argv[1]) in state.get('corrupt_pull', []):
        with open(dst, 'r+b') as f:
            b = f.read(1); f.seek(0); f.write(bytes([b[0] ^ 0xFF]))
    print('%s: 1 file pulled, 0 skipped.' % argv[1]); sys.exit(0)
if argv[:1] == ['push']:
    src, dst = argv[1], local(argv[2])
    if os.path.basename(src) in state.get('fail_push', []):
        sys.stderr.write('adb: error: failed to copy: remote couldn\'t create file: Permission denied\n'); sys.exit(1)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    data = open(src, 'rb').read()
    if os.path.basename(src) in state.get('corrupt_push', []):
        data = bytes([data[0] ^ 0xFF]) + data[1:]
    with open(dst, 'wb') as f:
        f.write(data)
    if state.get('push_keeps_time', True):
        t = os.path.getmtime(src); os.utime(dst, (t, t))
    print('%s: 1 file pushed, 0 skipped.' % src); sys.exit(0)
sys.stderr.write('fake adb: unknown command %r\n' % argv); sys.exit(2)
'''

DEV = '/sdcard/Android/data/com.rustltd.h3vr2/files'
APK_DEV = '/data/app/~~x1/com.rustltd.h3vr2-y2/base.apk'
HDOG_DEV = '/sdcard/Android/obb/com.rustltd.h3vr2/footlong.base.hdog'
ALLOWED_SHELL = ('getprop', 'pm path', 'dumpsys package', 'pidof', 'stat', 'find', 'sha256sum', 'ls')


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(data)


def rd(path):
    with open(path, 'rb') as f:
        return f.read()


def set_age(root, hours):
    """give every file under root a time `hours` before a fixed moment (tests of the newer-save warning)"""
    t = T0 - hours * 3600
    for dp, _, fns in os.walk(root):
        for fn in fns:
            os.utime(os.path.join(dp, fn), (t, t))


T0 = 1796000000   # 2026-11-29, a fixed "now" for the saves of the fixtures


def files_under(d):
    out = {}
    for dp, _, fns in os.walk(d):
        for fn in fns:
            p = os.path.join(dp, fn)
            out[os.path.relpath(p, d).replace(os.sep, '/')] = rd(p)
    return out


class HeadsetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='retubed_headset_')
        self.fs = os.path.join(self.tmp, 'device')
        self.apk = b'PK\x03\x04' + b'apk' * 5000
        self.hdog = b'HDOG' + bytes(range(256)) * 400
        put(os.path.join(self.fs, *APK_DEV.strip('/').split('/')), self.apk)
        put(os.path.join(self.fs, *HDOG_DEV.strip('/').split('/')), self.hdog)
        dev = os.path.join(self.fs, *DEV.strip('/').split('/'))
        put(os.path.join(dev, 'SaveData', 'Profile0', 'footlong.base', 'Economy.json.gz'), b'quest-slot1-economy')
        put(os.path.join(dev, 'SaveData', 'Profile0', 'footlong.base', 'Flags.json.gz'), b'quest-slot1-flags')
        put(os.path.join(dev, 'SaveData', 'Profile1', 'footlong.base', 'Economy.json.gz'), b'quest-slot2-economy')
        put(os.path.join(dev, 'Vault', 'Objects', 'MyGun.json.gz'), b'quest-vault-gun')
        self.dev = dev
        set_age(dev, 1)                      # the headset's saves: an hour old; the PC's (ImportTests): a day old
        self.adb = os.path.join(self.tmp, 'fake_adb.py')
        with open(self.adb, 'w', encoding='utf-8') as f:
            f.write(FAKE_ADB)
        self.log = os.path.join(self.tmp, 'adb.log')
        self.state = {'devices': [{'serial': 'QUEST0001', 'state': 'device', 'model': 'Quest_3'}],
                      'props': {'ro.product.model': 'Quest 3'}, 'fs': self.fs, 'log': self.log}
        self.dest = os.path.join(self.tmp, 'pc', 'RETUBED')
        self.out = os.path.join(self.tmp, 'game_files')
        sup = dict(H.SUPPORTED, version_code=200584, build='v200584',
                   apk_sha256=hashlib.sha256(self.apk).hexdigest(), content_sha256=hashlib.sha256(self.hdog).hexdigest())
        self.running = None
        self.venture_running = False
        self.answers = []
        patches = [mock.patch.object(H, 'SUPPORTED', sup), mock.patch.object(H, 'game_running', lambda: self.running),
                   mock.patch.object(H, 'venture_running', lambda: self.venture_running),
                   mock.patch.dict(os.environ, {'RETUBED_VENTURE_ROOT': os.path.join(self.tmp, 'no_venture')}),
                   mock.patch.object(H, 'IS_TTY', False), mock.patch.object(H, 'INPUT', self._input),
                   mock.patch.dict(os.environ, {'FAKE_ADB_STATE': os.path.join(self.tmp, 'state.json')}),
                   mock.patch.object(H, 'locallow_dir', lambda: os.path.join(self.tmp, 'LocalLow', 'RETUBED', 'RETUBED')),
                   mock.patch.object(H, 'default_out', lambda: os.path.join(self.tmp, 'default_game_files'))]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        os.environ.pop('RECOMPLAUNCHER_DATA', None)   # inside patch.dict: put back afterwards
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _input(self, prompt=''):
        self.prompts.append(prompt)
        if not self.answers:
            raise EOFError
        return self.answers.pop(0)

    def run_tool(self, *args, adb=True):
        with open(os.path.join(self.tmp, 'state.json'), 'w', encoding='utf-8') as f:
            json.dump(self.state, f)
        if os.path.exists(self.log):
            os.remove(self.log)
        self.prompts = []
        buf = io.StringIO()
        argv = list(args) + (['--adb', self.adb] if adb else [])
        with contextlib.redirect_stdout(buf):
            code = H.main(argv)
        self.text = buf.getvalue()
        return code

    def calls(self):
        if not os.path.exists(self.log):
            return []
        return [json.loads(x) for x in rd(self.log).decode('utf-8').splitlines()]

    def assert_read_only(self):
        for c in self.calls():
            if c[:1] == ['-s']:
                c = c[2:]
            self.assertIn(c[0], ('devices', 'shell', 'pull', 'connect', 'version'), c)
            if c[0] == 'shell':
                self.assertTrue(c[1].startswith(ALLOWED_SHELL), c)
                self.assertNotIn('-delete', c[1])

    def pc(self, *parts):
        return os.path.join(self.dest, *parts)


class ConnectTests(HeadsetTest):
    def test_no_device(self):
        self.state['devices'] = []
        self.assertEqual(self.run_tool('status'), H.EXIT_NO_DEVICE)
        self.assertIn('No headset found', self.text)
        self.assertIn('Developer mode', self.text)

    def test_unauthorized(self):
        self.state['devices'] = [{'serial': 'QUEST0001', 'state': 'unauthorized'}]
        self.assertEqual(self.run_tool('status'), H.EXIT_NO_DEVICE)
        self.assertIn('Allow USB debugging', self.text)

    def test_offline(self):
        self.state['devices'] = [{'serial': 'QUEST0001', 'state': 'offline'}]
        self.assertEqual(self.run_tool('status'), H.EXIT_NO_DEVICE)
        self.assertIn('offline', self.text)

    def test_two_devices(self):
        self.state['devices'].append({'serial': 'PHONE0002', 'state': 'device', 'model': 'Pixel_8'})
        self.assertEqual(self.run_tool('status'), H.EXIT_NO_DEVICE)
        self.assertIn('More than one device', self.text)
        self.assertIn('--serial', self.text)
        self.assertEqual(self.run_tool('status', '--serial', 'QUEST0001', '--dest', self.dest), H.EXIT_OK)
        self.assertTrue(all(c[:2] == ['-s', 'QUEST0001'] for c in self.calls() if c[0] != 'devices'))
        with mock.patch.object(H, 'IS_TTY', True):
            self.answers = ['2']
            self.run_tool('status', '--dest', self.dest)
        self.assertIn(['-s', 'PHONE0002', 'shell', 'getprop ro.product.model'], self.calls())

    def test_status_ok(self):
        self.assertEqual(self.run_tool('status', '--dest', self.dest), H.EXIT_OK)
        self.assertIn('Quest 3', self.text)
        self.assertIn('the version this RETUBED release supports', self.text)
        self.assertIn('slot 1', self.text)
        self.assert_read_only()

    def test_wireless_connect(self):
        self.state['devices'] = [{'serial': '192.168.1.20:5555', 'state': 'device'}]
        self.assertEqual(self.run_tool('status', '--connect', '192.168.1.20', '--dest', self.dest), H.EXIT_OK)
        self.assertIn(['connect', '192.168.1.20:5555'], self.calls())
        self.assertIn('over the network', self.text)

    def test_not_installed(self):
        self.state['installed'] = False
        self.assertEqual(self.run_tool('status'), H.EXIT_NOT_INSTALLED)
        self.assertIn('not installed', self.text)
        self.assertEqual(self.run_tool('extract', '--out', self.out), H.EXIT_NOT_INSTALLED)
        self.assertFalse(os.path.exists(os.path.join(self.out, H.APK_NAME)))

    def test_wrong_version(self):
        self.state['versionCode'] = 210001
        self.assertEqual(self.run_tool('status', '--dest', self.dest), H.EXIT_BUILD)
        self.assertIn('supports only build 200584', self.text)

    def test_no_adb(self):
        self.assertEqual(self.run_tool('status', '--adb', os.path.join(self.tmp, 'nope.exe'), adb=False), H.EXIT_NO_ADB)
        with mock.patch.object(H, 'adb_candidates', lambda explicit=None: []):
            self.assertEqual(self.run_tool('status', adb=False), H.EXIT_NO_ADB)
        self.assertIn('SDK Platform-Tools for Windows', self.text)
        self.assertIn('platform-tools', self.text)

    def test_only_read_only_shell(self):
        a = H.Adb(self.adb, 'QUEST0001')
        for bad in ('rm -rf /sdcard/Android', 'pm uninstall com.rustltd.h3vr2', 'find /sdcard -delete',
                    'find /sdcard -exec rm {} +', 'mv a b'):
            with self.assertRaises(AssertionError):
                a.shell(bad)


class ExtractTests(HeadsetTest):
    def test_happy_path_and_resume(self):
        self.assertEqual(self.run_tool('extract', '--out', self.out), H.EXIT_OK)
        apk = os.path.join(self.out, H.APK_NAME)
        hdog = os.path.join(self.out, 'com.rustltd.h3vr2', 'footlong.base.hdog')
        self.assertEqual(rd(apk), self.apk)
        self.assertEqual(rd(hdog), self.hdog)
        self.assertEqual(self.text.count('supported build'), 2)
        self.assertIn(apk, self.text)
        self.assertIn(hdog, self.text)
        self.assertIn('convert.py', self.text)
        self.assertFalse([f for f in os.listdir(self.out) if f.endswith('.part')])
        self.assert_read_only()
        self.assertTrue(H.game_files_ready(self.out))
        # second run: nothing copied again
        self.assertEqual(self.run_tool('extract', '--out', self.out), H.EXIT_OK)
        self.assertFalse([c for c in self.calls() if 'pull' in c])
        self.assertEqual(self.text.count('already here and complete'), 2)
        # a half copy left from an interrupted run is replaced
        os.remove(hdog)
        put(hdog + '.part', b'HDOG partial')
        self.assertEqual(self.run_tool('extract', '--out', self.out), H.EXIT_OK)
        self.assertEqual(rd(hdog), self.hdog)
        self.assertFalse(os.path.exists(hdog + '.part'))
        self.assertEqual(len([c for c in self.calls() if 'pull' in c]), 1)

    def test_damaged_copy(self):
        self.state['corrupt_pull'] = ['footlong.base.hdog']
        self.assertEqual(self.run_tool('extract', '--out', self.out), H.EXIT_COPY)
        self.assertIn('arrived damaged', self.text)
        self.assertFalse(os.path.exists(os.path.join(self.out, 'com.rustltd.h3vr2', 'footlong.base.hdog')))
        self.assertFalse(os.path.exists(os.path.join(self.out, 'com.rustltd.h3vr2', 'footlong.base.hdog.part')))

    def test_different_build(self):
        self.state['versionCode'] = 210001
        put(os.path.join(self.fs, *HDOG_DEV.strip('/').split('/')), b'HDOG another build')
        self.assertEqual(self.run_tool('extract', '--out', self.out), H.EXIT_BUILD)
        self.assertIn('different build (this RETUBED release cannot convert it)', self.text)
        self.assertEqual(self.text.count('supported build'), 1)   # the APK in this fixture still matches
        self.assertTrue(os.path.isfile(os.path.join(self.out, 'com.rustltd.h3vr2', 'footlong.base.hdog')))

    def test_addon_of_another_version_is_left_out(self):
        # the pre-order pack on the headset is not the one this release converts: the game is copied without it
        name = 'footlong.preorder_meta.hdog'
        dev = os.path.join(self.fs, *HDOG_DEV.strip('/').split('/')[:-1], name)
        local = os.path.join(self.out, 'com.rustltd.h3vr2', name)
        put(dev, b'HDOG pre-order pack of another version')
        self.assertEqual(self.run_tool('extract', '--out', self.out), H.EXIT_OK)
        self.assertIn('the pre-order pack: left out', self.text)
        self.assertIn('different version (this RETUBED release cannot convert it)', self.text)
        self.assertEqual(self.text.count('supported build'), 2)
        self.assertFalse(os.path.exists(local))
        self.assertFalse(os.path.exists(local + '.part'))
        self.assertTrue(H.game_files_ready(self.out))
        self.assertEqual(H.addons_beside(os.path.join(self.out, 'com.rustltd.h3vr2', 'footlong.base.hdog')), {})
        self.assertTrue(os.path.isfile(dev))            # nothing on the headset changes
        self.assert_read_only()
        # the pack this release converts comes along as before
        good = b'HDOG pre-order pack'
        put(dev, good)
        with mock.patch.dict(H.ADDONS, {name: dict(H.ADDONS[name], sha256=hashlib.sha256(good).hexdigest())}):
            self.assertEqual(self.run_tool('extract', '--out', self.out), H.EXIT_OK)
            self.assertEqual(self.text.count('supported build'), 3)
            self.assertEqual(rd(local), good)
        # and so does the pack of an earlier build
        older = b'HDOG pre-order pack of an earlier build'
        put(dev, older)
        with mock.patch.dict(H.ADDONS, {name: dict(H.ADDONS[name], also=(hashlib.sha256(older).hexdigest(),))}):
            self.assertEqual(self.run_tool('extract', '--out', self.out), H.EXIT_OK)
            self.assertEqual(self.text.count('supported build'), 3)
            self.assertEqual(rd(local), older)

    def test_addon_known(self):
        # the pack of this build and the one of the builds before it (test_gui.py checks the conversion's table)
        name = 'footlong.preorder_meta.hdog'
        meta = H.ADDONS[name]
        self.assertEqual(len(meta['also']), 1)
        self.assertNotEqual(meta['sha256'], meta['also'][0])
        self.assertTrue(H.addon_known(name, meta['sha256']))
        self.assertTrue(H.addon_known(name, meta['also'][0]))
        self.assertFalse(H.addon_known(name, '0' * 64))
        self.assertFalse(H.addon_known('other.hdog', meta['sha256']))

    def test_no_content_on_headset(self):
        os.remove(os.path.join(self.fs, *HDOG_DEV.strip('/').split('/')))
        self.assertEqual(self.run_tool('extract', '--out', self.out), H.EXIT_NOT_INSTALLED)
        self.assertIn('not on the headset yet', self.text)

    def test_not_enough_disk(self):
        with mock.patch.object(H, 'free_space', lambda p: 1000):
            self.assertEqual(self.run_tool('extract', '--out', self.out), H.EXIT_DISK)
        self.assertIn('Not enough free disk space', self.text)
        self.assertFalse([c for c in self.calls() if 'pull' in c])


class ImportTests(HeadsetTest):
    def setUp(self):
        super().setUp()
        put(self.pc('SaveData', 'Profile0', 'footlong.base', 'Economy.json.gz'), b'pc-slot1-economy')
        put(self.pc('SaveData', 'Profile0', 'footlong.base', 'HubItemsAutosave.json.gz'), b'pc-slot1-hub')
        put(self.pc('Vault', 'Objects', 'PcOnly.json.gz'), b'pc-vault')
        put(self.pc('recomp_settings.json'), b'{}')
        set_age(self.dest, 24)

    def backups(self):
        d = self.pc('SaveBackups')
        return sorted(os.listdir(d)) if os.path.isdir(d) else []

    def test_import_with_backup(self):
        self.assertEqual(self.run_tool('import-saves', '--dest', self.dest, '--yes'), H.EXIT_OK)
        self.assertEqual(files_under(self.pc('SaveData', 'Profile0')),
                         {'footlong.base/Economy.json.gz': b'quest-slot1-economy',
                          'footlong.base/Flags.json.gz': b'quest-slot1-flags'})
        self.assertFalse(os.path.exists(self.pc('SaveData', 'Profile1')))     # only the slot asked for
        self.assertEqual(rd(self.pc('Vault', 'Objects', 'PcOnly.json.gz')), b'pc-vault')
        self.assertFalse(os.path.exists(self.pc('Vault', 'Objects', 'MyGun.json.gz')))  # vault: off without asking
        self.assertTrue(os.path.isfile(self.pc('recomp_settings.json')))
        (b,) = self.backups()
        self.assertEqual(files_under(os.path.join(self.pc('SaveBackups'), b, 'before', 'SaveData', 'Profile0')),
                         {'footlong.base/Economy.json.gz': b'pc-slot1-economy',
                          'footlong.base/HubItemsAutosave.json.gz': b'pc-slot1-hub'})
        m = json.loads(rd(os.path.join(self.pc('SaveBackups'), b, 'backup.json')))
        self.assertEqual(m['state'], 'done')
        self.assertIn('choose Slot 1', self.text)
        self.assert_read_only()

    def test_overwrite_needs_yes_when_it_cannot_ask(self):
        self.assertEqual(self.run_tool('import-saves', '--dest', self.dest), H.EXIT_CANCELED)
        self.assertIn('--yes', self.text)
        self.assertEqual(rd(self.pc('SaveData', 'Profile0', 'footlong.base', 'Economy.json.gz')),
                         b'pc-slot1-economy')

    def test_dry_run(self):
        before = files_under(self.dest)
        self.assertEqual(self.run_tool('import-saves', '--dest', self.dest, '--all', '--vault', '--dry-run'), H.EXIT_OK)
        self.assertIn('Dry run', self.text)
        self.assertIn('headset slot 2', self.text)
        self.assertEqual(files_under(self.dest), before)
        self.assertFalse([c for c in self.calls() if 'pull' in c])

    def test_slot_remap_and_vault(self):
        self.assertEqual(self.run_tool('import-saves', '--dest', self.dest, '--from-slot', '2', '--to-slot', '3',
                                       '--vault', '--yes'), H.EXIT_OK)
        self.assertEqual(files_under(self.pc('SaveData', 'Profile2')),
                         {'footlong.base/Economy.json.gz': b'quest-slot2-economy'})
        self.assertEqual(rd(self.pc('SaveData', 'Profile0', 'footlong.base', 'Economy.json.gz')),
                         b'pc-slot1-economy')
        self.assertEqual(files_under(self.pc('Vault')), {'Objects/PcOnly.json.gz': b'pc-vault',
                                                         'Objects/MyGun.json.gz': b'quest-vault-gun'})
        self.assertIn('choose Slot 3', self.text)

    def test_empty_headset_slot(self):
        self.assertEqual(self.run_tool('import-saves', '--dest', self.dest, '--from-slot', '3', '--yes'),
                         H.EXIT_NOTHING)

    def test_refuses_while_game_runs(self):
        self.running = 'RETUBED.exe'
        before = files_under(self.dest)
        self.assertEqual(self.run_tool('import-saves', '--dest', self.dest, '--yes'), H.EXIT_RUNNING)
        self.assertIn('Quit the game first', self.text)
        self.assertEqual(files_under(self.dest), before)
        self.assertEqual(self.run_tool('import-saves', '--dest', self.dest, '--restore', '--yes'), H.EXIT_RUNNING)

    def test_restore(self):
        self.assertEqual(self.run_tool('import-saves', '--dest', self.dest, '--all', '--vault', '--yes'), H.EXIT_OK)
        self.assertTrue(os.path.isdir(self.pc('SaveData', 'Profile1')))
        before_restore = files_under(self.pc('SaveData'))
        self.assertEqual(self.run_tool('import-saves', '--dest', self.dest, '--restore', '--yes', adb=False), H.EXIT_OK)
        self.assertEqual(files_under(self.pc('SaveData', 'Profile0')),
                         {'footlong.base/Economy.json.gz': b'pc-slot1-economy',
                          'footlong.base/HubItemsAutosave.json.gz': b'pc-slot1-hub'})
        self.assertFalse(os.path.exists(self.pc('SaveData', 'Profile1')))   # was empty before the import
        self.assertEqual(files_under(self.pc('Vault')), {'Objects/PcOnly.json.gz': b'pc-vault'})
        self.assertEqual(len(self.backups()), 2)                               # the restore backed up first
        self.assertEqual(self.calls(), [])                                    # no headset needed
        # restoring again undoes the restore
        self.assertEqual(self.run_tool('import-saves', '--dest', self.dest, '--restore', '--yes', adb=False), H.EXIT_OK)
        self.assertEqual(files_under(self.pc('SaveData')), before_restore)
        self.assertEqual(len(self.backups()), 3)
        self.assertEqual(self.run_tool('import-saves', '--dest', self.dest, '--list-backups', adb=False), H.EXIT_OK)
        self.assertIn('restore', self.text)

    def test_restore_without_backup(self):
        self.assertEqual(self.run_tool('import-saves', '--dest', self.dest, '--restore', '--yes'), H.EXIT_NOTHING)

    def test_failed_pull_changes_nothing(self):
        before = files_under(self.dest)
        with mock.patch.object(H.Adb, 'pull', side_effect=H.Fail(H.EXIT_COPY, 'Copying failed')):
            self.assertEqual(self.run_tool('import-saves', '--dest', self.dest, '--yes'), H.EXIT_COPY)
        self.assertEqual(files_under(self.dest), before)
        self.assertIn('Nothing was changed', self.text)

    def test_interactive_menu(self):
        with mock.patch.object(H, 'IS_TTY', True):
            # menu: 2 import; headset slot [1]; PC slot [1]; vault? n; go ahead [Y]; menu: 5 quit; press Enter
            self.answers = ['2', '', '', 'n', '', '5', '']
            code = self.run_tool('--dest', self.dest)
        self.assertEqual(code, H.EXIT_OK)
        self.assertEqual(files_under(self.pc('SaveData', 'Profile0'))['footlong.base/Economy.json.gz'],
                         b'quest-slot1-economy')
        self.assertIn('Send your PC saves to the headset', self.text)
        self.assertIn('Put back the PC saves from before the last import', self.text)
        self.assertNotIn('Put back the headset', self.text)
        self.assertTrue(self.prompts[-1].strip().startswith('Press Enter to close'))

    # ---- the newer-save warning, headset -> PC
    def test_import_keeps_the_headsets_dates(self):
        self.assertEqual(self.run_tool('import-saves', '--dest', self.dest, '--yes'), H.EXIT_OK)
        self.assertEqual(int(os.path.getmtime(self.pc('SaveData', 'Profile0', 'footlong.base', 'Economy.json.gz'))),
                         T0 - 3600)
        self.assertNotIn('NEWER', self.text)
        # so the same import again finds nothing newer on the PC
        self.assertEqual(self.run_tool('import-saves', '--dest', self.dest, '--yes'), H.EXIT_OK)
        self.assertNotIn('NEWER', self.text)

    def test_newer_pc_save_needs_its_own_flag(self):
        set_age(self.pc('SaveData', 'Profile0'), 0)          # played on the PC after the headset's save
        before = files_under(self.dest)
        self.assertEqual(self.run_tool('import-saves', '--dest', self.dest, '--yes'), H.EXIT_CANCELED)
        self.assertIn('slot 1 on this PC is NEWER', self.text)
        self.assertIn('--replace-newer', self.text)
        self.assertEqual(files_under(self.dest), before)
        self.assertFalse([c for c in self.calls() if 'pull' in c])
        self.assertEqual(self.run_tool('import-saves', '--dest', self.dest, '--dry-run'), H.EXIT_OK)
        self.assertEqual(self.run_tool('import-saves', '--dest', self.dest, '--yes', '--replace-newer'), H.EXIT_OK)
        self.assertEqual(rd(self.pc('SaveData', 'Profile0', 'footlong.base', 'Economy.json.gz')), b'quest-slot1-economy')
        (b,) = self.backups()                                 # and the newer one is in the backup
        self.assertEqual(rd(os.path.join(self.pc('SaveBackups'), b, 'before', 'SaveData', 'Profile0', 'footlong.base',
                                         'Economy.json.gz')), b'pc-slot1-economy')

    def test_newer_pc_save_asked_with_default_no(self):
        set_age(self.pc('SaveData', 'Profile0'), 0)
        before = files_under(self.dest)
        with mock.patch.object(H, 'IS_TTY', True):
            self.answers = ['1', '1', 'n', '']                # slot, slot, vault no, the question: Enter = No
            self.assertEqual(self.run_tool('import-saves', '--dest', self.dest), H.EXIT_CANCELED)
            self.assertTrue(any('Replace the NEWER saves' in p and '[y/N]' in p for p in self.prompts), self.prompts)
            self.assertFalse(any('Go ahead?' in p for p in self.prompts))
            self.assertEqual(files_under(self.dest), before)
            self.answers = ['1', '1', 'n', 'y']
            self.assertEqual(self.run_tool('import-saves', '--dest', self.dest), H.EXIT_OK)
        self.assertEqual(rd(self.pc('SaveData', 'Profile0', 'footlong.base', 'Economy.json.gz')), b'quest-slot1-economy')

    def test_newer_vault_item_is_named(self):
        put(self.pc('Vault', 'Objects', 'MyGun.json.gz'), b'pc-vault-gun-newer')   # written now: newer than T0
        self.assertEqual(self.run_tool('import-saves', '--dest', self.dest, '--from-slot', '2', '--to-slot', '3',
                                       '--vault', '--yes'), H.EXIT_CANCELED)
        self.assertIn('1 file in the Vault', self.text)
        self.assertIn('MyGun.json.gz', self.text)
        self.assertEqual(rd(self.pc('Vault', 'Objects', 'MyGun.json.gz')), b'pc-vault-gun-newer')


class ExportTests(HeadsetTest):
    """PC -> headset"""

    def setUp(self):
        super().setUp()
        put(self.pc('SaveData', 'Profile0', 'footlong.base', 'Economy.json.gz'), b'pc-slot1-economy')
        put(self.pc('SaveData', 'Profile0', 'footlong.base', 'HubItemsAutosave.json.gz'), b'pc-slot1-hub')
        put(self.pc('SaveData', 'Profile2', 'footlong.base', 'Economy.json.gz'), b'pc-slot3-economy')
        put(self.pc('Vault', 'Objects', 'PcOnly.json.gz'), b'pc-vault')
        put(self.pc('Vault', 'Objects', 'MyGun.json.gz'), b'pc-vault-gun')
        put(self.pc('recomp_settings.json'), b'{}')
        set_age(self.dest, 0)                # the PC's saves are the newer ones here (headset: an hour old)

    def on_dev(self, *parts):
        return os.path.join(self.dev, *parts)

    def backups(self):
        d = self.pc('SaveBackups')
        return sorted(os.listdir(d)) if os.path.isdir(d) else []

    def assert_only_save_writes(self):
        """every changing command is one of the fixed forms, on a path inside the game's data folder"""
        for c in self.calls():
            if c[:1] == ['-s']:
                c = c[2:]
            self.assertIn(c[0], ('devices', 'shell', 'pull', 'push', 'connect', 'version'), c)
            if c[0] == 'push':
                self.assertTrue(c[2].startswith(DEV + '/.retubed_tmp/'), c)
            if c[0] == 'shell' and not c[1].startswith(ALLOWED_SHELL):
                self.assertRegex(c[1], r"^(mkdir -p|mv -f|rm -r|chmod 660|touch -m -d @\d+) '", c)
                self.assertNotIn('..', c[1])
                for path in __import__('shlex').split(c[1])[2:]:
                    if path.startswith('/'):
                        self.assertTrue(path.startswith(DEV + '/'), c)
                if c[1].startswith('rm'):
                    self.assertEqual(c[1], f"rm -r '{DEV}/.retubed_tmp'")

    def test_send_one_slot(self):
        pc_before = files_under(self.dest)
        self.assertEqual(self.run_tool('export-saves', '--dest', self.dest, '--yes'), H.EXIT_OK)
        self.assertEqual(files_under(self.on_dev('SaveData', 'Profile0')),
                         {'footlong.base/Economy.json.gz': b'pc-slot1-economy',
                          'footlong.base/HubItemsAutosave.json.gz': b'pc-slot1-hub'})     # replaced: Flags is gone
        self.assertEqual(files_under(self.on_dev('SaveData', 'Profile1')),
                         {'footlong.base/Economy.json.gz': b'quest-slot2-economy'})       # only the slot asked for
        self.assertEqual(files_under(self.on_dev('Vault')), {'Objects/MyGun.json.gz': b'quest-vault-gun'})
        self.assertFalse(os.path.exists(self.on_dev('.retubed_tmp')))
        self.assertFalse(os.path.exists(self.on_dev('recomp_settings.json')))            # PC settings stay on the PC
        self.assertEqual(int(os.path.getmtime(self.on_dev('SaveData', 'Profile0', 'footlong.base', 'Economy.json.gz'))), T0)
        (b,) = self.backups()
        self.assertEqual(files_under(os.path.join(self.pc('SaveBackups'), b, 'headset-before', 'SaveData', 'Profile0')),
                         {'footlong.base/Economy.json.gz': b'quest-slot1-economy',
                          'footlong.base/Flags.json.gz': b'quest-slot1-flags'})
        m = json.loads(rd(os.path.join(self.pc('SaveBackups'), b, 'backup.json')))
        self.assertEqual((m['state'], m['kind'], m['side']), ('done', 'export', 'headset'))
        after = files_under(self.dest)
        self.assertEqual({k: v for k, v in after.items() if not k.startswith('SaveBackups/')}, pc_before)
        self.assertIn('choose Slot 1', self.text)
        self.assertNotIn('NEWER', self.text)
        self.assert_only_save_writes()
        chmods = [c for c in self.calls() if c[-1].startswith('chmod 660 ')]
        self.assertEqual(len(chmods), 2, 'each sent file gets the mode of a save')

    def test_remap_into_empty_slot_and_vault_merge(self):
        self.assertEqual(self.run_tool('export-saves', '--dest', self.dest, '--from-slot', '3', '--to-slot', '3',
                                       '--vault', '--yes'), H.EXIT_OK)
        self.assertEqual(files_under(self.on_dev('SaveData', 'Profile2')), {'footlong.base/Economy.json.gz': b'pc-slot3-economy'})
        self.assertEqual(files_under(self.on_dev('SaveData', 'Profile0'))['footlong.base/Economy.json.gz'], b'quest-slot1-economy')
        self.assertEqual(files_under(self.on_dev('Vault')), {'Objects/MyGun.json.gz': b'pc-vault-gun',
                                                             'Objects/PcOnly.json.gz': b'pc-vault'})
        self.assert_only_save_writes()

    def test_send_then_put_back(self):
        before = files_under(self.dev)
        self.assertEqual(self.run_tool('export-saves', '--dest', self.dest, '--all', '--vault', '--yes'), H.EXIT_OK)
        self.assertTrue(os.path.isdir(self.on_dev('SaveData', 'Profile2')))
        self.assertEqual(self.run_tool('export-saves', '--dest', self.dest, '--list-backups', adb=False), H.EXIT_OK)
        self.assertIn('export', self.text)
        self.assertEqual(self.run_tool('export-saves', '--dest', self.dest, '--restore', '--yes'), H.EXIT_OK)
        self.assertEqual(files_under(self.dev), before)          # slot 3 was empty before: removed again
        self.assertEqual(len(self.backups()), 2)
        self.assert_only_save_writes()
        # the PC-side restore does not take a backup of headset saves for one of PC saves
        pc_before = files_under(self.pc('SaveData'))
        self.assertEqual(self.run_tool('import-saves', '--dest', self.dest, '--restore', '--yes', adb=False), H.EXIT_NOTHING)
        self.assertEqual(files_under(self.pc('SaveData')), pc_before)

    def test_newer_headset_save_needs_its_own_flag(self):
        set_age(self.pc('SaveData', 'Profile0'), 48)             # the PC save is two days old, the headset's an hour
        before = files_under(self.dev)
        self.assertEqual(self.run_tool('export-saves', '--dest', self.dest, '--yes'), H.EXIT_CANCELED)
        self.assertIn('slot 1 on the headset is NEWER', self.text)
        self.assertIn('--replace-newer', self.text)
        self.assertEqual(files_under(self.dev), before)
        self.assertFalse([c for c in self.calls() if 'push' in c or 'pull' in c])
        self.assertEqual(self.backups(), [])
        with mock.patch.object(H, 'IS_TTY', True):
            self.answers = ['1', '1', 'n', '']                    # Enter at the question = No
            self.assertEqual(self.run_tool('export-saves', '--dest', self.dest), H.EXIT_CANCELED)
            self.assertTrue(any('Replace the NEWER saves' in p and '[y/N]' in p for p in self.prompts), self.prompts)
        self.assertEqual(files_under(self.dev), before)
        self.assertEqual(self.run_tool('export-saves', '--dest', self.dest, '--yes', '--replace-newer'), H.EXIT_OK)
        self.assertEqual(files_under(self.on_dev('SaveData', 'Profile0'))['footlong.base/Economy.json.gz'], b'pc-slot1-economy')
        (b,) = self.backups()
        self.assertEqual(rd(os.path.join(self.pc('SaveBackups'), b, 'headset-before', 'SaveData', 'Profile0',
                                         'footlong.base', 'Economy.json.gz')), b'quest-slot1-economy')

    def test_refuses_while_the_game_runs_on_the_headset(self):
        self.state['running'] = True
        before = files_under(self.dev)
        self.assertEqual(self.run_tool('export-saves', '--dest', self.dest, '--yes'), H.EXIT_RUNNING)
        self.assertIn('open on the headset', self.text)
        self.assertEqual(files_under(self.dev), before)
        self.assert_read_only()
        self.assertEqual(self.run_tool('export-saves', '--dest', self.dest, '--dry-run'), H.EXIT_OK)

    def test_refuses_while_retubed_runs_or_game_missing(self):
        self.running = 'RETUBED.exe'
        self.assertEqual(self.run_tool('export-saves', '--dest', self.dest, '--yes'), H.EXIT_RUNNING)
        self.running = None
        self.state['installed'] = False
        self.assertEqual(self.run_tool('export-saves', '--dest', self.dest, '--yes'), H.EXIT_NOT_INSTALLED)
        self.assert_read_only()

    def test_dry_run_and_needs_yes(self):
        before = files_under(self.dev)
        self.assertEqual(self.run_tool('export-saves', '--dest', self.dest, '--all', '--vault', '--dry-run'), H.EXIT_OK)
        self.assertIn('PC slot 3', self.text)
        self.assert_read_only()
        self.assertEqual(self.run_tool('export-saves', '--dest', self.dest), H.EXIT_CANCELED)
        self.assertIn('--yes', self.text)
        self.assertEqual(files_under(self.dev), before)

    def test_failed_or_damaged_send_changes_nothing(self):
        before = files_under(self.dev)
        for flag in ('fail_push', 'corrupt_push'):
            self.state = dict(self.state, **{flag: ['HubItemsAutosave.json.gz']})
            self.assertEqual(self.run_tool('export-saves', '--dest', self.dest, '--yes'), H.EXIT_COPY)
            self.assertIn('Nothing was changed on the headset', self.text)
            self.assertEqual(files_under(self.dev), before)
            self.state.pop(flag)

    def test_time_is_set_when_push_does_not_keep_it(self):
        self.state['push_keeps_time'] = False
        self.assertEqual(self.run_tool('export-saves', '--dest', self.dest, '--yes'), H.EXIT_OK)
        self.assertEqual(int(os.path.getmtime(self.on_dev('SaveData', 'Profile0', 'footlong.base', 'Economy.json.gz'))), T0)

    def test_no_pc_saves(self):
        shutil.rmtree(self.pc('SaveData'))
        self.assertEqual(self.run_tool('export-saves', '--dest', self.dest, '--yes'), H.EXIT_NOTHING)
        self.assertIn('no saves on this PC', self.text)

    def test_only_fixed_writing_commands(self):
        a = H.Adb(self.adb, 'QUEST0001')
        for bad in (('rm', '-r', DEV + '/SaveData'), ('rm', '-rf', DEV + '/.retubed_tmp'), ('rm', '-r', '/sdcard'),
                    ('mv', '-f', DEV + '/SaveData/Profile0', '/sdcard/x'), ('mkdir', '-p', DEV + '/../x'),
                    ('mkdir', DEV + '/x'), ('touch', '-m', '-d', 'now', DEV + '/x'), ('chmod', '777', DEV + '/x'),
                    ('mv', '-f', DEV + '/a'), ('rm', '-r', DEV + '/.retubed_tmpx'), ('chmod', '777', DEV + '/x'),
                    ('chmod', '660', '/sdcard/x')):
            with self.assertRaises(AssertionError, msg=bad):
                a.shell_write(*bad)

    def test_menu_offers_send_and_put_back(self):
        with mock.patch.object(H, 'IS_TTY', True):
            # menu: 3 send; PC slot [1]; headset slot [1]; vault? n; go ahead [Y]; then 4 = put back headset; Y; 5 quit
            self.answers = ['3', '1', '1', 'n', '', '4', '', '5', '']
            before = files_under(self.dev)
            code = self.run_tool('--dest', self.dest)
        self.assertEqual(code, H.EXIT_OK)
        self.assertIn("Put back the headset's saves from before the last send", self.text)
        self.assertEqual(files_under(self.dev), before)
        self.assertEqual(len(self.backups()), 2)


class SwapTests(ExportTests):
    """two slots of the same side change places (the Saves page: a save dragged onto another slot of the same device)"""

    def test_pc_slots_change_places_and_can_be_put_back(self):
        before = files_under(self.pc('SaveData'))
        one, three = files_under(self.pc('SaveData', 'Profile0')), files_under(self.pc('SaveData', 'Profile2'))
        self.assertEqual(self.run_tool('swap-saves', '--side', 'pc', '--a', '1', '--b', '3', '--dest', self.dest, '--yes',
                                       adb=False), H.EXIT_OK)
        self.assertEqual(files_under(self.pc('SaveData', 'Profile0')), three)
        self.assertEqual(files_under(self.pc('SaveData', 'Profile2')), one)
        self.assertEqual(files_under(self.pc('Vault')), {'Objects/PcOnly.json.gz': b'pc-vault', 'Objects/MyGun.json.gz': b'pc-vault-gun'})
        self.assertEqual(self.calls(), [], 'the headset is not touched, not even looked for')
        (b,) = self.backups()
        self.assertEqual(json.loads(rd(os.path.join(self.pc('SaveBackups'), b, 'backup.json')))['kind'], 'swap')
        self.assertEqual(self.run_tool('import-saves', '--dest', self.dest, '--restore', '--yes', adb=False), H.EXIT_OK)
        self.assertEqual(files_under(self.pc('SaveData')), before)

    def test_pc_save_moves_into_an_empty_slot(self):
        one = files_under(self.pc('SaveData', 'Profile0'))
        self.assertEqual(self.run_tool('swap-saves', '--side', 'pc', '--a', '1', '--b', '2', '--dest', self.dest, '--yes',
                                       adb=False), H.EXIT_OK)
        self.assertEqual(files_under(self.pc('SaveData', 'Profile1')), one)
        self.assertFalse(os.path.exists(self.pc('SaveData', 'Profile0')))
        self.assertEqual(self.run_tool('swap-saves', '--side', 'pc', '--a', '2', '--b', '1', '--dest', self.dest, '--yes',
                                       adb=False), H.EXIT_OK)
        self.assertEqual(files_under(self.pc('SaveData', 'Profile0')), one)

    def test_pc_swap_refusals(self):
        before = files_under(self.dest)
        for args, code in ((('--a', '1', '--b', '1'), H.EXIT_USAGE), (('--a', '1', '--b', '4'), H.EXIT_USAGE)):
            self.assertEqual(self.run_tool('swap-saves', '--side', 'pc', *args, '--dest', self.dest, '--yes', adb=False), code)
        shutil.rmtree(self.pc('SaveData', 'Profile2'))
        only = files_under(self.dest)
        self.assertEqual(self.run_tool('swap-saves', '--side', 'pc', '--a', '2', '--b', '3', '--dest', self.dest, '--yes',
                                       adb=False), H.EXIT_NOTHING)
        self.assertEqual(self.run_tool('swap-saves', '--side', 'pc', '--a', '1', '--b', '3', '--dest', self.dest, adb=False),
                         H.EXIT_CANCELED, 'without --yes and without a person to ask')
        self.running = 'RETUBED.exe'
        self.assertEqual(self.run_tool('swap-saves', '--side', 'pc', '--a', '1', '--b', '3', '--dest', self.dest, '--yes',
                                       adb=False), H.EXIT_RUNNING)
        self.assertEqual(files_under(self.dest), only)
        self.assertNotEqual(before, only)

    def test_headset_slots_change_places_and_can_be_put_back(self):
        before = files_under(self.dev)
        one, two = files_under(self.on_dev('SaveData', 'Profile0')), files_under(self.on_dev('SaveData', 'Profile1'))
        pc_before = files_under(self.pc('SaveData'))
        self.assertEqual(self.run_tool('swap-saves', '--side', 'headset', '--a', '1', '--b', '2', '--dest', self.dest, '--yes'),
                         H.EXIT_OK)
        self.assertEqual(files_under(self.on_dev('SaveData', 'Profile0')), two)
        self.assertEqual(files_under(self.on_dev('SaveData', 'Profile1')), one)
        self.assertFalse(os.path.exists(self.on_dev('.retubed_tmp')))
        self.assertEqual(files_under(self.pc('SaveData')), pc_before)
        self.assert_only_save_writes()
        self.assertFalse([c for c in self.calls() if 'push' in c], 'moved on the headset, nothing sent')
        (b,) = self.backups()
        self.assertEqual(rd(os.path.join(self.pc('SaveBackups'), b, 'headset-before', 'SaveData', 'Profile1', 'footlong.base',
                                         'Economy.json.gz')), b'quest-slot2-economy')
        self.assertEqual(self.run_tool('export-saves', '--dest', self.dest, '--restore', '--yes'), H.EXIT_OK)
        self.assertEqual(files_under(self.dev), before)

    def test_headset_save_moves_into_an_empty_slot_and_back(self):
        two = files_under(self.on_dev('SaveData', 'Profile1'))
        self.assertEqual(self.run_tool('swap-saves', '--side', 'headset', '--a', '2', '--b', '3', '--dest', self.dest, '--yes'),
                         H.EXIT_OK)
        self.assertEqual(files_under(self.on_dev('SaveData', 'Profile2')), two)
        self.assertFalse(os.path.exists(self.on_dev('SaveData', 'Profile1')))
        self.assertEqual(self.run_tool('swap-saves', '--side', 'headset', '--a', '2', '--b', '3', '--dest', self.dest, '--yes'),
                         H.EXIT_OK)
        self.assertEqual(files_under(self.on_dev('SaveData', 'Profile1')), two)
        self.assert_only_save_writes()

    def test_headset_swap_refuses_while_the_game_runs_there(self):
        before = files_under(self.dev)
        self.state['running'] = True
        self.assertEqual(self.run_tool('swap-saves', '--side', 'headset', '--a', '1', '--b', '2', '--dest', self.dest, '--yes'),
                         H.EXIT_RUNNING)
        self.assertEqual(files_under(self.dev), before)
        self.assertEqual(self.backups(), [])


class VentureTests(ExportTests):
    """saves of the game in the Venture emulator on this PC -> the PC's saves folder"""

    def setUp(self):
        super().setUp()
        self.vroot = os.path.join(self.tmp, 'Local', 'Venture')
        self.vfiles = os.path.join(self.vroot, 'data', 'users', '1234567890', 'com.rustltd.h3vr2', 'external-data', 'files')
        put(os.path.join(self.vfiles, 'SaveData', 'Profile0', 'footlong.base', 'Economy.json.gz'), b'venture-slot1')
        put(os.path.join(self.vfiles, 'SaveData', 'Profile1', 'footlong.base', 'Economy.json.gz'), b'venture-slot2')
        put(os.path.join(self.vfiles, 'Vault', 'Objects', 'MyGun.json.gz'), b'venture-gun')
        set_age(self.vfiles, 5)                                   # older than the PC's saves (now)
        p = mock.patch.dict(os.environ, {'RETUBED_VENTURE_ROOT': self.vroot})
        p.start()
        self.addCleanup(p.stop)

    def test_found_by_itself_and_by_any_folder_of_it(self):
        self.assertEqual(H.venture_folders(), [self.vfiles])
        for named in (self.vroot, os.path.dirname(os.path.dirname(os.path.dirname(self.vfiles))), self.vfiles,
                      os.path.join(self.vfiles, 'SaveData')):
            self.assertEqual(H.venture_folders(named), [self.vfiles], named)
        self.assertEqual(H.venture_folders(os.path.join(self.tmp, 'nothing')), [])
        with mock.patch.dict(os.environ, {'RETUBED_VENTURE_ROOT': '', 'LOCALAPPDATA': os.path.join(self.tmp, 'Local')}):
            self.assertEqual(H.venture_folders(), [self.vfiles], 'the usual place: %LOCALAPPDATA%\\Venture')
        self.assertEqual(self.run_tool('saves-json', '--dest', self.dest), H.EXIT_OK)
        v = json.loads(self.text)['venture']
        self.assertEqual({k: v[k] for k in ('found', 'folder', 'looked', 'slots')},
                         {'found': True, 'folder': self.vfiles, 'looked': [self.vroot], 'slots': [1, 2]})
        # the Saves page's Venture row: a card per slot, and the build of the game Venture has (none installed here)
        self.assertEqual([(c['slot'], c['empty']) for c in v['cards']], [(1, False), (2, False), (3, True)])
        self.assertIsNone(v['build'])
        os.makedirs(os.path.join(self.vroot, 'games', H.PACKAGE, '200596'))
        self.assertEqual(H.venture_build(), '200596')

    def test_only_empty_fills_the_free_slot_and_replaces_nothing(self):
        before = files_under(self.vroot)
        one = files_under(self.pc('SaveData', 'Profile0'))
        self.assertEqual(self.run_tool('import-venture', '--only-empty', '--vault', '--dest', self.dest, '--yes', adb=False),
                         H.EXIT_OK)
        self.assertEqual(files_under(self.pc('SaveData', 'Profile1')), {'footlong.base/Economy.json.gz': b'venture-slot2'})
        self.assertEqual(files_under(self.pc('SaveData', 'Profile0')), one, 'the slot that held a save is as it was')
        self.assertEqual(rd(self.pc('Vault', 'Objects', 'MyGun.json.gz')), b'pc-vault-gun', 'the PC has a Vault: not merged')
        self.assertEqual(files_under(self.vroot), before, 'Venture is only read')
        self.assertEqual(self.calls(), [], 'no headset involved')
        self.assertEqual(self.run_tool('import-venture', '--only-empty', '--dest', self.dest, '--yes', adb=False), H.EXIT_NOTHING)
        self.assertEqual(self.run_tool('import-saves', '--dest', self.dest, '--restore', '--yes', adb=False), H.EXIT_OK)
        self.assertFalse(os.path.exists(self.pc('SaveData', 'Profile1')), 'undone: the slot is empty again')

    def test_all_asks_before_replacing_a_newer_save(self):
        pc_before = files_under(self.pc('SaveData'))
        self.assertEqual(self.run_tool('import-venture', '--all', '--dest', self.dest, '--yes', adb=False), H.EXIT_CANCELED)
        self.assertIn('slot 1 on this PC is NEWER', self.text)
        self.assertEqual(files_under(self.pc('SaveData')), pc_before)
        self.assertEqual(self.run_tool('import-venture', '--all', '--vault', '--dest', self.dest, '--yes', '--replace-newer',
                                       adb=False), H.EXIT_OK)
        self.assertEqual(files_under(self.pc('SaveData', 'Profile0')), {'footlong.base/Economy.json.gz': b'venture-slot1'})
        self.assertEqual(rd(self.pc('Vault', 'Objects', 'MyGun.json.gz')), b'venture-gun')
        self.assertEqual(rd(self.pc('Vault', 'Objects', 'PcOnly.json.gz')), b'pc-vault', 'the Vault is merged')
        (b,) = self.backups()
        self.assertEqual(rd(os.path.join(self.pc('SaveBackups'), b, 'before', 'SaveData', 'Profile0', 'footlong.base',
                                         'Economy.json.gz')), b'pc-slot1-economy')

    def test_nothing_in_venture_and_game_running(self):
        self.running = 'RETUBED.exe'
        self.assertEqual(self.run_tool('import-venture', '--only-empty', '--dest', self.dest, '--yes', adb=False), H.EXIT_RUNNING)
        self.running = None
        shutil.rmtree(self.vroot)
        self.assertEqual(self.run_tool('import-venture', '--all', '--dest', self.dest, '--yes', adb=False), H.EXIT_NOTHING)
        self.assertIn('No saves of the game were found in Venture', self.text)


class SlotCardTests(HeadsetTest):
    """what the save manager window shows on a slot card (saves-json)"""

    def save(self, root, name, data):
        import gzip
        put(os.path.join(root, 'footlong.base', name + '.json.gz'),
            gzip.compress(json.dumps({'Version': 0, 'Data': data}).encode('utf-8')))

    def fill(self, root, xp=55969, seconds=92339.2, run=None):
        self.save(root, 'PlayStats', {'PlaytimeSeconds': seconds, 'Kills': {}})
        self.save(root, 'Experience', {'Experience': xp})
        self.save(root, 'Lessons', {'CompletedLessons': ['a', 'b', 'c']})
        self.save(root, 'WorkOrders', {'CompletedWorkOrdersRefs': ['x', 'y'], 'SeenWorkOrdersRefs': ['x', None]})
        self.save(root, 'FacilityRunInProgress', {'run': run})

    def test_the_numbers_of_the_games_own_card(self):
        d = os.path.join(self.tmp, 'slot')
        self.fill(d)
        # XP 55,969 is level 21 (level n starts at 125 n (n-1): 52,500 and 57,750); 92,339 s is 25:38
        self.assertEqual(H.slot_stats(d), {'xp': 55969, 'level': 21, 'certifications': 3, 'work_orders': 2,
                                           'playtime': '25:38', 'run_in_progress': False})
        for xp, level in ((0, 1), (249, 1), (250, 2), (749, 2), (750, 3), (52500, 21), (57750, 22)):
            self.fill(d, xp=xp)
            self.assertEqual(H.slot_stats(d)['level'], level, xp)
        self.fill(d, seconds=3599, run={'seed': 1})
        self.assertEqual((H.slot_stats(d)['playtime'], H.slot_stats(d)['run_in_progress']), ('0:59', True))
        os.remove(os.path.join(d, 'footlong.base', 'PlayStats.json.gz'))
        self.assertIsNone(H.slot_stats(d), 'no PlayStats: the game says "New game"')
        self.assertIsNone(H.slot_stats(os.path.join(self.tmp, 'nowhere')))

    def test_both_sides_as_json(self):
        self.fill(self.pc('SaveData', 'Profile1'), xp=250)
        self.fill(os.path.join(self.dev, 'SaveData', 'Profile0'), xp=750)
        before = files_under(self.dev)
        self.assertEqual(self.run_tool('saves-json', '--dest', self.dest), H.EXIT_OK)
        doc = json.loads(self.text)                       # nothing but the document is printed
        self.assertEqual([s['empty'] for s in doc['pc']['slots']], [True, False, True])
        self.assertEqual(doc['pc']['slots'][1]['stats']['level'], 2)
        hs = doc['headset']
        self.assertTrue(hs['connected'] and hs['installed'] and hs['supported'] and not hs['game_running'])
        self.assertEqual([s['empty'] for s in hs['slots']], [False, False, True])
        self.assertEqual(hs['slots'][0]['stats']['level'], 3)
        self.assertIsNone(hs['slots'][1]['stats'], 'a slot with files but no PlayStats')
        self.assertEqual(hs['vault_files'], 1)
        self.assertEqual(doc['backups'], {'pc': False, 'headset': False, 'venture': False})
        self.assertEqual(files_under(self.dev), before)
        self.assert_read_only()

    def test_json_without_a_headset(self):
        self.state['devices'] = []
        self.assertEqual(self.run_tool('saves-json', '--dest', self.dest), H.EXIT_OK)
        doc = json.loads(self.text)
        self.assertFalse(doc['headset']['connected'])
        self.assertTrue(doc['headset']['message'])
        self.assertEqual(len(doc['pc']['slots']), 3)


class DestinationTests(HeadsetTest):
    def ns(self, **kw):
        import argparse
        return argparse.Namespace(**dict(dict(dest=None, game_folder=None), **kw))

    def test_default_is_locallow(self):
        d, why, _ = H.choose_dest(self.ns())
        self.assertEqual(d, os.path.join(self.tmp, 'LocalLow', 'RETUBED', 'RETUBED'))
        self.assertIn('usual place', why)

    def test_launcher_variable(self):
        with mock.patch.dict(os.environ, {'RECOMPLAUNCHER_DATA': os.path.join(self.tmp, 'rl')}):
            d, why, _ = H.choose_dest(self.ns())
            self.assertEqual(d, os.path.join(self.tmp, 'rl', 'userdata'))
            self.assertEqual(H.data_dir(), os.path.join(self.tmp, 'rl'))
            d, why, _ = H.choose_dest(self.ns(dest=os.path.join(self.tmp, 'x')))   # --dest wins
            self.assertEqual(d, os.path.join(self.tmp, 'x'))

    def test_game_folder(self):
        inst = os.path.join(self.tmp, 'RecompLauncher', 'RETUBED')
        os.makedirs(os.path.join(inst, 'recompdata', 'game'))
        d, why, _ = H.choose_dest(self.ns(game_folder=inst))
        self.assertEqual(d, os.path.join(inst, 'recompdata', 'userdata'))
        with self.assertRaises(H.Fail):
            H.choose_dest(self.ns(game_folder=os.path.join(self.tmp, 'empty')))


class UsbLinkTests(unittest.TestCase):
    def test_names_the_generation(self):
        self.assertEqual(H.describe_usb({'speed': 'super', 'can': 'super'}), ['USB connection: USB 3 (3.2 Gen 1), up to 5 Gbit/s.'])
        self.assertEqual(H.describe_usb({'speed': 'super+', 'can': 'super+'})[0],
                         'USB connection: USB 3 (3.2 Gen 2 or faster), up to 10 Gbit/s or more.')

    def test_usb2_link_of_a_usb3_headset_says_how_to_go_faster(self):
        lines = H.describe_usb({'speed': 'high', 'can': 'super'})
        self.assertEqual(lines[0], 'USB connection: USB 2.0, up to 480 Mbit/s.')
        self.assertIn('USB 3 cable', lines[1])
        self.assertEqual(len(H.describe_usb({'speed': 'high', 'can': 'high'})), 1, 'nothing to gain: no advice')

    def test_unknown_link_says_nothing(self):
        self.assertEqual(H.describe_usb(None), [])
        self.assertIsNone(H.usb_link('192.168.1.20:5555'), 'a network connection has no USB link')
        self.assertIsNone(H.usb_link('NO-SUCH-SERIAL-0000'))

    def test_rate_and_time(self):
        self.assertEqual(H.rate_text(590_000_000, 10), '59.0 MB/s')
        self.assertEqual(H.rate_text(0, 10), '')
        self.assertEqual(H.rate_text(5, 0), '')
        self.assertEqual(H.took(47.2), '47 s')
        self.assertEqual(H.took(125), '2 min 05 s')


class GameRunningTests(unittest.TestCase):
    def test_only_the_player_counts(self):
        with tempfile.TemporaryDirectory() as t:
            release, game = os.path.join(t, 'release'), os.path.join(t, 'release', 'recompdata', 'game')
            os.makedirs(os.path.join(game, 'RETUBED_Data'))
            with mock.patch.object(H.os, 'name', 'nt'):
                with mock.patch.object(H, '_process_paths', lambda names: [os.path.join(release, 'RETUBED.exe')]):
                    self.assertIsNone(H.game_running())          # the setup step / start wrapper alone
                with mock.patch.object(H, '_process_paths', lambda names: [os.path.join(release, 'RETUBED.exe'),
                                                                           os.path.join(game, 'RETUBED.exe')]):
                    self.assertEqual(H.game_running(), 'RETUBED.exe')


if __name__ == '__main__':
    unittest.main()
