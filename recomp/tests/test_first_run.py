"""recomp/release/first_run.py (RETUBED.exe's setup window) against the fake adb of test_headset.py and a fake rl_build.py
(prints the setup step's protocol lines; what each call does comes from a list in a state file).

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
import textwrap
import unittest
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
RECOMP = os.path.normpath(os.path.join(HERE, '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(RECOMP, 'release'))
sys.path.insert(0, RECOMP)
import first_run as FR  # noqa: E402
import headset as H  # noqa: E402
import rl_play as RP  # noqa: E402
import test_headset as TH  # noqa: E402  (its FAKE_ADB and fixture paths only)

FAKE_BUILD = textwrap.dedent(r'''
    import json, os, sys
    st_path = os.environ['FAKE_BUILD_STATE']
    st = json.load(open(st_path, encoding='utf-8'))
    mode = st['modes'].pop(0) if st['modes'] else 'ok'
    st['calls'].append(sys.argv[1:])
    json.dump(st, open(st_path, 'w', encoding='utf-8'))
    def out(s): print(s, flush=True)
    if mode == 'wrong':
        out('progress 0.002 Checking your APK')
        out('wrong-input game This APK is another build of the game (SHA-256 0123456789ab...). This release of RETUBED converts only build v200584 (20261204E).')
        sys.exit(10)
    if mode == 'stopped':
        out('progress 0.300 Recovering the game code (part 3 of 10)')
        out('Stopped. Press Set Up again to continue where it stopped.')
        sys.exit(15)
    if mode == 'busy':
        out('RETUBED is already setting up the game in another window.')
        sys.exit(18)
    if mode == 'fail':
        out('progress 0.500 Repairing the code (120 of 294)')
        out('The conversion stopped: something broke')
        sys.exit(14)
    for f, t in ((0.006, 'Preparing the sound libraries'), (0.31, 'Recovering the game code (part 10 of 10)'),
                 (0.31, 'Recovering the game code (part 10 of 10) (still working, 1 min)'), (0.72, 'Compiling the game'),
                 (1.0, 'Ready to play')):
        out('progress %.3f %s' % (f, t))
    a = sys.argv[1:]
    game = os.path.join(a[a.index('--datadir') + 1], 'game')
    os.makedirs(game, exist_ok=True)
    for n in ('rl_build_stamp.json', 'recomp_player.json'):
        open(os.path.join(game, n), 'w').write('{}')
''')


class FirstRunTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='retubed_first_run_')
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.fs = os.path.join(self.tmp, 'device')
        self.apk = b'PK\x03\x04' + b'apk' * 5000
        self.hdog = b'HDOG\x00' + bytes(range(256)) * 400
        TH.put(os.path.join(self.fs, *TH.APK_DEV.strip('/').split('/')), self.apk)
        TH.put(os.path.join(self.fs, *TH.HDOG_DEV.strip('/').split('/')), self.hdog)
        dev = os.path.join(self.fs, *TH.DEV.strip('/').split('/'))
        TH.put(os.path.join(dev, 'SaveData', 'Profile0', 'footlong.base', 'Economy.json.gz'), b'quest-slot1')
        self.adb = os.path.join(self.tmp, 'fake_adb.py')
        with open(self.adb, 'w', encoding='utf-8') as f:
            f.write(TH.FAKE_ADB)
        self.adb_log = os.path.join(self.tmp, 'adb.log')
        self.dev_state = {'devices': [{'serial': 'QUEST0001', 'state': 'device', 'model': 'Quest_3'}],
                          'props': {'ro.product.model': 'Quest 3'}, 'fs': self.fs, 'log': self.adb_log}
        self.build = os.path.join(self.tmp, 'fake_rl_build.py')
        with open(self.build, 'w', encoding='utf-8') as f:
            f.write(FAKE_BUILD)
        self.build_state = os.path.join(self.tmp, 'build_state.json')
        self.modes = []
        self.data = os.path.join(self.tmp, 'top', 'recompdata')
        self.locallow = os.path.join(self.tmp, 'LocalLow', 'RETUBED', 'RETUBED')
        sup = dict(H.SUPPORTED, version_code=200584, build='v200584',
                   apk_sha256=hashlib.sha256(self.apk).hexdigest(), content_sha256=hashlib.sha256(self.hdog).hexdigest())
        self.answers, self.prompts, self.started = [], [], []
        self.runtime = None
        self.stop_server = mock.Mock(return_value=False)
        patches = [mock.patch.object(H, 'SUPPORTED', sup), mock.patch.object(H, 'game_running', lambda: None),
                   mock.patch.object(H, 'IS_TTY', True), mock.patch.object(H, 'INPUT', self._input),
                   mock.patch.object(H, 'GUIDED', False),
                   mock.patch.object(H, 'adb_candidates', lambda explicit=None: [explicit or self.adb]),
                   mock.patch.object(H, 'locallow_dir', lambda: self.locallow),
                   mock.patch.object(H.Adb, 'stop_started_server', self.stop_server),
                   mock.patch.object(FR, 'RL_BUILD', self.build),
                   mock.patch.object(RP, 'openxr_runtime', lambda: self.runtime),
                   mock.patch.object(FR.Setup, 'start_game', lambda s: self.started.append(s.data)),
                   mock.patch.dict(os.environ, {'FAKE_ADB_STATE': os.path.join(self.tmp, 'adb_state.json'),
                                                'FAKE_BUILD_STATE': self.build_state})]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        os.environ.pop('RECOMPLAUNCHER_DATA', None)
        os.environ.pop('RECOMPLAUNCHER', None)
        FR.U.save_settings(self.data, check=True)      # "Check for updates automatically?" was answered before

    def _input(self, prompt=''):
        self.prompts.append(prompt)
        if not self.answers:
            raise EOFError
        return self.answers.pop(0)

    def run_setup(self, *answers, extra=()):
        with open(os.path.join(self.tmp, 'adb_state.json'), 'w', encoding='utf-8') as f:
            json.dump(self.dev_state, f)
        calls = self.build_calls() if os.path.exists(self.build_state) else []
        with open(self.build_state, 'w', encoding='utf-8') as f:
            json.dump({'modes': list(self.modes), 'calls': calls}, f)
        if os.path.exists(self.adb_log):
            os.remove(self.adb_log)
        self.answers, self.prompts = list(answers), []
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = FR.main(['--data', self.data] + list(extra))
        self.text = buf.getvalue()
        return code

    def build_calls(self):
        with open(self.build_state, encoding='utf-8') as f:
            return json.load(f)['calls']

    def adb_calls(self):
        if not os.path.exists(self.adb_log):
            return []
        with open(self.adb_log, encoding='utf-8') as f:
            return [json.loads(x) for x in f.read().splitlines()]

    def game_files(self):
        d = os.path.join(self.data, 'game_files')
        return os.path.join(d, H.APK_NAME), os.path.join(d, H.PACKAGE, H.CONTENT_NAME)

    def arg(self, call, name):
        return next(x.split('=', 1)[1] for x in call if x.startswith(name + '='))

    def own_files(self, folder):
        os.makedirs(folder, exist_ok=True)
        apk = os.path.join(folder, 'com.rustltd.h3vr2.apk')
        with zipfile.ZipFile(apk, 'w') as z:
            z.writestr('AndroidManifest.xml', b'x')
        hdog = os.path.join(folder, 'com.rustltd.h3vr2', 'footlong.base.hdog')
        TH.put(hdog, b'HDOG\x00' + b'\x00' * 64)
        return apk, hdog


class FlowTests(FirstRunTest):
    def test_copy_from_headset_saves_build_and_play(self):
        self.runtime = os.path.join(self.tmp, 'openxr.json')
        # step 1 [a]; saves [Y]; import: PC slot [1]; go ahead [Y]; start now [Y]; close window
        code = self.run_setup('', '', '', '', '')
        self.assertEqual(code, 0, self.text)
        apk, hdog = self.game_files()
        self.assertEqual(TH.rd(apk), self.apk)
        self.assertEqual(TH.rd(hdog), self.hdog)
        self.assertEqual(TH.rd(os.path.join(self.locallow, 'SaveData', 'Profile0', 'footlong.base', 'Economy.json.gz')),
                         b'quest-slot1')
        (call,) = self.build_calls()
        self.assertEqual(self.arg(call, '--apk'), apk)
        self.assertEqual(self.arg(call, '--data'), hdog)
        self.assertEqual(call[call.index('--datadir') + 1], os.path.abspath(self.data))
        self.assertIn('100%', self.text)
        self.assertIn('Recovering the game code', self.text)
        self.assertEqual(self.text.count('Recovering the game code'), 1, 'the heartbeat repeat is not shown again')
        self.assertIn('RETUBED is ready.', self.text)
        self.assertNotIn('In RecompLauncher', self.text)            # headset.py's next steps are not for this window
        self.assertEqual(self.started, [os.path.abspath(self.data)])
        self.assertTrue(self.prompts[-1].strip().startswith('Press Enter to close'))
        self.stop_server.assert_called()
        for c in self.adb_calls():                  # the headset is only read
            c = c[2:] if c[:1] == ['-s'] else c
            self.assertIn(c[0], ('devices', 'shell', 'pull'), c)
            if c[0] == 'shell':
                self.assertTrue(c[1].startswith(TH.ALLOWED_SHELL), c)

    def test_files_already_here_saves_declined_no_runtime(self):
        with open(os.path.join(self.tmp, 'adb_state.json'), 'w', encoding='utf-8') as f:
            json.dump(self.dev_state, f)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(H.main(['extract', '--out', os.path.join(self.data, 'game_files'), '--adb', self.adb,
                                     '--yes']), H.EXIT_OK)
        # saves [n]; close
        code = self.run_setup('n')
        self.assertEqual(code, 0, self.text)
        self.assertIn('already here and checked', self.text)
        self.assertIn('Skipping this step', self.text)
        self.assertFalse([c for c in self.adb_calls() if 'pull' in c], 'nothing copied again')
        self.assertFalse(os.path.exists(self.locallow))
        self.assertIn('Quest Link', self.text)
        self.assertEqual(self.started, [])
        with open(os.path.join(self.data, FR.STATE), encoding='utf-8') as f:
            self.assertEqual(json.load(f)['saves'], 'declined')
        # setup again (RETUBED.exe --setup): files kept [N]; the saves question comes back [n]
        code = self.run_setup('', 'n', extra=['--again'])
        self.assertEqual(code, 0, self.text)
        self.assertIn('Copy them again from the headset?', ''.join(self.prompts))
        self.assertIn('Bring your saves over', ''.join(self.prompts))

    # ---- "Check for updates automatically?": once
    def not_asked_yet(self):
        os.remove(os.path.join(self.data, 'update', FR.U.SETTINGS))
        self.assertFalse(FR.U.asked(self.data))

    def test_updates_question_is_asked_once_before_the_build(self):
        self.not_asked_yet()
        self.runtime = os.path.join(self.tmp, 'openxr.json')
        # step 1 [a]; saves [Y]; import: PC slot [1]; go ahead [Y]; updates [Y]; start now [Y]; close window
        code = self.run_setup('', '', '', '', '', '')
        self.assertEqual(code, 0, self.text)
        asked = [i for i, p in enumerate(self.prompts) if 'Check for updates automatically?' in p]
        self.assertEqual(len(asked), 1, self.prompts)
        self.assertIn('[Y/n]', self.prompts[asked[0]])
        self.assertLess(self.text.index('Updates\n-------'), self.text.index('Step 3 of 3'), 'before the build starts')
        self.assertIn('Nothing about you or this PC is sent', self.text)
        self.assertIs(FR.U.settings(self.data)['check'], True)
        self.assertEqual(self.started, [os.path.abspath(self.data)])
        # the setup again: not asked a second time
        code = self.run_setup('', 'n', 'n', extra=['--again'])      # files kept [N]; saves n; start now n
        self.assertEqual(code, 0, self.text)
        self.assertFalse(any('Check for updates' in p for p in self.prompts), self.prompts)

    def test_updates_question_no_is_kept_and_not_asked_again(self):
        self.not_asked_yet()
        self.dev_state['devices'] = []
        mine = os.path.join(self.tmp, 'mine')
        self.own_files(mine)
        code = self.run_setup('b', mine, 'n')           # [b], the folder; updates: n
        self.assertEqual(code, 0, self.text)
        self.assertIs(FR.U.settings(self.data)['check'], False)
        self.assertIn('will not check by itself', self.text)
        self.assertIn('Options in the RETUBED window', self.text)
        code = self.run_setup('', extra=['--again'])    # last time's files [Y]
        self.assertEqual(code, 0, self.text)
        self.assertFalse(any('Check for updates' in p for p in self.prompts), self.prompts)
        self.assertIs(FR.U.settings(self.data)['check'], False)

    def test_updates_question_unanswered_is_asked_next_time(self):
        self.not_asked_yet()
        self.dev_state['devices'] = []
        mine = os.path.join(self.tmp, 'mine')
        self.own_files(mine)
        code = self.run_setup('b', mine)                # the window is closed at the question
        self.assertEqual(code, 15, self.text)
        self.assertFalse(FR.U.asked(self.data))
        self.assertEqual(self.build_calls(), [])
        code = self.run_setup('', '')                   # last time's files [Y]; updates [Y]
        self.assertEqual(code, 0, self.text)
        self.assertIs(FR.U.settings(self.data)['check'], True)

    def test_updated_from_a_release_without_the_question_asks_it_once(self):
        # a game set up by a release from before the question: the setup after the update asks it
        self.not_asked_yet()
        self.ready_files()
        self.dev_state['devices'] = []
        code = self.run_setup('', 'n', extra=['--updated'])        # [b] build now; updates: n
        self.assertEqual(code, 0, self.text)
        self.assertIs(FR.U.settings(self.data)['check'], False)
        self.assertEqual(len(self.build_calls()), 1)

    # ---- after a RETUBED update (RETUBED.exe found a game built by another release)
    def ready_files(self):
        """the game files copied before, checked as this release's build"""
        d = os.path.join(self.data, 'game_files')
        TH.put(os.path.join(d, H.APK_NAME), self.apk)
        TH.put(os.path.join(d, H.PACKAGE, H.CONTENT_NAME), self.hdog)
        H.save_stamp(d, {H.APK_NAME: {'sha256': hashlib.sha256(self.apk).hexdigest(), 'size': len(self.apk)},
                         H.PACKAGE + '/' + H.CONTENT_NAME: {'sha256': hashlib.sha256(self.hdog).hexdigest(), 'size': len(self.hdog)}})
        self.assertTrue(H.game_files_ready(d))

    def test_updated_same_game_build_rebuilds_without_headset_or_saves_question(self):
        self.ready_files()
        self.dev_state['devices'] = []
        code = self.run_setup('', extra=['--updated'])        # [b] build now
        self.assertEqual(code, 0, self.text)
        self.assertIn('RETUBED was updated', self.text)
        self.assertIn('no headset is needed', self.text)
        self.assertEqual(len(self.build_calls()), 1)
        self.assertNotIn('Bring your saves over', ''.join(self.prompts))
        self.assertEqual([c for c in self.adb_calls() if 'pull' in c], [])

    def test_updated_after_saying_yes_to_the_update_asks_nothing_more(self):
        # update.py left accepted.json for this very release: the build starts without the "build now or later" question
        self.ready_files()
        self.dev_state['devices'] = []
        app = os.path.join(self.tmp, 'app')
        TH.put(os.path.join(app, 'release.json'), json.dumps({'version': '9.9.9', 'build_id': 'new-id'}).encode())
        marker = os.path.join(self.data, 'update', 'accepted.json')
        TH.put(marker, json.dumps({'version': '9.9.9', 'build_id': 'new-id'}).encode())
        with mock.patch.object(FR, 'APP', app):
            code = self.run_setup(extra=['--updated'])
        self.assertEqual(code, 0, self.text)
        self.assertIn('RETUBED was updated to version 9.9.9', self.text)
        self.assertFalse(any('Type b or l' in p for p in self.prompts), self.prompts)
        self.assertEqual(len(self.build_calls()), 1)
        self.assertFalse(os.path.exists(marker), 'said once: a later start asks again')
        # a marker of another release does not count
        TH.put(marker, json.dumps({'version': '9.9.8', 'build_id': 'old-id'}).encode())
        with mock.patch.object(FR, 'APP', app):
            code = self.run_setup('l', extra=['--updated'])
        self.assertEqual(code, FR.EXIT_LATER)

    def test_updated_uses_the_files_the_game_was_built_from(self):
        # the game was set up from files picked on the PC (nothing in recompdata/game_files): the build's stamp names them
        d = os.path.join(self.tmp, 'my files')
        apk, hdog = os.path.join(d, 'game.apk'), os.path.join(d, 'footlong.base.hdog')
        TH.put(apk, self.apk)
        TH.put(hdog, self.hdog)
        stamp = {'inputs': {'apk': dict(FR.RB.identity(apk), sha256=hashlib.sha256(self.apk).hexdigest().upper()),
                            'data': dict(FR.RB.identity(hdog), sha256=hashlib.sha256(self.hdog).hexdigest())}}
        TH.put(os.path.join(self.data, 'game', FR.RB.STAMP), json.dumps(stamp).encode())
        self.dev_state['devices'] = []
        code = self.run_setup('', extra=['--updated'])        # [b] build now; no question about the files
        self.assertEqual(code, 0, self.text)
        self.assertIn('no headset is needed', self.text)
        self.assertIn('built from before are still here', self.text)
        call = ' '.join(self.build_calls()[0])
        self.assertIn(apk, call)
        self.assertIn(hdog, call)
        # the file changed since: not trusted, the setup asks where to get the files
        TH.put(hdog, self.hdog + b'x')
        TH.put(os.path.join(self.data, 'game', FR.RB.STAMP), json.dumps(stamp).encode())
        code = self.run_setup('', 'q', extra=['--updated'])
        self.assertIn('Where should RETUBED get the game files from?', self.text)

    def test_updated_later_plays_the_game_as_it_is(self):
        self.ready_files()
        code = self.run_setup('l', extra=['--updated'])
        self.assertEqual(code, FR.EXIT_LATER)
        self.assertEqual(self.build_calls(), [])
        self.assertFalse(any('Press Enter to close' in p for p in self.prompts))

    def test_updated_for_another_game_build_asks_for_the_quest(self):
        # the files copied before are not this release's build: the Quest (with the updated game) is asked for
        code = self.run_setup('', 'a', 'n', extra=['--updated'])   # [b]; copy from the Quest; start now? n
        self.assertEqual(code, 0, self.text)
        self.assertIn('another version of the game', self.text)
        self.assertIn('update the game in its Library', self.text)
        self.assertTrue([c for c in self.adb_calls() if 'pull' in c])
        self.assertEqual(len(self.build_calls()), 1)

    def test_wrong_input_goes_back_to_step_1_without_headset(self):
        self.dev_state['devices'] = []
        self.modes = ['wrong', 'ok']
        first = os.path.join(self.tmp, 'my files')
        apk, hdog = self.own_files(first)
        other = os.path.join(self.tmp, 'other place')
        apk2, hdog2 = self.own_files(other)
        # [b], the folder dragged in (quoted); after wrong-input: [b], one file, then the other one asked for
        code = self.run_setup('b', f'"{first}"', 'b', f'"{apk2}"', f'"{hdog2}"')
        self.assertEqual(code, 0, self.text)
        c1, c2 = self.build_calls()
        self.assertEqual((self.arg(c1, '--apk'), self.arg(c1, '--data')), (apk, hdog))
        self.assertEqual((self.arg(c2, '--apk'), self.arg(c2, '--data')), (apk2, hdog2))
        self.assertIn('There is a problem with your game files', self.text)
        self.assertIn('The game (APK): This APK is another build', self.text)
        self.assertEqual(self.text.count('Step 1 of 3'), 2)
        self.assertNotIn('Step 2 of 3', self.text, 'no headset: the saves step is skipped silently')
        self.assertEqual(self.adb_calls(), [['devices', '-l']])

    def test_interrupted_build_resumes_with_the_same_files(self):
        self.dev_state['devices'] = []
        mine = os.path.join(self.tmp, 'mine')
        apk, hdog = self.own_files(mine)
        self.modes = ['stopped']
        self.assertEqual(self.run_setup('b', mine), 15, self.text)
        self.assertIn('Start RETUBED.exe again', self.text)
        self.assertNotIn('Set Up', self.text)
        self.modes = ['fail', 'ok']
        # last time's files [Y]; after the failure: try again [Y]
        code = self.run_setup('', '')
        self.assertEqual(code, 0, self.text)
        self.assertIn('Last time you picked these files', self.text)
        self.assertIn(os.path.join(self.data, 'logs'), self.text)
        calls = self.build_calls()
        self.assertEqual(len(calls), 3)
        self.assertTrue(all(c == calls[0] for c in calls), 'every run calls rl_build.py the same way: it resumes')

    def test_another_build_in_this_folder_is_said_and_nothing_is_done(self):
        import test_rl_release as TR
        with TR.HeldLock(self.data) as first:
            self.assertEqual(first.said, 'held')
            before = TR.snapshot(self.data)
            code = self.run_setup('a')
            self.assertEqual(code, FR.RB.EXIT['busy'], self.text)
            self.assertEqual(self.text.strip().splitlines()[0], FR.RB.BUSY_LINE)
            self.assertEqual(self.prompts, ['\nPress Enter to close this window.'], 'nothing asked')
            self.assertEqual(self.build_calls(), [])
            self.assertEqual(self.adb_calls(), [])
            self.assertEqual(TR.snapshot(self.data), before)
        # the build step itself finds the folder taken (another build started meanwhile): said once, no "try again"
        self.dev_state['devices'] = []
        mine = os.path.join(self.tmp, 'mine')
        self.own_files(mine)
        self.modes = ['busy']
        self.assertEqual(self.run_setup('b', mine), 18, self.text)
        self.assertEqual(self.text.count(FR.RB.BUSY_LINE), 1, self.text)
        self.assertNotIn('Try again', self.text)
        self.assertNotIn('The build stopped', self.text)

    def test_no_headset_then_quit(self):
        self.dev_state['devices'] = []
        # [a]; no headset: q (go back); menu: q
        code = self.run_setup('a', 'q', 'q')
        self.assertEqual(code, FR.EXIT_QUIT, self.text)
        self.assertIn('No headset found', self.text)
        self.assertIn('Developer mode', self.text)
        self.assertIn('The game files were not copied', self.text)
        self.assertEqual(self.build_calls(), [])

    def test_closed_input_stops_cleanly(self):
        code = self.run_setup()
        self.assertEqual(code, 15)
        self.assertIn('Stopped.', self.text)
        self.stop_server.assert_called()

    def test_headset_mode(self):
        code = self.run_setup(extra=['--headset', 'status', '--adb', self.adb])
        self.assertEqual(code, H.EXIT_OK, self.text)
        self.assertIn('Quest 3', self.text)
        self.assertTrue(self.prompts[-1].strip().startswith('Press Enter to close'))
        self.stop_server.assert_called()
        self.assertFalse(H.GUIDED)


