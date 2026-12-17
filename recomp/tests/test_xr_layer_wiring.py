"""RETUBED's OpenXR layer for the Vulkan start (recomp/player/xr_layer) in the launcher, the game folder, and the
release: the environment launch.py gives the game, rl_play.py's choice by runtime and its override, the two files in a
game folder (assemble.py, rl_build.py) and in a release (build_release.py), and the logs zip. Nothing here builds the
layer with a compiler (test_xr_layer.py does) or starts the game."""
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import warnings
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
RECOMP = os.path.normpath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(RECOMP, 'release'))
sys.path.insert(0, os.path.join(RECOMP, 'player'))
sys.path.insert(0, RECOMP)
import assemble as AS  # noqa: E402
import rl_play as RP  # noqa: E402

LINK = r'C:\Program Files\Oculus\Support\oculus-runtime\oculus_openxr_64.json'
VD = r'C:\Program Files\Virtual Desktop Streamer\OpenXR\virtualdesktop-openxr.json'
STEAMVR = r'C:\Program Files (x86)\Steam\steamapps\common\SteamVR\steamxr_win64.json'


def put(path, text='x'):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def layer_files(folder):
    for f in AS.XR_LAYER_FILES:
        put(os.path.join(folder, f), f)


def load_launcher(game):
    """recomp/player/launcher.py as the game folder's launch.py (its HERE is the game folder)"""
    spec = importlib.util.spec_from_file_location('launch_under_test', os.path.join(RECOMP, 'player', 'launcher.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.HERE = game
    return m


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.game = os.path.join(self.tmp, 'recompdata', 'game')
        self.logs = os.path.join(self.tmp, 'recompdata', 'logs', 'game')


class GameEnvironmentTests(Base):
    """launcher.py (launch.py in the game folder): what the game's own environment gets"""

    def setUp(self):
        super().setUp()
        self.L = load_launcher(self.game)
        layer_files(os.path.join(self.game, 'xr_layer'))
        self.folder = os.path.join(self.game, 'xr_layer')

    def test_on_names_the_layer_first_and_keeps_what_was_there(self):
        env = {'RETUBED_XR_LAYER': 'on', 'XR_API_LAYER_PATH': r'C:\other\layers',
               'XR_ENABLE_API_LAYERS': 'XR_APILAYER_OTHER'}
        self.assertTrue(self.L.xr_layer_env(env, self.logs, '20261216_170000'))
        self.assertEqual(env['XR_API_LAYER_PATH'], self.folder + os.pathsep + r'C:\other\layers')
        self.assertEqual(env['XR_ENABLE_API_LAYERS'], 'XR_APILAYER_RETUBED_vulkan_start' + os.pathsep + 'XR_APILAYER_OTHER')
        self.assertEqual(env['RETUBED_XR_LAYER_LOG'], os.path.join(self.logs, 'xr_layer_20261216_170000.txt'))
        # a second time (the launcher's start again) adds nothing twice
        self.L.xr_layer_env(env, self.logs, '20261216_170000')
        self.assertEqual(env['XR_API_LAYER_PATH'].split(os.pathsep), [self.folder, r'C:\other\layers'])
        self.assertEqual(env['XR_ENABLE_API_LAYERS'].split(os.pathsep), ['XR_APILAYER_RETUBED_vulkan_start', 'XR_APILAYER_OTHER'])

    def test_on_without_earlier_values(self):
        env = {'RETUBED_XR_LAYER': 'on'}
        self.assertTrue(self.L.xr_layer_env(env, self.logs, 's'))
        self.assertEqual((env['XR_API_LAYER_PATH'], env['XR_ENABLE_API_LAYERS']),
                         (self.folder, 'XR_APILAYER_RETUBED_vulkan_start'))

    def manifest(self, path):
        """a runtime manifest with the base name of path, in this test's folder (the runtime check wants the file)"""
        p = os.path.join(self.tmp, 'runtimes', os.path.basename(path))
        put(p, '{}')
        return p

    def test_off_unset_desktop_and_missing_folder_change_nothing(self):
        link, vd = self.manifest(LINK), self.manifest(VD)
        for env, desktop in (({'RETUBED_XR_LAYER': 'off', 'XR_RUNTIME_JSON': link}, False), ({'XR_RUNTIME_JSON': vd}, False),
                             ({'RETUBED_XR_LAYER': 'on'}, True), ({'XR_RUNTIME_JSON': link}, True)):
            before = dict(env, XR_ENABLE_API_LAYERS='XR_APILAYER_OTHER')
            got = dict(before)
            self.assertFalse(self.L.xr_layer_env(got, self.logs, 's', desktop=desktop))
            self.assertEqual(got, before)
        shutil.rmtree(self.folder)
        env = {'RETUBED_XR_LAYER': 'on'}
        self.assertFalse(self.L.xr_layer_env(env, self.logs, 's'))
        self.assertEqual(env, {'RETUBED_XR_LAYER': 'on'})

    def test_unset_is_the_release_rule_for_a_start_by_hand(self):
        # RETUBED.cmd in a folder convert.py built: nobody sets RETUBED_XR_LAYER, launch.py decides by the runtime
        link = self.manifest(LINK)
        env = {'XR_RUNTIME_JSON': link}
        self.assertTrue(self.L.xr_layer_env(env, self.logs, 's'))
        self.assertEqual(env['XR_ENABLE_API_LAYERS'], 'XR_APILAYER_RETUBED_vulkan_start')
        for rt in (VD, STEAMVR):
            env = {'XR_RUNTIME_JSON': self.manifest(rt)}
            self.assertFalse(self.L.xr_layer_env(env, self.logs, 's'), rt)
        # a manifest that is not there counts as no runtime, as in rl_play.py
        self.assertEqual(self.L.openxr_runtime({'XR_RUNTIME_JSON': os.path.join(self.tmp, 'oculus_openxr_64.json')}), '')
        self.assertFalse(self.L.xr_layer_env({'XR_RUNTIME_JSON': os.path.join(self.tmp, 'oculus_openxr_64.json')},
                                             self.logs, 's'))
        with mock.patch.object(self.L, 'openxr_runtime', lambda env: ''):
            self.assertFalse(self.L.xr_layer_env({}, self.logs, 's'))
        # the registry's ActiveRuntime when XR_RUNTIME_JSON is not set (as the OpenXR loader reads it)
        with mock.patch.object(self.L, 'openxr_runtime', lambda env: LINK):
            self.assertTrue(self.L.xr_layer_env({}, self.logs, 's'))
        self.assertTrue(self.L.xr_layer_env({'RETUBED_XR_LAYER': 'maybe', 'XR_RUNTIME_JSON': link}, self.logs, 's'))

    def test_the_rule_is_rl_plays(self):
        for rt in (LINK, r'C:\x\OCULUS_OPENXR.json', VD, STEAMVR, ''):
            for given in (None, 'on', 'off', ' OFF ', 'maybe'):
                for desktop in (False, True):
                    env = {'XR_RUNTIME_JSON': rt} if rt else {}
                    if given is not None:
                        env['RETUBED_XR_LAYER'] = given
                    with mock.patch.object(self.L, 'openxr_runtime', lambda e, rt=rt: rt):
                        mine = self.L.xr_layer_wanted(env, desktop)
                    self.assertEqual(mine, RP.xr_layer_choice(rt or None, desktop, env=env)[0], (rt, given, desktop))
        self.assertEqual(self.L.LINK_RUNTIME, RP.LINK_RUNTIME.pattern)

    def test_another_folder(self):
        # play.py: the layer beside the development build's program
        other = os.path.join(self.tmp, 'build', 'xr_layer')
        layer_files(other)
        env = {'RETUBED_XR_LAYER': 'on'}
        self.assertTrue(self.L.xr_layer_env(env, self.logs, 's', folder=other))
        self.assertEqual(env['XR_API_LAYER_PATH'], other)
        self.assertFalse(self.L.xr_layer_env({'RETUBED_XR_LAYER': 'on'}, self.logs, 's',
                                             folder=os.path.join(self.tmp, 'none')))

    def run_main(self, argv, environ):
        """launch.py's main with a stand-in game program: the environment it would get"""
        put(os.path.join(self.game, 'recomp_player.json'), json.dumps({'exe': 'RETUBED.exe', 'content': 'Content', 'env': {}}))
        put(os.path.join(self.game, 'RETUBED.exe'))
        put(os.path.join(self.game, 'Content', 'footlong.base.hdog'))
        put(os.path.join(self.game, 'RETUBED_Data', 'Managed', 'FMODUnity.dll'))
        put(os.path.join(self.game, 'RETUBED_Data', 'Plugins', 'x86_64', 'fmodstudio.dll'))
        seen = []

        def fake_run(cmd, env=None, **kw):
            seen.append(env)
            return mock.Mock(returncode=0)
        with mock.patch.object(self.L.subprocess, 'run', fake_run), mock.patch.object(sys, 'argv', ['launch.py'] + argv), \
                mock.patch.dict(os.environ, environ, clear=False), mock.patch('sys.stdout', io.StringIO()), \
                self.assertRaises(SystemExit):
            for k in ('XR_API_LAYER_PATH', 'XR_ENABLE_API_LAYERS', 'RETUBED_XR_LAYER_LOG', 'XR_RUNTIME_JSON'):
                os.environ.pop(k, None)
            self.L.main()
        return seen[0]

    def test_the_game_gets_it_through_main(self):
        env = self.run_main(['--no-sound'], {'RETUBED_XR_LAYER': 'on', 'RETUBED_LOGS': self.logs,
                                             'RETUBED_LOG_STAMP': '20261216_170000'})
        self.assertEqual(env['XR_ENABLE_API_LAYERS'], 'XR_APILAYER_RETUBED_vulkan_start')
        self.assertEqual(env['XR_API_LAYER_PATH'], self.folder)
        self.assertEqual(env['RETUBED_XR_LAYER_LOG'], os.path.join(self.logs, 'xr_layer_20261216_170000.txt'))
        env = self.run_main(['--no-sound', '--desktop'], {'RETUBED_XR_LAYER': 'on', 'RETUBED_LOGS': self.logs})
        self.assertNotIn('XR_ENABLE_API_LAYERS', env)
        env = self.run_main(['--no-sound'], {'RETUBED_XR_LAYER': 'off', 'RETUBED_LOGS': self.logs})
        self.assertNotIn('XR_ENABLE_API_LAYERS', env)
        # by hand (RETUBED.cmd): nothing given, the runtime decides
        with mock.patch.object(self.L, 'openxr_runtime', lambda env: LINK):
            env = self.run_main(['--no-sound'], {'RETUBED_LOGS': self.logs})
        self.assertEqual(env['XR_ENABLE_API_LAYERS'], 'XR_APILAYER_RETUBED_vulkan_start')
        with mock.patch.object(self.L, 'openxr_runtime', lambda env: VD):
            env = self.run_main(['--no-sound'], {'RETUBED_LOGS': self.logs})
        self.assertNotIn('XR_ENABLE_API_LAYERS', env)


class ChoiceTests(Base):
    """rl_play.py: the layer is asked for with the Quest Link / Air Link runtime only, or as given from outside"""

    def test_by_runtime(self):
        self.assertTrue(RP.xr_layer_choice(LINK, env={})[0])
        self.assertTrue(RP.xr_layer_choice(r'C:\x\OCULUS_OPENXR.json', env={})[0])
        for rt in (VD, STEAMVR, None, '(none found, Wine)'):
            self.assertFalse(RP.xr_layer_choice(rt, env={})[0], rt)
        self.assertIn('Quest Link / Air Link', RP.xr_layer_choice(LINK, env={})[1])

    def test_the_override_wins_on_any_runtime_but_never_without_a_headset(self):
        self.assertEqual(RP.xr_layer_choice(VD, env={'RETUBED_XR_LAYER': 'on'}),
                         (True, 'RETUBED_XR_LAYER=on given from outside'))
        self.assertEqual(RP.xr_layer_choice(LINK, env={'RETUBED_XR_LAYER': ' OFF '}),
                         (False, 'RETUBED_XR_LAYER=off given from outside'))
        self.assertTrue(RP.xr_layer_choice(LINK, env={'RETUBED_XR_LAYER': 'maybe'})[0], 'anything else: automatic')
        self.assertFalse(RP.xr_layer_choice(None, desktop=True, env={'RETUBED_XR_LAYER': 'on'})[0])


# a stand-in for launch.py: writes what it was given
FAKE_LAUNCH = """import os, sys
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'seen.txt'), 'w') as f:
    f.write(os.environ.get('RETUBED_XR_LAYER', '(unset)'))
sys.exit(0)
"""


class PlayTests(Base):
    """rl_play.main: what launch.py is told, and the play log's line"""

    def setUp(self):
        super().setUp()
        put(os.path.join(self.game, RP.STAMP), '{}')
        put(os.path.join(self.game, 'recomp_player.json'), json.dumps({'exe': 'RETUBED.exe', 'content': 'Content', 'env': {}}))
        put(os.path.join(self.game, 'launch.py'), FAKE_LAUNCH)
        for p in (mock.patch.dict(os.environ, {}, clear=False), mock.patch.object(sys, 'argv', list(sys.argv))):
            p.start()
            self.addCleanup(p.stop)
        for k in ('RETUBED_LOGS', 'RECOMPLAUNCHER_DATA', 'RETUBED_XR_LAYER'):
            os.environ.pop(k, None)

    def tearDown(self):
        if RP._log:
            RP._log.close()
            RP._log = None

    def play(self, rt, argv=(), given=None):
        # rl_play.main sets RETUBED_XR_LAYER in its own process for launch.py: one main per process, as in a start
        os.environ.pop('RETUBED_XR_LAYER', None)
        if given:
            os.environ['RETUBED_XR_LAYER'] = given
        with mock.patch.object(RP, 'openxr_runtime', lambda: rt), mock.patch('sys.stderr', io.StringIO()), \
                warnings.catch_warnings():
            warnings.simplefilter('ignore', ResourceWarning)
            RP.main(['--game', self.game] + list(argv))
        self.tearDown()
        logs = os.path.join(self.tmp, 'recompdata', 'logs')
        play = sorted(n for n in os.listdir(logs) if n.startswith('play_'))[-1]
        with open(os.path.join(logs, play), encoding='utf-8') as f:
            text = f.read()
        with open(os.path.join(self.game, 'seen.txt'), encoding='utf-8') as f:
            seen = f.read()
        os.remove(os.path.join(logs, play))
        return seen, text

    def test_link_asks_for_it(self):
        layer_files(os.path.join(self.game, 'xr_layer'))
        seen, text = self.play(LINK)
        self.assertEqual(seen, 'on')
        self.assertIn('OpenXR layer for the Vulkan start: asked for (the OpenXR runtime is Quest Link / Air Link '
                      '(oculus_openxr_64.json))', text)

    def test_another_runtime_does_not_and_the_override_does(self):
        layer_files(os.path.join(self.game, 'xr_layer'))
        seen, text = self.play(VD)
        self.assertEqual(seen, '(unset)')
        self.assertIn('OpenXR layer for the Vulkan start: not asked for (the OpenXR runtime is another '
                      '(virtualdesktop-openxr.json))', text)
        seen, text = self.play(VD, given='on')
        self.assertEqual(seen, 'on')
        self.assertIn('asked for (RETUBED_XR_LAYER=on given from outside)', text)
        seen, _ = self.play(LINK, given='off')
        self.assertEqual(seen, 'off')     # kept: launch.py would otherwise find the runtime again

    def test_a_desktop_start_and_a_folder_without_it(self):
        seen, text = self.play(LINK, ['--desktop'])
        self.assertEqual(seen, '(unset)')
        self.assertIn('not asked for (a start without a headset)', text)
        seen, text = self.play(LINK)                     # no xr_layer folder in this game folder
        self.assertIn('asked for (the OpenXR runtime is Quest Link / Air Link (oculus_openxr_64.json)), but this game '
                      'folder has none, so the game starts without it', text)


class GameFolderTests(Base):
    def test_place_puts_exactly_the_two_files(self):
        src = os.path.join(self.tmp, 'built')
        layer_files(src)
        put(os.path.join(src, 'standin', 'standin_runtime.json'))       # the checks' stand-in stays out
        put(os.path.join(self.game, 'xr_layer', 'old_layer.json'))     # anything there before goes
        record = {}
        self.assertEqual(AS.place_xr_layer(src, self.game, record), list(AS.XR_LAYER_FILES))
        self.assertEqual(sorted(os.listdir(os.path.join(self.game, 'xr_layer'))), sorted(AS.XR_LAYER_FILES))
        self.assertEqual(sorted(record), sorted('xr_layer/' + f for f in AS.XR_LAYER_FILES))
        # a source without the layer: the folder goes, the game starts as without it
        self.assertEqual(AS.place_xr_layer(os.path.join(self.tmp, 'none'), self.game), [])
        self.assertFalse(os.path.exists(os.path.join(self.game, 'xr_layer')))
        self.assertEqual(AS.place_xr_layer(None, self.game), [])

    def test_the_names_agree(self):
        sys.path.insert(0, os.path.join(RECOMP, 'player', 'xr_layer'))
        import build_xr_layer as BX
        self.assertEqual(AS.XR_LAYER_FILES, (BX.DLL, BX.MANIFEST))
        L = load_launcher(self.game)
        self.assertEqual((L.XR_LAYER + '.json', L.XR_LAYER_DIR), (BX.MANIFEST, AS.XR_LAYER_DIR))
        self.assertEqual((RP.XR_LAYER_MANIFEST, RP.XR_LAYER_DIR), (BX.MANIFEST, AS.XR_LAYER_DIR))
        with open(os.path.join(RECOMP, 'player', 'xr_layer', BX.MANIFEST), encoding='utf-8') as f:
            self.assertEqual(json.load(f)['api_layer']['name'], L.XR_LAYER)

    def test_the_setup_step_places_it_from_the_release(self):
        import rl_build as RB
        install = os.path.join(self.tmp, 'install')
        layer_files(os.path.join(install, 'xr_layer'))
        notes = []
        b = RB.Build.__new__(RB.Build)
        b.install, b.game = install, self.game
        b.p = mock.Mock(note=notes.append)
        b.release = {'layout': {'xr_layer': 'xr_layer'}}
        put(os.path.join(self.game, 'xr_layer', 'stale.json'))
        b.place_xr_layer()
        self.assertEqual(sorted(os.listdir(os.path.join(self.game, 'xr_layer'))), sorted(AS.XR_LAYER_FILES))
        self.assertIn('OpenXR layer: retubed_xr_layer.dll, XR_APILAYER_RETUBED_vulkan_start.json in xr_layer', notes)
        b.release = {'layout': {}}                     # a release built without it
        b.place_xr_layer()
        self.assertFalse(os.path.exists(os.path.join(self.game, 'xr_layer')))
        self.assertIn('OpenXR layer: not in this release, the game starts without it', notes)


class ReleaseTests(Base):
    def test_the_release_carries_the_two_files(self):
        import build_release as BR
        stage = os.path.join(self.tmp, 'app')
        os.makedirs(stage)

        def fake_build(out):
            layer_files(out)
            put(os.path.join(out, 'standin', 'standin_runtime.dll'))
            print('built:', out)
            return 0
        with mock.patch.object(BR, 'log', lambda m: None):
            self.assertEqual(BR.place_xr_layer(stage, build=fake_build), 'xr_layer')
        self.assertEqual(sorted(os.listdir(os.path.join(stage, 'xr_layer'))), sorted(AS.XR_LAYER_FILES))
        self.assertEqual(BR.component_of('xr_layer/retubed_xr_layer.dll'), 'RETUBED (own files)')

    def test_without_the_compiler_the_release_goes_on_without_it(self):
        import build_release as BR
        stage = os.path.join(self.tmp, 'app')
        os.makedirs(stage)
        said = []

        def no_tools(out):
            print('tools not found: MSVC cl.exe/link.exe')
            return 3
        with mock.patch.object(BR, 'log', said.append):
            self.assertIsNone(BR.place_xr_layer(stage, build=no_tools))
        self.assertFalse(os.path.exists(os.path.join(stage, 'xr_layer')))
        self.assertEqual(len(said), 1)
        self.assertIn('OpenXR layer: NOT BUILT (tools not found: MSVC cl.exe/link.exe)', said[0])


class ConvertTests(Base):
    """convert.py's assemble stage: the layer built and handed to assemble.py when a compiler is there, left out with one
    line when not, and not built at all with --no-xr-layer (the release's setup step passes it)"""

    def setUp(self):
        super().setUp()
        import convert as CV
        self.CV = CV
        self.BX = CV.xr_layer_tools()
        self.work = os.path.join(self.tmp, 'work')
        os.makedirs(self.work)
        self.said = []
        p = mock.patch.object(CV, 'log', self.said.append)
        p.start()
        self.addCleanup(p.stop)

    def ctx(self, off=False):
        stages = {'content': {'output': 'c'}, 'stubs': {'output': 's'}}
        work = self.work
        return mock.Mock(a=mock.Mock(no_xr_layer=off, empty_player=os.path.join(self.tmp, 'player'), vendor=None,
                                     settings_from_apk=False, content_mode='link', data=os.path.join(self.tmp, 'x.hdog')),
                         m=mock.Mock(stage=lambda s: stages.get(s)), p=lambda *parts: os.path.join(work, *parts),
                         apk=os.path.join(self.tmp, 'x.apk'), out=os.path.join(self.tmp, 'out'), root=self.tmp)

    def assemble_cmd(self, c, build):
        """the assemble.py command convert.py runs (assemble.py itself stands still)"""
        seen = []

        def fake_run(cmd, **kw):
            seen.append(cmd)
            return mock.Mock(returncode=0, stdout='', stderr='')
        with mock.patch.object(self.BX, 'build', build), mock.patch.object(self.CV.subprocess, 'run', fake_run):
            self.CV.assemble_run(c)
        return seen[0]

    def test_with_a_compiler_assemble_gets_the_layer(self):
        def fake_build(out):
            layer_files(out)
            put(os.path.join(out, 'standin', 'standin_runtime.json'))
            return 0
        cmd = self.assemble_cmd(self.ctx(), fake_build)
        self.assertEqual(cmd[cmd.index('--xr-layer') + 1], os.path.join(self.work, 'xr_layer'))
        self.assertIn('assemble: OpenXR layer built', self.said)

    def test_without_a_compiler_one_line_and_the_game_goes_without_it(self):
        def no_tools(out):
            print('tools not found: MSVC cl.exe/link.exe, Windows SDK kernel32.lib')
            return 3
        cmd = self.assemble_cmd(self.ctx(), no_tools)
        self.assertNotIn('--xr-layer', cmd)
        layer_lines = [s for s in self.said if 'OpenXR layer' in s]
        self.assertEqual(len(layer_lines), 1)
        self.assertIn('OpenXR layer not built (tools not found: MSVC cl.exe/link.exe, Windows SDK kernel32.lib). The '
                      'game works without it.', layer_lines[0])

    def test_a_failed_build_is_not_used(self):
        def half(out):
            os.makedirs(out, exist_ok=True)
            put(os.path.join(out, self.BX.MANIFEST))       # the manifest without its DLL
            return 0
        cmd = self.assemble_cmd(self.ctx(), half)
        self.assertNotIn('--xr-layer', cmd)
        self.assertTrue(any('its files are missing after the build' in s for s in self.said))

    def test_switched_off_nothing_is_built(self):
        def must_not_build(out):
            raise AssertionError('built with --no-xr-layer')
        cmd = self.assemble_cmd(self.ctx(off=True), must_not_build)
        self.assertNotIn('--xr-layer', cmd)
        self.assertFalse([s for s in self.said if 'OpenXR layer' in s])
        self.assertFalse(os.path.exists(os.path.join(self.work, 'xr_layer')))

    def test_the_fingerprint(self):
        c = self.ctx()
        with mock.patch.object(self.BX, 'find_msvc_bin', lambda: None):
            without = self.CV.xr_layer_fp(c)
        with mock.patch.object(self.BX, 'find_msvc_bin', lambda: 'cl'), \
                mock.patch.object(self.BX, 'find_kernel32_lib_dir', lambda: 'sdk'):
            with_tools = self.CV.xr_layer_fp(c)
        self.assertTrue(without and with_tools)
        self.assertNotEqual(without, with_tools, 'a compiler installed later assembles the game again')
        self.assertEqual(self.CV.xr_layer_fp(self.ctx(off=True)), '', 'switched off: the fingerprint is as before')

    def test_the_release_setup_switches_it_off(self):
        import rl_build as RB
        import inspect
        self.assertIn("'--no-xr-layer'", inspect.getsource(RB.Build.convert))


class LogsZipTests(Base):
    def test_the_layer_log_goes_with_its_session(self):
        import gui as G
        st = '20261216_170000'
        logs = os.path.join(self.tmp, 'recompdata', 'logs')
        put(os.path.join(logs, f'play_{st}.log'), 'play')
        put(os.path.join(logs, 'game', f'player_{st}.log'), 'engine')
        put(os.path.join(logs, 'game', f'xr_layer_{st}.txt'), 'layer')
        put(os.path.join(logs, 'game', 'xr_layer_20261216_160000.txt'), 'another session')
        sessions = G.log_sessions(os.path.join(self.tmp, 'recompdata'), game_logs=os.path.join(self.tmp, 'none'), crashes=[])
        names = [z for _, z in sessions[0]['files']]
        self.assertIn(f'engine/xr_layer_{st}.txt', names)
        self.assertNotIn('engine/xr_layer_20261216_160000.txt', names)


if __name__ == '__main__':
    unittest.main()
