"""recomp/release/gui.py: the commands behind RETUBED.exe's window, with the fake adb, the fake rl_build.py and the
local release page of the other tests. Nothing here opens a window or starts the game."""
import hashlib
import json
import os
import time
import shutil
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'release')))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..')))
os.environ.setdefault('RETUBED_CRASHES', os.path.join(HERE, 'no_crash_reports_in_tests'))   # never this PC's own
os.environ.setdefault('RETUBED_VR_LOGS', os.path.join(HERE, 'no_vr_app_logs_in_tests'))    # nor its VR apps' logs
import gui as G  # noqa: E402
import headset as H  # noqa: E402
import rl_build as RB  # noqa: E402
import test_first_run as TF  # noqa: E402  (its fixture: a headset, a build step)
import test_headset as TH  # noqa: E402
import test_rl_release as TR  # noqa: E402  (HeldLock: another RETUBED holding the data folder, snapshot)
import test_update_delta as TD  # noqa: E402  (make_release, zip_tree)

FR, U = G.FR, G.U


class GuiTest(TF.FirstRunTest):
    def setUp(self):
        super().setUp()
        p = mock.patch.dict(os.environ, {'RETUBED_VENTURE_ROOT': os.path.join(self.tmp, 'no Venture here')})
        p.start()
        self.addCleanup(p.stop)
        for obj, name in ((H, 'say'), (H, 'progress_line'), (U, 'say'), (U, 'show_progress')):
            p = mock.patch.object(obj, name, getattr(obj, name))        # gui.py replaces them: put back afterwards
            p.start()
            self.addCleanup(p.stop)

    def run_cmd(self, *argv):
        with open(os.path.join(self.tmp, 'adb_state.json'), 'w', encoding='utf-8') as f:
            json.dump(self.dev_state, f)
        calls = self.build_calls() if os.path.exists(self.build_state) else []
        with open(self.build_state, 'w', encoding='utf-8') as f:
            json.dump({'modes': list(self.modes), 'calls': calls}, f)
        if os.path.exists(self.adb_log):
            os.remove(self.adb_log)
        out = []
        with mock.patch.object(G, 'OUT', out):
            code = G.main(list(argv) + ['--data', self.data])
        self.events = out
        self.assertEqual(out[-1]['e'], 'result', out)
        self.assertEqual(out[-1]['code'], code)
        json.dumps(out)                                 # everything said is plain JSON
        return out[-1]

    def texts(self, kind='line'):
        return [e['text'] for e in self.events if e['e'] == kind]

    # ---- status
    def test_status_of_a_new_folder(self):
        os.remove(os.path.join(self.data, 'update', U.SETTINGS))
        r = self.run_cmd('status')
        self.assertTrue(r['ok'])
        self.assertEqual((r['built'], r['stale'], r['files'], r['accepted']), (False, False, None, False))
        self.assertEqual(r['updates'], {'asked': False, 'on': False, 'last_check': 0.0, 'offer': None})
        self.assertEqual(r['release']['game_build'], 'v200584')
        self.assertIn('need_gb', r['space'])

    def test_status_says_when_this_pc_has_less_than_16_gb(self):
        for low in (True, False):
            with mock.patch.object(RB, 'low_memory', lambda: low):
                self.assertIs(self.run_cmd('status')['low_memory'], low)

    def test_the_low_memory_warning_is_the_same_in_the_window(self):
        line = 'Warning: system memory is less than 16 GB. Build times may be extended.'
        self.assertEqual(RB.LOW_MEMORY_LINE, line)
        with open(os.path.join(HERE, '..', 'release', 'launcher', 'Retubed.cs'), encoding='utf-8') as f:
            cs = f.read()
        self.assertIn(f'Lang.T("LauncherText.LowMemory", "{line}")', cs)
        # on the build page, under its text, when status says so (the first build and a build after an update)
        self.assertIn('Get(st, "low_memory", false) ? LauncherText.LowMemory : null', cs)

    def built_by(self, release_id):
        game = os.path.join(self.data, 'game')
        TH.put(os.path.join(game, FR.RB.STAMP), json.dumps({'release_id': release_id}).encode())
        TH.put(os.path.join(game, 'recomp_player.json'), b'{}')

    def test_status_after_an_update(self):
        app = os.path.join(self.tmp, 'app')
        TH.put(os.path.join(app, 'release.json'), json.dumps({'version': '9.9.9', 'build_id': 'new-id'}).encode())
        self.built_by('new-id')
        with mock.patch.object(FR, 'APP', app):
            r = self.run_cmd('status')
            self.assertEqual((r['built'], r['stale'], r['release']['version']), (True, False, '9.9.9'))
            self.built_by('old-id')
            r = self.run_cmd('status')
            self.assertEqual((r['built'], r['stale'], r['files'], r['accepted']), (True, True, None, False))
            # files picked on the PC for the earlier build are not offered for the new one; the copied ones are
            mine = os.path.join(self.tmp, 'mine')
            apk, hdog = self.own_files(mine)
            FR.Setup(self.data).save_state(files={'apk': apk, 'content': hdog})
            self.assertIsNone(self.run_cmd('status')['files'])
            # files chosen with THIS release (venture and pick stamp them) are used, though the game here is still
            # the earlier release's: 0.2.15 dropped them, and a build after an update said the files were missing
            FR.Setup(self.data).save_state(files={'apk': apk, 'content': hdog, 'release': 'new-id'})
            f = self.run_cmd('status')['files']
            self.assertEqual((f['apk'], f['content'], f['how']), (apk, hdog, 'picked'))
            FR.Setup(self.data).save_state(files={'apk': apk, 'content': hdog, 'release': 'old-id'})
            self.assertIsNone(self.run_cmd('status')['files'])
            TF.FlowTests.ready_files(self)
            TH.put(os.path.join(self.data, 'update', U.ACCEPTED), json.dumps({'build_id': 'new-id'}).encode())
            r = self.run_cmd('status')
            self.assertEqual((r['files']['how'], r['accepted']), ('copied', True))

    def test_status_names_a_newer_release_and_starts_the_look_when_due(self):
        app = os.path.join(self.tmp, 'app')
        TH.put(os.path.join(app, 'release.json'), json.dumps({'version': '0.2.2', 'build_id': 'a', 'built': '2026-12-01',
                                                               'game_build': 'v200584'}).encode())
        offer = {'version': '0.3.0', 'build_id': 'b', 'built': '2026-12-11', 'game_build': 'v200700',
                 'notes': ['Faster.', 'Nicer.']}
        U.write_json(os.path.join(self.data, 'update', U.OFFER), offer)
        spawned = []
        with mock.patch.object(FR, 'APP', app), mock.patch.object(U, 'spawn_check', spawned.append):
            r = self.run_cmd('status', '--start')
            self.assertEqual(r['updates']['offer'], {'version': '0.3.0', 'have': '0.2.2', 'notes': ['Faster.', 'Nicer.'],
                                                      'game_build': 'v200700', 'needs_quest': True})
            self.assertEqual(len(spawned), 1)
            U.save_settings(self.data, check=False)
            r = self.run_cmd('status', '--start')
            self.assertEqual((r['updates']['on'], r['updates']['offer'], len(spawned)), (False, None, 1))

    # ---- the game files
    def test_quest_copies_the_files_and_the_saves(self):
        r = self.run_cmd('quest', '--saves', '--adb', self.adb, '--updates', 'off')
        self.assertTrue(r['ok'], self.events)
        apk, hdog = self.game_files()
        self.assertEqual((r['apk'], r['content']), (apk, hdog))
        self.assertEqual(TH.rd(hdog), self.hdog)
        self.assertTrue(H.game_files_ready(os.path.join(self.data, 'game_files')))
        self.assertEqual(TH.rd(os.path.join(self.locallow, 'SaveData', 'Profile0', 'footlong.base', 'Economy.json.gz')),
                         b'quest-slot1')
        self.assertIn(G.T('note_quest_saves'), self.texts('note'))
        self.assertTrue(any('Quest 3' in t for t in self.texts()))
        self.assertIs(U.settings(self.data)['check'], False)
        self.assertEqual(self.run_cmd('status')['files']['how'], 'copied')
        self.assertEqual(self.run_cmd('status')['saves'], 'imported')
        self.stop_server.assert_called()
        for c in self.adb_calls():
            c = c[2:] if c[:1] == ['-s'] else c
            self.assertIn(c[0], ('devices', 'shell', 'pull'), c)

    def test_quest_without_saves_option_leaves_the_saves(self):
        r = self.run_cmd('quest', '--adb', self.adb)
        self.assertTrue(r['ok'], self.events)
        self.assertFalse(os.path.exists(self.locallow))
        self.assertEqual(r['addons'], [])            # no pre-order pack on this Quest: the window asks

    def test_quest_with_another_game_build_copies_nothing(self):
        self.dev_state['versionCode'] = 210001
        r = self.run_cmd('quest', '--saves', '--adb', self.adb)
        self.assertFalse(r['ok'])
        self.assertEqual((r['why'], r['code']), ('game', H.EXIT_BUILD))
        self.assertIn('NEWER', ' '.join(r['lines']))
        self.assertTrue(r['lines'][0].startswith(G.T('quest_game') + 'installed'))
        self.assertEqual([c for c in self.adb_calls() if 'pull' in c], [])
        self.assertFalse(os.path.exists(self.locallow))

    def test_quest_without_a_headset_says_how_to_connect(self):
        self.dev_state['devices'] = []
        r = self.run_cmd('quest', '--adb', self.adb)
        self.assertFalse(r['ok'])
        self.assertEqual(r['why'], 'headset')
        self.assertEqual(r['lines'][0], 'No headset found.')
        self.assertTrue(any('Developer mode' in ln for ln in r['lines']))

    def test_pick_a_folder_or_one_file(self):
        mine = os.path.join(self.tmp, 'my files')
        apk, hdog = self.own_files(mine)
        r = self.run_cmd('pick', '--path', f'"{mine}"')
        self.assertEqual((r['ok'], r['apk'], r['content']), (True, apk, hdog))
        self.assertEqual(self.run_cmd('status')['files'], {'apk': apk, 'content': hdog, 'how': 'picked'})
        r = self.run_cmd('pick', '--path', apk)             # the other file is found beside it
        self.assertEqual((r['ok'], r['content']), (True, hdog))
        empty = os.path.join(self.tmp, 'empty')
        os.makedirs(empty)
        r = self.run_cmd('pick', '--path', empty)
        self.assertFalse(r['ok'])
        self.assertIn(r['lines'][0], (G.T('pick_no_apk', name=H.APK_NAME), G.T('pick_no_content', name=H.CONTENT_NAME)))
        r = self.run_cmd('pick', '--path', os.path.join(self.tmp, 'nothing here'))
        self.assertTrue(r['lines'][0].startswith(G.TEXT['pick_nothing'][1].split('{path}')[0]), r['lines'])

    def test_venture_saves_come_over_with_the_setup_into_empty_slots_only(self):
        vroot = os.path.join(self.tmp, 'Venture')
        vfiles = os.path.join(vroot, 'data', 'users', '42', H.PACKAGE, 'external-data', 'files')
        TH.put(os.path.join(vfiles, 'SaveData', 'Profile0', 'footlong.base', 'Economy.json.gz'), b'venture-slot1')
        TH.put(os.path.join(vfiles, 'SaveData', 'Profile2', 'footlong.base', 'Economy.json.gz'), b'venture-slot3')
        with mock.patch.dict(os.environ, {'RETUBED_VENTURE_ROOT': vroot}):
            self.assertTrue(self.run_cmd('status')['venture'])
            # from the Quest: its slot 1 comes first; Venture fills slot 3 and leaves slot 1 alone
            r = self.run_cmd('quest', '--saves', '--adb', self.adb)
            self.assertTrue(r['ok'], self.events)
            self.assertEqual(TH.rd(os.path.join(self.locallow, 'SaveData', 'Profile0', 'footlong.base', 'Economy.json.gz')),
                             b'quest-slot1')
            self.assertEqual(TH.rd(os.path.join(self.locallow, 'SaveData', 'Profile2', 'footlong.base', 'Economy.json.gz')),
                             b'venture-slot3')
            self.assertIn(G.T('note_venture_saves'), self.texts('note'))
            # files on the PC, no Quest: the same, when the box is checked
            shutil.rmtree(self.locallow)
            mine = os.path.join(self.tmp, 'mine')
            self.own_files(mine)
            self.run_cmd('pick', '--path', mine)
            self.assertFalse(os.path.exists(self.locallow), 'not without --saves')
            self.run_cmd('pick', '--path', mine, '--saves')
            self.assertEqual(TH.rd(os.path.join(self.locallow, 'SaveData', 'Profile0', 'footlong.base', 'Economy.json.gz')),
                             b'venture-slot1')
        self.assertFalse(self.run_cmd('status')['venture'])

    def test_a_folder_path_too_long_for_the_build_is_said_at_once(self):
        deep = os.path.join(self.tmp, 'RETUBED-v0.2.6-Windows-x64', 'RETUBED-v0.2.6-Windows-x64', 'x' * 40, 'recompdata')
        with mock.patch.dict(os.environ, {'RETUBED_LONG_PATHS': '0'}):
            p = G.path_room(deep)
            self.assertTrue(p['long'])
            self.assertEqual(p['folder'], os.path.dirname(deep), 'the RETUBED folder is the one to move')
            self.assertEqual(p['length'], len(os.path.dirname(deep)))
            self.assertEqual(p['most'], 51)
            self.assertFalse(G.path_room(r'C:\RETUBED\recompdata')['long'])
            # exactly the build's own limit: the longest folder the first page lets pass is the longest the build takes
            ok = 'C:\\' + 'a' * (p['most'] - 3)
            self.assertFalse(G.path_room(os.path.join(ok, 'recompdata'))['long'])
            self.assertLessEqual(len(os.path.join(ok, 'recompdata', 'cache', 'work')) + 1 + RB.WORK_PATH_TAIL, RB.MAX_PATH)
            self.assertTrue(G.path_room(os.path.join(ok + 'a', 'recompdata'))['long'])
        with mock.patch.dict(os.environ, {'RETUBED_LONG_PATHS': '1'}):
            self.assertFalse(G.path_room(deep)['long'], 'Windows long paths on: no limit')

    def test_look_for_the_pre_order_pack_later(self):
        # a game set up from files on this PC, without the pack
        mine = os.path.join(self.tmp, 'mine')
        self.own_files(mine)
        self.assertTrue(self.run_cmd('pick', '--path', mine)['ok'])
        content = self.run_cmd('status')['files']['content']
        name = 'footlong.preorder_meta.hdog'
        pack = b'HDOG\0the pre-order pack'
        pins = {name: dict(H.ADDONS[name], sha256=hashlib.sha256(pack).hexdigest())}
        with mock.patch.dict(H.ADDONS, pins):
            # nowhere to be found: said, nothing changes
            r = self.run_cmd('addons', '--adb', self.adb)
            self.assertTrue(r['ok'], self.events)
            self.assertEqual((r['have'], r['new'], r['rebuild']), ([], [], False))
            self.assertTrue(set(r['lines']) & {G.T('dlc_in_venture'), G.T('dlc_not_in_venture'), G.T('dlc_no_venture_game')},
                            r['lines'])
            # Venture has it now (beside its own content file): copied beside ours, and a build would add it
            vroot = os.path.join(self.tmp, 'Venture')
            self.own_files(os.path.join(vroot, 'games', H.PACKAGE, '200596'))
            with mock.patch.dict(os.environ, {'RETUBED_VENTURE_ROOT': vroot}):
                vcontent = H.venture_game_files()[1]
                TH.put(os.path.join(os.path.dirname(vcontent), name), b'HDOG\0another version of it')
                r = self.run_cmd('addons', '--adb', self.adb)
                self.assertEqual((r['have'], r['new']), ([], []), 'a file that is not the pinned one is left out')
                TH.put(os.path.join(os.path.dirname(vcontent), name), pack)
                r = self.run_cmd('addons', '--adb', self.adb)
                self.assertEqual((r['have'], r['new']), (['the pre-order pack'], ['the pre-order pack']))
                self.assertFalse(r['rebuild'], 'not built yet: the first build takes it along')
                self.assertEqual(TH.rd(os.path.join(self.data, 'addons', name)), pack, "RETUBED's own folder")
                self.assertFalse(os.path.exists(os.path.join(os.path.dirname(content), name)), 'the game files folder is only read')
                self.assertEqual(TH.rd(os.path.join(os.path.dirname(vcontent), name)), pack, 'Venture keeps its own')
                self.assertEqual(self.run_cmd('status')['addons'], ['the pre-order pack'])
                self.assertEqual([x[0] for x in RB.addons_beside(content, os.path.join(self.data, 'addons'))], [name])
                # again: it is here already
                r = self.run_cmd('addons', '--adb', self.adb)
                self.assertEqual((r['have'], r['new']), (['the pre-order pack'], []))
        self.assertEqual([f for f in os.listdir(os.path.join(self.data, 'addons')) if f.endswith('.part')], [])

    def test_the_pre_order_pack_chosen_by_hand_before_the_game_files(self):
        name = 'footlong.preorder_meta.hdog'
        pack = b'HDOG\0the pre-order pack'
        mine = os.path.join(self.tmp, 'somewhere')
        TH.put(os.path.join(mine, name), pack)
        TH.put(os.path.join(mine, 'other.hdog'), pack)
        with mock.patch.dict(H.ADDONS, {name: dict(H.ADDONS[name], sha256=hashlib.sha256(pack).hexdigest())}):
            r = self.run_cmd('addons', '--file', os.path.join(mine, 'other.hdog'))
            self.assertFalse(r['ok'])
            self.assertIn(G.TEXT['dlc_wrong_file'][1].split('{file}')[1].split('{names}')[0], r['lines'][0])
            r = self.run_cmd('addons', '--file', os.path.join(mine, name))
            self.assertTrue(r['ok'], self.events)
            self.assertEqual((r['have'], r['new'], r['rebuild']), (['the pre-order pack'], ['the pre-order pack'], False))
            self.assertEqual(TH.rd(os.path.join(self.data, 'addons', name)), pack)
            self.assertEqual(self.run_cmd('status')['addons'], ['the pre-order pack'])
        # another version of the file: refused, and what is there stays
        TH.put(os.path.join(mine, name), b'HDOG\0changed')
        with mock.patch.dict(H.ADDONS, {name: dict(H.ADDONS[name], sha256=hashlib.sha256(pack).hexdigest())}):
            r = self.run_cmd('addons', '--file', os.path.join(mine, name))
            self.assertFalse(r['ok'])
            self.assertEqual(r['lines'][0], G.T('dlc_other_version', build=H.SUPPORTED.get('build')))
            self.assertEqual(TH.rd(os.path.join(self.data, 'addons', name)), pack)

    def test_apk_version_reads_the_manifest_or_gives_up_quietly(self):
        self.assertEqual(H.apk_version(os.path.join(self.tmp, 'no such file.apk')), (None, None))
        junk = os.path.join(self.tmp, 'junk.apk')
        TH.put(junk, b'PK\x03\x04 not a real archive')
        self.assertEqual(H.apk_version(junk), (None, None))
        # a manifest as Android writes it: UTF-16 string pool, then <manifest versionCode=200596 versionName="20261210B">
        import struct, zipfile
        strs = ['versionCode', 'versionName', 'manifest', '20261210B']
        blobs = [struct.pack('<H', len(t)) + t.encode('utf-16-le') + b'\0\0' for t in strs]
        offs, o = [], 0
        for bl in blobs:
            offs.append(o); o += len(bl)
        data = b''.join(blobs)
        data += b'\0' * (-len(data) % 4)
        head = 28
        pool = struct.pack('<HHI', 1, head, head + 4 * len(strs) + len(data)) + struct.pack('<IIIII', len(strs), 0, 0, head + 4 * len(strs), 0) \
            + struct.pack(f'<{len(strs)}I', *offs) + data
        attrs = struct.pack('<IIIHBBI', 0xFFFFFFFF, 0, 0xFFFFFFFF, 8, 0, 0x10, 200596) + struct.pack('<IIIHBBI', 0xFFFFFFFF, 1, 3, 8, 0, 3, 3)
        tag = struct.pack('<HHI', 0x0102, 16, 16 + 20 + len(attrs)) + struct.pack('<II', 1, 0xFFFFFFFF) \
            + struct.pack('<IIHHHHHH', 0xFFFFFFFF, 2, 20, 20, 2, 0, 0, 0) + attrs
        axml = struct.pack('<HHI', 3, 8, 8 + len(pool) + len(tag)) + pool + tag
        apk = os.path.join(self.tmp, 'made.apk')
        with zipfile.ZipFile(apk, 'w') as z:
            z.writestr('AndroidManifest.xml', axml)
        self.assertEqual(H.apk_version(apk), (200596, '20261210B'))

    def test_logs_zip_takes_the_last_five_sessions_and_stays_under_the_limit(self):
        import zipfile, calendar
        logs = os.path.join(self.data, 'logs')
        own = os.path.join(self.tmp, 'LocalLow', 'Logs')
        TH.put(os.path.join(logs, 'build_20261201_090000.log'), b'older setup')
        TH.put(os.path.join(logs, 'build_20261202_090000.log'), b'setup before')
        TH.put(os.path.join(logs, 'build_20261203_090000.log'), b'newest setup')
        stamps = []
        for day in range(4, 11):                                   # seven sessions, one a day, started from the window
            st = f'202612{day:02d}_200000'
            stamps.append(st)
            when = time.mktime(time.strptime(st, '%Y%m%d_%H%M%S'))
            TH.put(os.path.join(logs, f'play_{st}.log'), b'play ' + st.encode())
            TH.put(os.path.join(logs, 'game', f'player_{st}.log'), os.urandom(300_000))        # does not compress
            TH.put(os.path.join(logs, 'game', f'player_{st}.log.summary.txt'), b'no crash')
            utc = time.strftime('%Y-%m-%d_%H-%M-%S', time.gmtime(when + 2))                    # the game's own log, 2 s later
            TH.put(os.path.join(own, f'log_{utc}.txt'), b'game ' + st.encode())
        TH.put(os.path.join(own, 'log_2026-12-11_03-00-00.txt'), b'a start without the window')    # the newest of all
        out = os.path.join(self.tmp, 'sent', 'logs.zip')
        with mock.patch.object(H, 'locallow_dir', lambda: os.path.join(self.tmp, 'LocalLow')):
            r = self.run_cmd('logs', '--out', out)
            self.assertTrue(r['ok'], self.events)
            self.assertEqual((r['sessions'], r['dropped'], r['wanted']), (5, 0, 5))
            names = zipfile.ZipFile(out).namelist()
            self.assertIn('about.txt', names)
            self.assertEqual(sorted(n for n in names if n.startswith('setup/')),
                             ['setup/build_20261202_090000.log', 'setup/build_20261203_090000.log'])
            # the newest five: the start without the window, then the four newest play logs with all three files each
            self.assertTrue(any(n.endswith('game/log_2026-12-11_03-00-00.txt') for n in names))
            for st in stamps[-4:]:
                got = [n for n in names if st in n or n.endswith('.txt') and n.startswith('session')]
                self.assertTrue(any(n.endswith(f'launcher/play_{st}.log') for n in names), st)
                self.assertTrue(any(n.endswith(f'engine/player_{st}.log') for n in names), st)
            self.assertFalse(any(stamps[2] in n for n in names), 'the sixth newest is not taken')
            session2 = [n for n in names if n.startswith('session 2 ')]
            self.assertEqual(sorted(n.split('/', 1)[1].split('/')[0] for n in session2), ['engine', 'engine', 'game', 'launcher'])
            # a limit the five do not fit under: the oldest are left out, and that is said
            r = self.run_cmd('logs', '--out', out, '--max-bytes', '700000')
            self.assertTrue(r['ok'], self.events)
            self.assertEqual((r['sessions'], r['dropped']), (3, 2))
            self.assertLess(os.path.getsize(out), 700000)
            names = zipfile.ZipFile(out).namelist()
            self.assertTrue(any(stamps[-1] in n for n in names) and not any(stamps[-4] in n for n in names))
            # not even one fits: nothing is written over the last zip, and the window is told
            before = os.path.getsize(out)
            r = self.run_cmd('logs', '--out', out, '--max-bytes', '200')
            self.assertFalse(r['ok'])
            self.assertEqual(os.path.getsize(out), before)

    def test_the_pre_order_pack_can_be_left_out_by_choice(self):
        content = os.path.join(self.tmp, 'files', 'footlong.base.hdog')
        TH.put(content, b'HDOG\0')
        name = sorted(H.ADDONS)[0]
        TH.put(os.path.join(os.path.dirname(content), name), b'HDOG\0pack')
        try:
            self.assertTrue(G.addons_choice(self.data))                       # nothing chosen: imported
            self.assertIn(name, H.addons_beside(content))
            self.assertFalse(G.addons_choice(self.data, 'off'))               # the box unticked: kept in the data folder
            self.assertTrue(os.path.exists(os.path.join(self.data, G.ADDONS_OFF)))
            self.assertEqual(H.addons_beside(content), {})                    # the build takes none
            self.assertIn(name, H.addons_beside(content, found=True))         # the page still says it was found
            self.assertEqual(RB.addons_beside(content, os.path.join(self.data, 'addons')), [])
            self.assertFalse(G.addons_choice(self.data))                      # the next command follows the choice
            self.assertTrue(G.addons_choice(self.data, 'on'))
            self.assertIn(name, H.addons_beside(content))
        finally:
            os.environ.pop('RECOMP_ADDONS_OFF', None)

    def test_logs_zip_takes_the_conversion_records(self):
        import zipfile
        work = os.path.join(self.data, 'cache', 'work')
        TH.put(os.path.join(self.data, 'logs', 'build_20261203_090000.log'), b'newest setup')
        out = os.path.join(self.tmp, 'sent', 'logs.zip')
        with mock.patch.object(H, 'locallow_dir', lambda: os.path.join(self.tmp, 'LocalLow')):
            r = self.run_cmd('logs', '--out', out)                 # no conversion yet: nothing of it
            self.assertTrue(r['ok'], self.events)
            self.assertFalse([n for n in zipfile.ZipFile(out).namelist() if n.startswith('setup/conversion/')])
            TH.put(os.path.join(work, 'manifest.json'), b'{"stages": {}}')
            TH.put(os.path.join(work, 'recover', 'files.tsv'), b'path\tbytes\tsha256\n')
            TH.put(os.path.join(work, 'recover', 'runs', 'g00.log'), b'second run')
            TH.put(os.path.join(work, 'recover', 'runs', 'g00.first.log'), b'first run')
            TH.put(os.path.join(work, 'recover', 'runs', 'g00.unemitted.tsv'), b'not emitted\tA::B\twhy\n')
            TH.put(os.path.join(work, 'recover', 'runs', 'g00.first.unemitted.tsv'), b'not emitted\tA::C\twhy\n')
            TH.put(os.path.join(work, 'recover', 'runs', 'other.txt'), b'not taken')
            TH.put(os.path.join(work, 'recover', 'src', 'Game', 'A.cs'), b'class Secret {}')
            log = ['== 005_a.py', '005: removed 95', '    Game\\A.cs:44  secretCall();', '== 046_b.py'] \
                + ['anchor A1:1: no block'] * 300 + ['046: done', '== 099_c.py', '069: Game/A.cs: OLD occurs 0 times:',
                                                     '!! 099_c.py exit 1']
            TH.put(os.path.join(work, 'patch', 'patch.log'), '\n'.join(log).encode())
            r = self.run_cmd('logs', '--out', out)
            self.assertTrue(r['ok'], self.events)
            z = zipfile.ZipFile(out)
            self.assertEqual(sorted(n for n in z.namelist() if n.startswith('setup/conversion/')),
                             ['setup/conversion/manifest.json', 'setup/conversion/patch_summary.log',
                              'setup/conversion/recover_g00.first.log', 'setup/conversion/recover_g00.first.unemitted.tsv',
                              'setup/conversion/recover_g00.log', 'setup/conversion/recover_g00.unemitted.tsv',
                              'setup/conversion/recovered_files.tsv'])
            self.assertEqual(z.read('setup/conversion/recover_g00.first.log'), b'first run')
            said = z.read('setup/conversion/patch_summary.log').decode().splitlines()
            self.assertEqual(said, ['== 005_a.py', '005: removed 95', '== 046_b.py', 'anchor A1:1: no block  (x300)',
                                    '046: done', '== 099_c.py', '069: Game/A.cs: OLD occurs 0 times:', '!! 099_c.py exit 1'])
            self.assertFalse(any(b'Secret' in z.read(n) or b'secretCall' in z.read(n) for n in z.namelist()))

    def test_logs_zip_takes_the_crash_reports_of_a_session(self):
        import zipfile
        logs = os.path.join(self.data, 'logs')
        st = '20261210_200000'
        when = time.mktime(time.strptime(st, '%Y%m%d_%H%M%S'))
        play = os.path.join(logs, f'play_{st}.log')
        TH.put(play, b'play')
        os.utime(play, (when + 4, when + 4))                       # the session ended 4 s after it began
        crashes = os.path.join(self.tmp, 'Crashes')
        for name, at, dump in (('Crash_2026-12-10_110002', when + 2, 1000), ('Crash_big', when + 3, G.CRASH_DUMP_MAX + 1),
                               ('Crash_another_day', when - 86400, 1000)):
            TH.put(os.path.join(crashes, name, 'error.log'), b'stack ' + name.encode())
            TH.put(os.path.join(crashes, name, 'crash.dmp'), b'\0' * dump)
            os.utime(os.path.join(crashes, name), (at, at))
        out = os.path.join(self.tmp, 'sent', 'logs.zip')
        with mock.patch.object(H, 'locallow_dir', lambda: os.path.join(self.tmp, 'LocalLow')), \
                mock.patch.dict(os.environ, {'RETUBED_CRASHES': crashes}):
            r = self.run_cmd('logs', '--out', out)
        self.assertTrue(r['ok'], self.events)
        names = [n.split('/', 1)[1] for n in zipfile.ZipFile(out).namelist() if '/crash/' in n]
        self.assertEqual(sorted(names), ['crash/Crash_2026-12-10_110002/crash.dmp', 'crash/Crash_2026-12-10_110002/error.log',
                                         'crash/Crash_big/error.log'])        # a large dump stays out; another day's report too

    def test_texture_quality_has_no_button(self):
        # every build makes the texture quality options (convert.py's texture stage): no command, no Options link,
        # nothing about them in the status
        with mock.patch('sys.stderr'), self.assertRaises(SystemExit):
            G.parser().parse_args(['textures'])
        game = os.path.join(self.data, 'game')
        TH.put(os.path.join(game, RB.STAMP), b'{}')
        TH.put(os.path.join(game, 'recomp_player.json'), b'{"content": "Content"}')
        self.assertNotIn('textures', G.status(self.data))
        self.assertNotIn('textures', G.TEXT)
        self.assertFalse([k for k in G.TEXT if k.startswith('textures_')])
        with open(os.path.join(HERE, '..', 'release', 'launcher', 'Retubed.cs'), encoding='utf-8') as f:
            cs = f.read()
        for gone in ('Build texture quality options', 'Texture quality options are built', 'Run("textures"',
                     't == "textures"', 'lnkTextures'):
            self.assertNotIn(gone, cs)
        # the setup's space check counts the texture stage's room
        self.assertGreaterEqual(G.FR.BUILD_GB * 2**30, RB.NEED_BYTES + RB.MARGIN_BYTES + RB.TEXTURE_ROOM_BYTES)

    def test_a_crash_report_goes_with_one_session_only(self):
        # a player's bundle: the game was started again a minute after a session ended, and crashed. The crash folder
        # (17:26:16) was within two minutes of the first session's last log line too, and was listed under both.
        logs = os.path.join(self.data, 'logs')
        crashes = os.path.join(self.tmp, 'Crashes')
        first, second = '20261210_172300', '20261210_172600'
        w1 = time.mktime(time.strptime(first, '%Y%m%d_%H%M%S'))
        w2 = time.mktime(time.strptime(second, '%Y%m%d_%H%M%S'))
        for st, end in ((first, w1 + 120), (second, w2 + 20)):          # the first ended 17:25:00, the second 17:26:20
            p = os.path.join(logs, f'play_{st}.log')
            TH.put(p, b'play')
            os.utime(p, (end, end))
        for name, at in (('Crash_second', w2 + 16), ('Crash_first', w1 + 100)):
            TH.put(os.path.join(crashes, name, 'error.log'), b'stack')
            os.utime(os.path.join(crashes, name), (at, at))
        with mock.patch.object(H, 'locallow_dir', lambda: os.path.join(self.tmp, 'LocalLow')):
            sessions = G.log_sessions(self.data, crashes=[crashes])
        by = {s['when']: sorted(z for _, z in s['files'] if z.startswith('crash/')) for s in sessions}
        self.assertEqual(by[w2], ['crash/Crash_second/error.log'])
        self.assertEqual(by[w1], ['crash/Crash_first/error.log'])

    def test_play_says_when_the_vr_runtime_refused_and_records_how_it_was_started(self):
        import rl_play as RP
        data = os.path.join(self.tmp, 'd')
        began = time.time()
        log = os.path.join(data, 'logs', 'game', 'player_x.log')
        TH.put(log, b'[XR] [Error  ] xrGetVulkanGraphicsDevice2KHR: XR_ERROR_RUNTIME_FAILURE\nCrash!!!\n')
        line = RP.start_failure(data, began, 3765269347)
        self.assertIn('xrGetVulkanGraphicsDevice2KHR: XR_ERROR_RUNTIME_FAILURE', line)
        for advice in ('try', 'turn off', 'Steam', 'please', 'should'):
            self.assertNotIn(advice, line)                           # what happened only
        self.assertIn('the PC VR app answered the game with an error', line)
        self.assertNotIn('graphics card', line)                      # read as a graphics card fault by players
        self.assertIsNone(RP.start_failure(data, began, 0))                     # a normal end: nothing to say
        self.assertIsNone(RP.start_failure(data, began + 3600, 1))              # no engine log of this start
        TH.put(log, b'all fine until it was not\nCrash!!!\n')
        self.assertIsNone(RP.start_failure(data, began, 1))                     # another failure: no guess
        # the mods hint does not follow the runtime's refusal: no plugin had run yet, and it pointed players at their mods
        import mods as MO
        said = []
        with mock.patch.object(MO, 'is_on', lambda d: True), \
                mock.patch.object(RP, 'log', lambda msg, also_stderr=True: said.append(msg)):
            RP.mods_hint(data, 3765269347, explained=True)
            self.assertEqual(said, [])
            RP.mods_hint(data, 1)                                    # any other failed end: the hint as before
            self.assertEqual(len(said), 1)
            self.assertIn('Mods are on', said[0])
            RP.mods_hint(data, 0)                                    # a normal end: nothing
            self.assertEqual(len(said), 1)
        lines = RP.start_record({'SteamAppId': '0', 'ENABLE_VK_LAYER_VALVE_steam_overlay_1': '1', 'PATH': 'x', 'USERNAME': 'me'})
        self.assertIn('SteamAppId=0', lines[0])
        self.assertIn('ENABLE_VK_LAYER_VALVE_steam_overlay_1=1', lines[0])
        self.assertNotIn('USERNAME', lines[0])
        self.assertIn('no Steam or graphics-layer variables', RP.start_record({'PATH': 'x'})[0])

    def test_logs_zip_takes_a_debug_session_and_shortens_a_debug_log_too_large(self):
        import zipfile, random
        logs = os.path.join(self.data, 'logs')
        old, new = '20261212_200000', '20261213_101500'
        TH.put(os.path.join(logs, f'play_{old}.log'), b'an earlier play')
        TH.put(os.path.join(logs, 'game', f'player_{old}.log'), os.urandom(400_000))
        TH.put(os.path.join(logs, f'play_{new}.log'), b'Play (Debug)')
        TH.put(os.path.join(logs, 'game', f'player_{new}.log'), b'engine')
        rnd = random.Random(1)
        lines = ['=== RETUBED debug log (Play (Debug)) ===', 'GPU: AMD Radeon RX 5700 XT', '=== end of header ===']
        stalls = errors = 0
        for i in range(60000):
            t = f'10:{15 + i // 6000:02d}:{(i // 100) % 60:02d}.{i % 1000:03d} f{i}'
            if i % 5000 == 7:
                lines += [f'{t} STALL main thread stopped since x (stall {i})', '    | scene Facility']
                stalls += 1
            elif i % 3001 == 0:
                lines.append(f'{t} ERR something {i}')
                errors += 1
            else:
                lines.append(f'{t} HB fps 72 ' + rnd.randbytes(60).hex())
        lines.append('10:59:59.999 f99999 EV the last event')
        TH.put(os.path.join(logs, 'debug', f'debug_{new}.log'), ('\n'.join(lines) + '\n').encode())
        TH.put(os.path.join(logs, 'debug', f'debug_{new}_system.txt'), b'--- end ---')
        TH.put(os.path.join(logs, 'debug', f'debug_{new}_gpu.csv'), b'"(PDH-CSV 4.0)"')
        # the graphics engine load, and the game's pictures of its view (RecompDebugView.cs); a file far too large
        # for one of those pictures stays out
        TH.put(os.path.join(logs, 'debug', f'debug_{new}_gpu_engine.csv'), b'"(PDH-CSV 4.0)"')
        TH.put(os.path.join(logs, 'debug', f'debug_{new}_view1.jpg'), b'\xff\xd8\xff' + b'x' * 2000)
        TH.put(os.path.join(logs, 'debug', f'debug_{new}_view2.jpg'), b'\xff\xd8\xff' + b'y' * 2000)
        TH.put(os.path.join(logs, 'debug', f'debug_{new}_view3.jpg'), b'\xff\xd8\xff' + b'\0' * (G.DEBUG_VIEW_MAX + 1))
        out = os.path.join(self.tmp, 'sent', 'logs.zip')
        with mock.patch.object(H, 'locallow_dir', lambda: os.path.join(self.tmp, 'LocalLow')):
            r = self.run_cmd('logs', '--out', out)                    # 20 MB: everything fits, whole
            self.assertTrue(r['ok'], self.events)
            self.assertEqual((r['sessions'], r['dropped'], r['trimmed']), (2, 0, False))
            names = zipfile.ZipFile(out).namelist()
            for n in (f'debug/debug_{new}.log', f'debug/debug_{new}_system.txt', f'debug/debug_{new}_gpu.csv',
                      f'debug/debug_{new}_gpu_engine.csv', f'debug/debug_{new}_view1.jpg', f'debug/debug_{new}_view2.jpg'):
                self.assertIn(f'session 1 (2026-12-13 10.15)/{n}', names)
            self.assertNotIn(f'session 1 (2026-12-13 10.15)/debug/debug_{new}_view3.jpg', names)
            # a limit the debug session alone does not fit under: the older session goes, then the debug log is
            # shortened (never left out): header, every stall / event / error line, and its end
            r = self.run_cmd('logs', '--out', out, '--max-bytes', '1500000')
            self.assertTrue(r['ok'], self.events)
            self.assertEqual((r['sessions'], r['dropped'], r['trimmed']), (1, 1, True))
            self.assertLess(os.path.getsize(out), 1500000)
            z = zipfile.ZipFile(out)
            text = z.read(f'session 1 (2026-12-13 10.15)/debug/debug_{new}.log').decode()
            self.assertTrue(text.startswith('=== RETUBED debug log (Play (Debug)) ===\nGPU: AMD Radeon RX 5700 XT\n=== end of header ===\n'))
            self.assertIn('shortened for the zip', text)
            self.assertEqual(text.count(' STALL main thread stopped'), stalls)
            self.assertEqual(text.count('    | scene Facility'), stalls, 'with their continuation lines')
            self.assertEqual(text.count(' ERR something'), errors)
            self.assertTrue(text.endswith('10:59:59.999 f99999 EV the last event\n'))
            self.assertLess(len(text), len('\n'.join(lines)) // 2)
            self.assertIn('(shortened', z.read('about.txt').decode())
            self.assertIn(f'session 1 (2026-12-13 10.15)/engine/player_{new}.log', z.namelist())

    def test_the_add_on_pins_agree(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('cc_pins', os.path.join(os.path.dirname(H.__file__), 'player', 'convert_content.py'))
        src = open(spec.origin, encoding='utf-8').read()
        # convert_content.py is read as text (importing it here would start its tools): every pack headset.py knows, the
        # one of this build first and the ones of earlier builds after it, is in its table under the same file name
        for name, meta in H.ADDONS.items():
            self.assertIn(f"'{name}': ('{meta['sha256']}'", src, 'headset.ADDONS and convert_content.ADDONS name the same file')
            for older in meta.get('also', ()):
                self.assertIn(f"'{older}'", src, 'convert_content.ADDONS knows the pack of an earlier build too')

    def test_venture_look_says_what_venture_has(self):
        # no Venture on this PC
        r = self.run_cmd('venture-look')
        self.assertTrue(r['ok'])
        self.assertEqual((r['installed'], r['game'], r['saves']), (False, False, []))
        # Venture without the game
        vroot = os.path.join(self.tmp, 'Venture')
        os.makedirs(vroot)
        with mock.patch.dict(os.environ, {'RETUBED_VENTURE_ROOT': vroot}):
            r = self.run_cmd('venture-look')
            self.assertEqual((r['installed'], r['game'], r['saves']), (True, False, []))
            # the game as Venture keeps it (games/<package>/<build>), and a save in slot 2
            self.own_files(os.path.join(vroot, 'games', H.PACKAGE, '200596'))
            TH.put(os.path.join(vroot, 'data', 'users', '42', H.PACKAGE, 'external-data', 'files', 'SaveData', 'Profile1',
                                'footlong.base', 'Economy.json.gz'), b'venture-slot2')
            r = self.run_cmd('venture-look')
            self.assertEqual((r['installed'], r['game'], r['build']), (True, True, '200596'))
            self.assertEqual(r['addons'], [], 'no pre-order pack in this Venture')
            # the pre-order pack beside the content file: said, and it comes along
            content = H.venture_game_files()[1]
            TH.put(os.path.join(os.path.dirname(content), 'footlong.preorder_meta.hdog'), b'HDOG\0addon')
            self.assertEqual(self.run_cmd('venture-look')['addons'], ['the pre-order pack'])
            self.assertEqual(list(H.addons_beside(content)), ['footlong.preorder_meta.hdog'])
            self.assertEqual([a[0] for a in RB.addons_beside(content)], ['footlong.preorder_meta.hdog'])
            os.remove(os.path.join(os.path.dirname(content), 'footlong.preorder_meta.hdog'))
            self.assertEqual(RB.addons_beside(content), [])
            self.assertEqual([s['slot'] for s in r['saves']], [2])
            self.assertRegex(r['saves'][0]['saved'], r'^\d{4}-\d\d-\d\d \d\d:\d\d$')
        self.assertFalse(os.path.exists(self.locallow), 'looking copies nothing')

    def test_venture_as_the_source_of_the_game_files(self):
        vroot = os.path.join(self.tmp, 'Venture')
        r = self.run_cmd('venture')
        self.assertFalse(r['ok'])
        self.assertEqual(r['lines'][0], G.T('venture_missing'))
        self.assertIn('no Venture here', r['lines'][1])
        game = os.path.join(vroot, 'data', 'games', H.PACKAGE)
        TH.put(os.path.join(game, 'base.apk'), self.apk)
        TH.put(os.path.join(vroot, 'data', 'games', 'another.game', 'base.apk'), b'PK\x03\x04other')
        TH.put(os.path.join(game, 'obb', H.CONTENT_NAME), self.hdog)
        TH.put(os.path.join(vroot, 'data', 'users', '42', H.PACKAGE, 'external-data', 'files', 'SaveData', 'Profile1',
                            'footlong.base', 'Economy.json.gz'), b'venture-slot2')
        with mock.patch.dict(os.environ, {'RETUBED_VENTURE_ROOT': vroot}):
            r = self.run_cmd('venture', '--saves')
            self.assertTrue(r['ok'], self.events)
            self.assertEqual((r['apk'], r['content']), (os.path.join(game, 'base.apk'), os.path.join(game, 'obb', H.CONTENT_NAME)))
            self.assertEqual(self.run_cmd('status')['files']['how'], 'picked')
            self.assertEqual(TH.rd(os.path.join(self.locallow, 'SaveData', 'Profile1', 'footlong.base', 'Economy.json.gz')),
                             b'venture-slot2')
            r = self.run_cmd('build')
            self.assertTrue(r['ok'])
            self.assertEqual(self.arg(self.build_calls()[0], '--apk'), os.path.join(game, 'base.apk'))
            # again: the slot holds a save here now, so it is left alone, and the window says so
            self.events.clear()
            self.assertTrue(self.run_cmd('venture', '--saves')['ok'])
            self.assertIn(G.T('note_venture_taken'), self.texts('note'), self.events)

    # ---- the build
    def test_build_reports_progress_and_the_outcome(self):
        mine = os.path.join(self.tmp, 'mine')
        apk, hdog = self.own_files(mine)
        self.run_cmd('pick', '--path', mine)
        TH.put(os.path.join(self.data, 'update', U.ACCEPTED), b'{"build_id": "x"}')
        r = self.run_cmd('build')
        self.assertTrue(r['ok'], self.events)
        (call,) = self.build_calls()
        self.assertEqual((self.arg(call, '--apk'), self.arg(call, '--data')), (apk, hdog))
        self.assertEqual(call[call.index('--datadir') + 1], os.path.abspath(self.data))
        prog = [(e['pct'], e['text']) for e in self.events if e['e'] == 'progress']
        self.assertEqual(prog[0], (0, 'Preparing the sound libraries'))
        self.assertEqual(prog[-1], (100, 'Ready to play'))
        self.assertFalse(os.path.exists(os.path.join(self.data, 'update', U.ACCEPTED)))
        self.assertTrue(self.run_cmd('status')['built'])

    def test_build_with_a_wrong_file_asks_for_the_files_again(self):
        mine = os.path.join(self.tmp, 'mine')
        self.own_files(mine)
        self.run_cmd('pick', '--path', mine)
        self.modes = ['wrong']
        r = self.run_cmd('build')
        self.assertEqual((r['ok'], r['code'], r['need_files']), (False, 10, True))
        self.assertIn('The game (APK): This APK is another build', r['lines'][0])
        self.assertIsNone(self.run_cmd('status')['files'])
        r = self.run_cmd('build')
        self.assertTrue(r['need_files'])
        self.assertEqual(len(self.build_calls()), 1, 'no files: the build step is not started')

    def test_build_that_stops_names_the_reason_and_the_log(self):
        mine = os.path.join(self.tmp, 'mine')
        apk, hdog = self.own_files(mine)
        self.modes = ['fail']
        r = self.run_cmd('build', '--apk', apk, '--content', hdog)
        self.assertEqual((r['ok'], r['code']), (False, 14))
        self.assertEqual(r['lines'], ['The conversion stopped: something broke'])
        self.assertIn(os.path.join(self.data, 'logs'), r['log'])
        self.assertNotIn('need_files', r)

    # ---- one at a time per data folder
    def test_build_update_and_the_dlc_are_refused_while_another_retubed_sets_up(self):
        mine = os.path.join(self.tmp, 'mine')
        apk, hdog = self.own_files(mine)
        self.run_cmd('pick', '--path', mine)
        TH.put(os.path.join(self.data, 'update', U.ACCEPTED), b'{"build_id": "x"}')
        z = os.path.join(self.tmp, 'RETUBED-v0.3.0-Windows-x64.zip')
        TD.zip_tree(os.path.join(self.tmp, 'mine'), z)
        with TR.HeldLock(self.data) as first, mock.patch.object(RB, 'LOCK_WAIT', 0.2):
            self.assertEqual(first.said, 'held')
            before = TR.snapshot(self.data)
            self.assertTrue(self.run_cmd('status')['busy'])
            for argv in (('build',), ('build', '--updates', 'off', '--addons', 'off'), ('build', '--apk', apk, '--content', hdog),
                         ('update', '--zip', z), ('addons',), ('addons', '--file', hdog)):
                r = self.run_cmd(*argv)
                self.assertEqual((r['ok'], r['code'], r['busy'], r['lines']), (False, 18, True, [G.T('busy')]), argv)
                self.assertEqual(TR.snapshot(self.data), before, argv)
            self.assertEqual(self.build_calls(), [], 'the build step was not started')
        self.assertFalse(self.run_cmd('status')['busy'])
        r = self.run_cmd('build')
        self.assertTrue(r['ok'], self.events)
        self.assertFalse(os.path.exists(os.path.join(self.data, 'update', U.ACCEPTED)))
        self.assertEqual(G.T('busy'), RB.BUSY_LINE, 'the window and the build step say the same')
        with open(os.path.join(HERE, '..', 'release', 'launcher', 'Retubed.cs'), encoding='utf-8') as f:
            self.assertIn(f'Lang.T("LauncherText.Busy", "{RB.BUSY_LINE}")', f.read())

    def test_a_build_step_that_finds_the_folder_taken_says_busy(self):
        # another build took the lock between gui.py's look and the build step's own start: rl_build.py exit code 18
        mine = os.path.join(self.tmp, 'mine')
        apk, hdog = self.own_files(mine)
        fake = os.path.join(self.tmp, 'busy_rl_build.py')
        TH.put(fake, ('print(%r, flush=True)\nraise SystemExit(18)\n' % RB.BUSY_LINE).encode())
        with mock.patch.object(FR, 'RL_BUILD', fake):
            r = self.run_cmd('build', '--apk', apk, '--content', hdog)
        self.assertEqual((r['ok'], r['code'], r['busy'], r['lines']), (False, 18, True, [G.T('busy')]))
        self.assertNotIn('log', r)

    def test_logs_zip_while_a_build_holds_the_folder(self):
        import zipfile
        TH.put(os.path.join(self.data, 'logs', 'build_20261203_090000.log'), b'the setup now running')
        out = os.path.join(self.tmp, 'sent', 'logs.zip')
        with TR.HeldLock(self.data), mock.patch.object(H, 'locallow_dir', lambda: os.path.join(self.tmp, 'LocalLow')):
            r = self.run_cmd('logs', '--out', out)
        self.assertTrue(r['ok'], self.events)
        names = zipfile.ZipFile(out).namelist()
        self.assertIn('setup/build_20261203_090000.log', names)
        self.assertFalse([n for n in names if RB.LOCK in n])

    # ---- a newer RETUBED
    def test_set_and_check(self):
        self.assertFalse(self.run_cmd('set', '--updates', 'off')['on'])
        self.assertIs(U.settings(self.data)['check'], False)
        self.assertTrue(self.run_cmd('set', '--updates', 'on')['on'])
        self.assertEqual(self.run_cmd('status')['updates']['last_check'], 0, 'never looked')
        r = self.run_cmd('check', '--feed', 'http://127.0.0.1:9/none.json')
        self.assertFalse(r['ok'])
        self.assertIn('could not be read', r['lines'][0])
        self.assertEqual(self.run_cmd('status')['updates']['last_check'], 0, 'a look that failed is not a look')
        # the window's "Updates last checked": the time of the last look that read the release page
        U.save_settings(self.data, last_check=1234567890.0)
        self.assertEqual(self.run_cmd('status')['updates']['last_check'], 1234567890.0)

    def test_update_from_a_zip_is_staged_without_a_question(self):
        top = os.path.join(self.tmp, 'here')
        common = {'converter/docs/CHANGELOG.md': b'## 0.3.0\n- a\n'}
        TD.make_release(top, '0.2.2', common)
        newtop = os.path.join(self.tmp, 'new', 'RETUBED')
        shutil.copytree(top, newtop)
        app = os.path.join(top, 'app')
        files = {k: TD.rd(os.path.join(app, *k.split('/'))) for k in
                 ('python/python.exe', 'player/RETUBED/big.bin', 'tools/rewind/a.dll')}
        files.update(common)
        files['converter/recomp/new_tool.py'] = b'# new\n'
        new = TD.make_release(newtop, '0.3.0', files)
        z = TD.zip_tree(newtop, os.path.join(self.tmp, 'RETUBED-v0.3.0-Windows-x64.zip'))
        with mock.patch.object(FR, 'APP', app), mock.patch.object(U, 'INPUT', side_effect=AssertionError('asked')):
            r = self.run_cmd('update', '--zip', z)
            self.assertEqual((r['ok'], r['code'], r['staged']), (True, U.EXIT_STAGED, True), self.events)
            self.assertTrue(os.path.isfile(os.path.join(self.data, 'update', 'ready.json')))
            self.assertEqual(TD.rj(os.path.join(self.data, 'update', U.ACCEPTED))['build_id'], new['build_id'])
            staged = os.path.join(self.data, 'update', 'staged')
            self.assertEqual(hashlib.sha256(TD.rd(os.path.join(staged, 'app', 'converter', 'recomp', 'new_tool.py'))).hexdigest(),
                             hashlib.sha256(b'# new\n').hexdigest())
        # the same release again: nothing to do, and said so
        shutil.rmtree(os.path.join(self.data, 'update'))
        with mock.patch.object(FR, 'APP', os.path.join(newtop, 'app')):
            r = self.run_cmd('update', '--zip', z)
        self.assertEqual((r['ok'], r['staged']), (True, False))
        self.assertIn('already here', r['lines'][0])

    def test_something_unexpected_is_said_not_thrown(self):
        with mock.patch.object(G, 'status', side_effect=RuntimeError('boom')):
            r = self.run_cmd('status')
        self.assertFalse(r['ok'])
        self.assertEqual(r['lines'][0], G.T('unexpected', error='RuntimeError, boom'))
        self.assertTrue(r['lines'][1].startswith(G.TEXT['unexpected_report'][1].split('{path}')[0]), r['lines'])


if __name__ == '__main__':
    unittest.main()