class PathTests(unittest.TestCase):
    def test_dragged_paths(self):
        p = os.path.join(os.path.abspath(os.sep), 'a b', 'x.apk')
        for typed in (f'"{p}"', f"'{p}'", f"& '{p}'", f'  {p}  '):
            self.assertEqual(FR.clean_path(typed), p)

    def test_find_in_prefers_the_apk_name(self):
        with tempfile.TemporaryDirectory() as t:
            for rel in ('other.apk', 'sub/com.rustltd.h3vr2.apk', 'sub/com.rustltd.h3vr2/footlong.base.hdog'):
                TH.put(os.path.join(t, *rel.split('/')), b'x')
            apk, hdog = FR.find_in(t)
            self.assertEqual(os.path.basename(apk), 'com.rustltd.h3vr2.apk')
            self.assertEqual(os.path.basename(hdog), 'footlong.base.hdog')

    def test_plain_words(self):
        self.assertEqual(FR.plain('Install the game again (RecompLauncher: Manage > Verify / Reinstall).'),
                         'Unpack the RETUBED zip again.')
        self.assertEqual(FR.plain('Free some space, then press Set Up again.'),
                         'Free some space, then start RETUBED.exe again.')


class LayoutTests(unittest.TestCase):
    """headset.py and rl_play.py find RETUBED.exe's folder above app\\ (and the earlier layout still works)"""

    def make(self, t, with_app=True):
        top = os.path.join(t, 'RETUBED')
        app = os.path.join(top, 'app') if with_app else top
        conv = os.path.join(app, 'converter', 'recomp')
        os.makedirs(conv)
        TH.put(os.path.join(app, 'release.json'), b'{}')
        TH.put(os.path.join(top, 'RETUBED.exe'), b'MZ')
        return top, app, conv

    def test_app_layout(self):
        with tempfile.TemporaryDirectory() as t:
            top, app, conv = self.make(t)
            with mock.patch.object(H, 'HERE', conv), mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop('RECOMPLAUNCHER_DATA', None)
                self.assertEqual(H.release_root(), app)
                self.assertEqual(H.top_root(), top)
                self.assertEqual(H.data_dir(), os.path.join(top, 'recompdata'))
                self.assertEqual(H.default_out(), os.path.join(top, 'recompdata', 'game_files'))
                self.assertEqual(H.where_to_put_adb(), top)
                cands = H.adb_candidates()
                self.assertIn(os.path.join(app, 'platform-tools', 'adb.exe' if os.name == 'nt' else 'adb'), cands)
            self.assertEqual(RP.top_folder(os.path.join(app, 'converter')), top)

    def test_earlier_layout(self):
        with tempfile.TemporaryDirectory() as t:
            top, app, conv = self.make(t, with_app=False)
            with mock.patch.object(H, 'HERE', conv):
                os.environ.pop('RECOMPLAUNCHER_DATA', None)
                self.assertEqual(H.top_root(), top)
                self.assertEqual(H.data_dir(), os.path.join(top, 'recompdata'))
            self.assertEqual(RP.top_folder(os.path.join(top, 'converter')), top)


if __name__ == '__main__':
    unittest.main()
