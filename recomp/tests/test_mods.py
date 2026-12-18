"""recomp/release/mods.py and its use by gui.py (mods on|off, status, logs) and rl_play.py (the game start): BepInEx
support, off by default. A local stand-in zip takes the place of the download; nothing here uses the network (but
the address that is refused), opens a window, or starts the game."""
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import sys
import unittest
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'release')))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..')))
import gui as G  # noqa: E402
import headset as H  # noqa: E402
import mods as M  # noqa: E402
import rl_play as RP  # noqa: E402
import test_first_run as TF  # noqa: E402  (its fixture: a data folder, Windows user folder elsewhere)
import test_gui as TG  # noqa: E402  (run_cmd)
import test_headset as TH  # noqa: E402

U = G.U
REAL_PIN = dict(M.PIN)
LAUNCHER = os.path.normpath(os.path.join(HERE, '..', 'player', 'launcher.py'))
PROXY_BYTES = b'MZ stand-in for UnityDoorstop winhttp.dll'


def stand_in(path, proxy=PROXY_BYTES, more=b''):
    """a zip laid out as the BepInEx release (and one name that must never be unpacked) -> PIN for it"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('.doorstop_version', '4.0.0')
        z.writestr('changelog.txt', 'stand-in')
        z.writestr('doorstop_config.ini', '[General]\nenabled = true\n')
        z.writestr('winhttp.dll', proxy)
        z.writestr('BepInEx/core/BepInEx.Preloader.dll', b'MZ preloader' + more)
        z.writestr('BepInEx/core/BepInEx.dll', b'MZ bepinex')
        z.writestr('BepInEx/core/0Harmony.dll', b'MZ harmony')
        z.writestr('../outside.txt', b'never unpacked')
    blob = TH.rd(path)
    return dict(M.PIN, zip='BepInEx_stand_in.zip', size=len(blob), sha256=hashlib.sha256(blob).hexdigest(),
                winhttp_sha256=hashlib.sha256(proxy).hexdigest())


def fake_game(game, exe='RETUBED.exe'):
    """a built game folder as far as rl_play.py and launch.py (recomp/player/launcher.py) look at it"""
    TH.put(os.path.join(game, 'rl_build_stamp.json'), b'{}')
    TH.put(os.path.join(game, exe), b'MZ game')
    TH.put(os.path.join(game, 'Content', 'footlong.base.hdog'), b'HDOG\0')
    TH.put(os.path.join(game, 'RETUBED_Data', 'Managed', 'FMODUnity.dll'), b'MZ')
    TH.put(os.path.join(game, 'RETUBED_Data', 'Plugins', 'x86_64', 'fmodstudio.dll'), b'MZ')
    TH.put(os.path.join(game, 'recomp_player.json'), json.dumps(
        {'exe': exe, 'content': 'Content', 'apk': 'x.apk', 'container': 'y.hdog', 'kit_tools': 'tools', 'env': {}}).encode())
    shutil.copyfile(LAUNCHER, os.path.join(game, 'launch.py'))


class ModsTest(TF.FirstRunTest):
    def setUp(self):
        super().setUp()
        p = mock.patch.dict(os.environ, {'RETUBED_VENTURE_ROOT': os.path.join(self.tmp, 'no Venture here')})
        p.start()
        self.addCleanup(p.stop)
        os.environ.pop(M.SOURCE_ENV, None)
        for obj, name in ((H, 'say'), (H, 'progress_line'), (U, 'say'), (U, 'show_progress')):
            p = mock.patch.object(obj, name, getattr(obj, name))
            p.start()
            self.addCleanup(p.stop)
        self.zip = os.path.join(self.tmp, 'mirror', 'BepInEx_stand_in.zip')
        p = mock.patch.dict(M.PIN, stand_in(self.zip))
        p.start()
        self.addCleanup(p.stop)
        self.mods = os.path.join(self.data, 'mods')
        self.game = os.path.join(self.data, 'game')

    run_cmd = TG.GuiTest.run_cmd

    def on(self, *more):
        return self.run_cmd('mods', 'on', '--source', self.zip, *more)

    def cached(self):
        return os.path.join(self.data, 'cache', 'downloads', M.PIN['zip'])

    # ---- turning mods on and off
    def test_on_downloads_checks_and_unpacks_outside_the_game_folder(self):
        self.assertEqual(self.run_cmd('status')['mods'], {'on': False, 'folder': os.path.join(self.mods, 'BepInEx'),
                                                          'version': M.PIN['version'], 'root': self.mods,
                                                          'count': 0, 'enabled': 0, 'bepinex': 0, 'quest': 0,
                                                          'problems': 0, 'quest_available': G.MM.importer() is not None,
                                                          'pending': False, 'console': None,
                                                          'updates': {'auto': False, 'looking': False, 'available': 0, 'ready': 0,
                                                                      'checking': False}})
        self.assertFalse(os.path.exists(self.mods), 'looking makes nothing')
        r = self.on()
        self.assertTrue(r['ok'], self.events)
        self.assertTrue(r['downloaded'])
        self.assertTrue(r['mods']['on'])
        prog = [e for e in self.events if e['e'] == 'progress']
        self.assertEqual(prog[-1]['pct'], 100)
        self.assertTrue(self.run_cmd('status')['mods']['on'])
        bep = os.path.join(self.mods, 'BepInEx')
        self.assertEqual(TH.rd(os.path.join(bep, 'core', 'BepInEx.Preloader.dll')), b'MZ preloader')
        self.assertEqual(sorted(os.listdir(os.path.join(bep, 'core'))), ['0Harmony.dll', 'BepInEx.Preloader.dll', 'BepInEx.dll'])
        for sub in ('plugins', 'patchers', 'config'):
            self.assertTrue(os.path.isdir(os.path.join(bep, sub)), sub)
        self.assertEqual(TH.rd(os.path.join(self.mods, 'doorstop', 'winhttp.dll')), PROXY_BYTES)
        cfg = TH.rd(os.path.join(bep, 'config', 'BepInEx.cfg')).decode('utf-8')
        self.assertRegex(cfg, r'\[Logging\.Console\]\s+(#[^\n]*\n\s*)*Enabled = true')
        self.assertIn('\r\nPreventClose = false\r\n', cfg)
        self.assertIn('\r\nLogLevels = Fatal, Error, Warning, Message, Info\r\n', cfg)
        self.assertRegex(cfg, r'\[Logging\.Disk\]\s+(#[^\n]*\n\s*)*Enabled = true')
        found = [os.path.join(dp, f) for dp, _, fns in os.walk(self.data) for f in fns]
        self.assertFalse([f for f in found if f.endswith(('doorstop_config.ini', 'outside.txt'))], found)
        self.assertFalse(os.path.exists(os.path.join(self.mods, '.new')))
        self.assertFalse(os.path.exists(self.game), 'the game folder is not touched by the switch')
        self.assertEqual(json.loads(TH.rd(os.path.join(self.mods, 'mods.json')))['on'], True)

    def test_on_again_downloads_nothing(self):
        self.assertTrue(self.on()['ok'])
        gone = os.path.join(self.tmp, 'not there.zip')
        r = self.run_cmd('mods', 'on', '--source', gone)
        self.assertEqual((r['ok'], r['downloaded']), (True, False), self.events)
        self.assertTrue(self.run_cmd('mods', 'off')['ok'])
        self.assertFalse(self.run_cmd('status')['mods']['on'])
        r = self.run_cmd('mods', 'on', '--source', gone)
        self.assertEqual((r['ok'], r['downloaded']), (True, False), 'off and on again: no second download')
        # unpacked files lost, the downloaded zip still there: unpacked again from it, not downloaded
        shutil.rmtree(os.path.join(self.mods, 'BepInEx', 'core'))
        self.assertFalse(self.run_cmd('status')['mods']['on'], 'not complete: not on')
        r = self.run_cmd('mods', 'on', '--source', gone)
        self.assertEqual((r['ok'], r['downloaded']), (True, False), self.events)
        self.assertTrue(os.path.isfile(M.preloader(self.data)))

    def test_a_file_that_is_not_the_pinned_one_is_refused(self):
        other = os.path.join(self.tmp, 'elsewhere', 'BepInEx_stand_in.zip')
        stand_in(other, more=b' changed')
        r = self.run_cmd('mods', 'on', '--source', other)
        self.assertFalse(r['ok'])
        self.assertEqual(r['lines'], [G.MM.T('bepinex_wrong_file', version=M.PIN['version'])])
        self.assertFalse(r['mods']['on'])
        self.assertFalse(os.path.exists(M.preloader(self.data)))
        self.assertEqual(os.listdir(os.path.dirname(self.cached())), [], 'the refused file is deleted')
        self.assertNotEqual(M.state(self.data).get('on'), True)
        # longer than the pinned one: refused too
        TH.put(other, TH.rd(self.zip) + b'tail')
        self.assertFalse(self.run_cmd('mods', 'on', '--source', other)['ok'])
        self.assertTrue(self.on()['ok'], 'the right file afterwards')

    def test_no_internet_leaves_mods_off(self):
        r = self.run_cmd('mods', 'on', '--source', 'http://127.0.0.1:9/BepInEx.zip')
        self.assertFalse(r['ok'])
        self.assertEqual(r['lines'], [G.MM.T('bepinex_no_download')])
        self.assertFalse(self.run_cmd('status')['mods']['on'])
        self.assertFalse(os.path.exists(os.path.join(self.mods, 'BepInEx')))

    def test_the_source_can_come_from_the_environment(self):
        with mock.patch.dict(os.environ, {M.SOURCE_ENV: self.zip}):
            r = self.run_cmd('mods', 'on')
        self.assertTrue(r['ok'], self.events)
        self.assertEqual(M.source_of(None), M.PIN['url'])
        self.assertTrue(M.PIN['url'].startswith('https://github.com/BepInEx/BepInEx/releases/download/'))

    def test_a_partial_download_continues(self):
        blob = TH.rd(self.zip)
        half = len(blob) // 2
        TH.put(self.cached() + '.part', blob[:half])
        # the rest is read from where the part stops (a Range request on the release page): a source whose first half
        # is wrong gives the right file only that way
        source = os.path.join(self.tmp, 'mirror2', 'BepInEx_stand_in.zip')
        TH.put(source, b'\0' * half + blob[half:])
        r = self.run_cmd('mods', 'on', '--source', source)
        self.assertTrue(r['ok'], self.events)
        self.assertEqual(TH.rd(self.cached()), blob)
        self.assertFalse(os.path.exists(self.cached() + '.part'))

    def test_a_damaged_part_is_refused_and_the_next_try_works(self):
        blob = TH.rd(self.zip)
        TH.put(self.cached() + '.part', b'\0' * (len(blob) // 2))
        r = self.on()
        self.assertFalse(r['ok'])
        self.assertEqual(r['lines'], [G.MM.T('bepinex_wrong_file', version=M.PIN['version'])])
        self.assertFalse(os.path.exists(self.cached() + '.part'))
        self.assertTrue(self.on()['ok'])
        # an incomplete source: said, and the part stays for the next try
        os.remove(self.cached())
        shutil.rmtree(self.mods)
        short = os.path.join(self.tmp, 'short.zip')
        TH.put(short, blob[:100])
        r = self.run_cmd('mods', 'on', '--source', short)
        self.assertFalse(r['ok'])
        self.assertEqual(r['lines'], [G.MM.T('bepinex_incomplete')])
        self.assertEqual(os.path.getsize(self.cached() + '.part'), 100)
        self.assertTrue(self.on()['ok'], 'continues from the 100 bytes')
        self.assertEqual(TH.rd(self.cached()), blob)

    def test_the_players_own_config_is_never_written_over(self):
        mine = b'[Logging.Console]\nEnabled = true\n'
        TH.put(os.path.join(self.mods, 'BepInEx', 'config', 'BepInEx.cfg'), mine)
        self.assertTrue(self.on()['ok'])
        self.assertEqual(TH.rd(os.path.join(self.mods, 'BepInEx', 'config', 'BepInEx.cfg')), mine)
        os.remove(os.path.join(self.mods, 'BepInEx', 'config', 'BepInEx.cfg'))
        self.assertTrue(self.on()['ok'])
        self.assertEqual(TH.rd(os.path.join(self.mods, 'BepInEx', 'config', 'BepInEx.cfg')),
                         M.CONFIG.replace('\n', '\r\n').encode())
        TH.put(os.path.join(self.mods, 'BepInEx', 'config', 'BepInEx.cfg'), mine)
        self.run_cmd('mods', 'off')
        self.assertTrue(self.on()['ok'])
        self.assertEqual(TH.rd(os.path.join(self.mods, 'BepInEx', 'config', 'BepInEx.cfg')), mine)

    def test_off_keeps_the_plugins_and_takes_winhttp_from_the_game_folder(self):
        fake_game(self.game)
        self.assertTrue(self.on()['ok'])
        plugin = os.path.join(self.mods, 'BepInEx', 'plugins', 'Mine.dll')
        TH.put(plugin, b'MZ plugin')
        M.start(self.data, self.game)
        self.assertTrue(os.path.isfile(os.path.join(self.game, 'winhttp.dll')))
        r = self.run_cmd('mods', 'off')
        self.assertTrue(r['ok'])
        self.assertFalse(r['mods']['on'])
        self.assertFalse(os.path.exists(os.path.join(self.game, 'winhttp.dll')))
        self.assertEqual(TH.rd(plugin), b'MZ plugin')
        self.assertTrue(os.path.isfile(M.preloader(self.data)))
        self.assertIs(M.state(self.data)['on'], False)

    def test_off_when_never_on_makes_nothing(self):
        self.assertTrue(self.run_cmd('mods', 'off')['ok'])
        self.assertFalse(os.path.exists(self.mods))

    # ---- the game start (pure functions on scratch folders)
    def test_start_puts_winhttp_beside_the_game_and_names_bepinex(self):
        fake_game(self.game)
        self.assertEqual(M.start(self.data, self.game), [], 'no mods state: nothing')
        self.assertFalse(os.path.exists(os.path.join(self.game, 'winhttp.dll')))
        self.assertFalse(os.path.exists(self.mods))
        self.assertTrue(self.on()['ok'])
        said = []
        args = M.start(self.data, self.game, said.append)
        self.assertEqual(args, ['--doorstop-enabled', 'true', '--doorstop-target-assembly',
                                os.path.join(os.path.abspath(self.mods), 'BepInEx', 'core', 'BepInEx.Preloader.dll')])
        self.assertTrue(os.path.isabs(args[-1]))
        proxy = os.path.join(self.game, 'winhttp.dll')
        self.assertEqual(TH.rd(proxy), PROXY_BYTES)
        self.assertIn('placed', said[-1])
        M.start(self.data, self.game, said.append)
        self.assertIn('there', said[-1], 'the same file: left as it is')
        TH.put(proxy, b'MZ an older one')
        M.start(self.data, self.game, said.append)
        self.assertEqual(TH.rd(proxy), PROXY_BYTES, 'another file: replaced')
        # off: RETUBED's copy goes, even when the kept copy is gone (it is known by its pinned SHA-256)
        M.save_state(self.data, on=False)
        os.remove(M.kept_proxy(self.data))
        self.assertEqual(M.start(self.data, self.game), [])
        self.assertFalse(os.path.exists(proxy))
        # a winhttp.dll that is not RETUBED's is never removed
        TH.put(proxy, b'MZ somebody else\'s')
        self.assertEqual(M.start(self.data, self.game), [])
        self.assertEqual(TH.rd(proxy), b'MZ somebody else\'s')
        self.assertFalse(M.remove_proxy(self.game, M.kept_proxy(self.data)))

    def test_start_beside_an_exe_in_a_subfolder_and_without_a_game(self):
        self.assertTrue(self.on()['ok'])
        self.assertEqual(M.start(self.data, self.game), [], 'no game folder: nothing')
        fake_game(self.game, exe=os.path.join('bin', 'Game.exe'))
        self.assertTrue(M.start(self.data, self.game))
        self.assertTrue(os.path.isfile(os.path.join(self.game, 'bin', 'winhttp.dll')))
        self.assertFalse(os.path.exists(os.path.join(self.game, 'winhttp.dll')))

    def test_on_but_incomplete_starts_without_mods(self):
        fake_game(self.game)
        self.assertTrue(self.on()['ok'])
        os.remove(M.preloader(self.data))
        said = []
        self.assertEqual(M.start(self.data, self.game, said.append), [])
        self.assertIn('started without mods', said[-1])
        self.assertFalse(os.path.exists(os.path.join(self.game, 'winhttp.dll')))

    # ---- the game's command line, through rl_play.py and the game folder's launch.py
    def play(self, *argv):
        """rl_play.main as RETUBED.exe runs it -> (the game's command line, the argv launch.py got)"""
        calls, handed = [], []
        real_run_path = RP.runpy.run_path

        def run_path(path, run_name=None):
            handed.append(list(sys.argv))
            return real_run_path(path, run_name=run_name)
        env = {k: v for k, v in os.environ.items() if k not in ('RETUBED_LOGS', 'RETUBED_CONTENT', 'RECOMP_CONTAINER')}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch('subprocess.run', side_effect=lambda cmd, **kw: calls.append(cmd) or mock.Mock(returncode=0)), \
                mock.patch.object(RP, 'openxr_runtime', lambda: os.path.join(self.tmp, 'runtime.json')), \
                mock.patch.object(RP.runpy, 'run_path', run_path), mock.patch.object(sys, 'argv', list(sys.argv)), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()), \
                mock.patch.dict(sys.modules):
            # rl_play.py imports `hdog` by name: another test of the suite may have left the developer's own reader
            # under that name (it has no install()); the start script must find the release's
            sys.modules.pop('hdog', None)
            code = RP.main(['--game', self.game] + list(argv))
        if RP._log:
            RP._log.close()
            RP._log = None
        self.assertEqual(code, 0)
        return calls[0], handed[0][1:]

    def today(self, cmd, scene=None, extra=()):
        """the command line launch.py makes without mods (as before mods existed)"""
        exe, content = os.path.join(self.game, 'RETUBED.exe'), os.path.join(self.game, 'Content')
        self.assertRegex(cmd[8], r'player_\d{8}_\d{6}\.log$')
        return [exe, '-force-vulkan', '-porttest-boot', '-footlong-content', content, '-porttest-content', content,
                '-logFile', cmd[8]] + (['-porttest-scene-ref', scene] if scene else []) + ['-porttest-gap-continue'] + list(extra)

    def test_the_game_command_line_with_mods_off_is_as_before(self):
        fake_game(self.game)
        for flags in ((), ('--no-sound',), ('--hub', '--', '-screen-fullscreen', '0')):
            cmd, handed = self.play(*flags)
            self.assertEqual(handed, list(flags), 'launch.py gets the arguments as they came')
            if '--hub' in flags:
                want = self.today(cmd, 'extref://footlong.base/SceneDef_Hub', ['-screen-fullscreen', '0'])
            else:
                want = self.today(cmd)
            self.assertEqual(cmd, want)
            self.assertFalse(os.path.exists(os.path.join(self.game, 'winhttp.dll')))
        self.assertFalse(os.path.exists(self.mods), 'no mods state is made by a start')
        # turned on, then off again: the same as never on
        self.assertTrue(self.on()['ok'])
        self.assertTrue(self.run_cmd('mods', 'off')['ok'])
        cmd, handed = self.play()
        self.assertEqual((cmd, handed), (self.today(cmd), []))

    def test_the_game_command_line_with_mods_on(self):
        fake_game(self.game)
        self.assertTrue(self.on()['ok'])
        target = os.path.abspath(M.preloader(self.data))
        doorstop = ['--doorstop-enabled', 'true', '--doorstop-target-assembly', target]
        cmd, handed = self.play()
        self.assertEqual(handed, ['--'] + doorstop)
        self.assertEqual(cmd, self.today(cmd) + doorstop)
        self.assertEqual(TH.rd(os.path.join(self.game, 'winhttp.dll')), PROXY_BYTES)
        cmd, handed = self.play('--range', '--', '-screen-fullscreen', '0')
        self.assertEqual(handed, ['--range', '--', '-screen-fullscreen', '0'] + doorstop)
        self.assertEqual(cmd, self.today(cmd, 'extref://footlong.base/Scene/Sandbox_IndoorRange',
                                         ['-screen-fullscreen', '0'] + doorstop))
        # --check starts nothing: nothing is added or placed for it
        os.remove(os.path.join(self.game, 'winhttp.dll'))
        self.assertEqual(RP.mods_start(self.data, self.game, ['--check']), ['--check'])
        self.assertFalse(os.path.exists(os.path.join(self.game, 'winhttp.dll')))
        # and off again: the winhttp.dll RETUBED put there goes with the next start
        cmd, _ = self.play()
        self.run_cmd('mods', 'off')
        TH.put(os.path.join(self.game, 'winhttp.dll'), PROXY_BYTES)
        cmd, handed = self.play()
        self.assertEqual((cmd, handed), (self.today(cmd), []))
        self.assertFalse(os.path.exists(os.path.join(self.game, 'winhttp.dll')))

    # ---- the logs zip
    def test_the_logs_zip_says_whether_mods_were_on(self):
        out = os.path.join(self.tmp, 'sent', 'logs.zip')
        with mock.patch.object(H, 'locallow_dir', lambda: os.path.join(self.tmp, 'LocalLow')):
            self.assertTrue(self.run_cmd('logs', '--out', out)['ok'], self.events)
            z = zipfile.ZipFile(out)
            self.assertIn('Mods: off (never turned on)', z.read('about.txt').decode())
            self.assertFalse([n for n in z.namelist() if n.startswith('mods/')])
            z.close()
            self.assertTrue(self.on()['ok'])
            TH.put(os.path.join(self.mods, 'BepInEx', 'plugins', 'Mine.dll'), b'x' * 1234)
            TH.put(os.path.join(self.mods, 'BepInEx', 'plugins', 'Pack', 'Other.dll'), b'y' * 5)
            TH.put(os.path.join(self.mods, 'BepInEx', 'LogOutput.log'), b'[Info   :   BepInEx] Loading [Mine 1.0]')
            self.assertTrue(self.run_cmd('logs', '--out', out)['ok'], self.events)
            with zipfile.ZipFile(out) as z:
                about = z.read('about.txt').decode()
                self.assertEqual(z.read('mods/LogOutput.log'), b'[Info   :   BepInEx] Loading [Mine 1.0]')
            self.assertIn(f'Mods: on (BepInEx {M.PIN["version"]})', about)
            self.assertIn('Plugin files in mods\\BepInEx\\plugins: 2', about)
            self.assertIn('    Mine.dll (1,234 bytes)', about)
            self.assertIn('    Pack/Other.dll (5 bytes)', about)
            self.run_cmd('mods', 'off')
            self.assertTrue(self.run_cmd('logs', '--out', out)['ok'])
            with zipfile.ZipFile(out) as z:
                self.assertIn(f'Mods: off (BepInEx {M.PIN["version"]})', z.read('about.txt').decode())

    # ---- the in-game probe's staging (selftest.py --only mods), with the game run left out
    def test_the_mods_probe_stages_bepinex_outside_the_game_and_cleans_up(self):
        sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'player')))
        import selftest as ST
        self.assertNotIn('mods', ST.probes_for(['port/x.cs']), 'never in the default list')
        self.assertTrue(self.on()['ok'])
        copy = os.path.join(self.tmp, 'game_selftest_mods')
        exe = os.path.join(copy, 'RETUBED.exe')
        TH.put(exe, b'MZ')
        TH.put(os.path.join(copy, 'winhttp.dll'), b'a hard link into the game folder')
        plugin = os.path.join(self.tmp, 'out', 'ModTest.dll')
        TH.put(plugin, b'MZ plugin')
        report = os.path.join(self.tmp, 'report')
        plain = ST.PROBES['mods']
        seen = {}

        def run_probe(name, exe_, content, report_, env, **kw):
            seen.update(flags=ST.PROBES[name][1], proxy=TH.rd(os.path.join(copy, 'winhttp.dll')))
            root = os.path.join(report_, 'mods', 'BepInEx')
            seen['plugins'] = os.listdir(os.path.join(root, 'plugins'))
            with open(os.path.join(root, 'LogOutput.log'), 'w', encoding='utf-8') as f:
                f.write('[Info   :   BepInEx] Loading [RETUBED ModTest 1.0.0]\n'
                        '[Message:RETUBED ModTest] mods: 5 passed, 0 failed\n')
            return dict(probe=name, ok=True, result='5 passed, 0 failed', rc=0)
        with mock.patch.object(ST, 'run_probe', run_probe):
            r = ST.run_mods_probe(exe, 'content', report, {}, self.mods, plugin)
        target = os.path.join(report, 'mods', 'BepInEx', 'core', 'BepInEx.Preloader.dll')
        self.assertEqual(seen['flags'], ['--doorstop-enabled', 'true', '--doorstop-target-assembly', target,
                                         '--enable-console', 'false'])
        self.assertEqual((seen['proxy'], seen['plugins']), (PROXY_BYTES, ['ModTest.dll']))
        self.assertTrue(r['ok'], r)
        self.assertIn('plugin loaded', r['result'])
        self.assertIs(ST.PROBES['mods'], plain)
        self.assertFalse(os.path.exists(os.path.join(copy, 'winhttp.dll')))
        self.assertFalse(os.path.exists(os.path.join(self.mods, 'BepInEx', 'plugins', 'ModTest.dll')), '--mods is only read')
        self.assertTrue(re.search(plain[4], '[Message:RETUBED ModTest] mods: 5 passed, 0 failed'))

    # ---- the pin
    def test_the_pin_is_the_official_release(self):
        pin = REAL_PIN                                 # not the stand-in of setUp
        self.assertTrue(pin['url'].startswith('https://github.com/BepInEx/BepInEx/releases/download/v' + pin['version'] + '/'))
        self.assertTrue(pin['url'].endswith('/' + pin['zip']))
        p = os.environ.get('RETUBED_BEPINEX_ZIP') or os.path.join(HERE, '..', '..', '_analysis', 'work', 'bepinex', 'dl', 'bep.zip')
        if not os.path.isfile(p):
            self.skipTest('no copy of the BepInEx 5.4.23.6 zip (set RETUBED_BEPINEX_ZIP)')
        blob = TH.rd(p)
        self.assertEqual((len(blob), hashlib.sha256(blob).hexdigest()), (pin['size'], pin['sha256']))
        with zipfile.ZipFile(p) as z:
            self.assertEqual(hashlib.sha256(z.read('winhttp.dll')).hexdigest(), pin['winhttp_sha256'])
        # the real zip unpacks as the stand-in does
        data = os.path.join(self.tmp, 'real')
        with mock.patch.dict(M.PIN, pin):
            got = M.enable(data, p)
        self.assertTrue(got['downloaded'] and got['config'])
        self.assertTrue(M.is_on(data))
        self.assertEqual(sorted(os.listdir(os.path.join(data, 'mods', 'doorstop'))), ['.doorstop_version', 'changelog.txt', 'winhttp.dll'])
        self.assertEqual(len(os.listdir(os.path.join(data, 'mods', 'BepInEx', 'core'))), 18)


if __name__ == '__main__':
    unittest.main()
