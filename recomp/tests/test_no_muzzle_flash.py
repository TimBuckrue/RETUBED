"""The game's debug switch -no-muzzle-flash (port/REPAIRS.md #573) given to RETUBED.exe: rl_play.main passes it to the
game folder's launch.py after `--` (where launch.py passes everything to the game as it is), on every try, with and
without mods, on a start without a headset and on a Play (Debug) start, and says so in the play log; absent, nothing is
added. launch.py (recomp/player/launcher.py) also takes it before `--`. A stand-in for launch.py records what it was
given; nothing here starts the game."""
import io
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
import warnings
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'release')))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..')))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'player')))
import rl_play as RP  # noqa: E402
import launcher as LP  # noqa: E402

SWITCH = '-no-muzzle-flash'
LOG_LINE = 'debug switch for the game: -no-muzzle-flash'
REFUSED_LOG = '[XR] [Error  ] xrGetVulkanGraphicsDevice2KHR: XR_ERROR_RUNTIME_FAILURE\nCrash!!!\n'
CRASH = 3765269347

# a stand-in for launch.py: records its arguments (one JSON line per start), writes the engine log under the play log's
# stamp, and ends as plan.json says for this start ([log text, exit code])
FAKE_LAUNCH = """import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
plan = json.load(open(os.path.join(here, 'plan.json')))
runs = os.path.join(here, 'runs.jsonl')
n = len(open(runs).read().splitlines()) if os.path.exists(runs) else 0
text, code = plan[min(n, len(plan) - 1)]
with open(runs, 'a') as f:
    f.write(json.dumps(sys.argv[1:]) + '\\n')
logs = os.environ['RETUBED_LOGS']
os.makedirs(logs, exist_ok=True)
with open(os.path.join(logs, 'player_' + os.environ['RETUBED_LOG_STAMP'] + '.log'), 'w') as f:
    f.write(text)
sys.exit(code)
"""


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def after_dashes(argv):
    return argv[argv.index('--') + 1:] if '--' in argv else []


class PassThroughTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.data = os.path.join(self.tmp, 'recompdata')
        self.game = os.path.join(self.data, 'game')
        put(os.path.join(self.game, RP.STAMP), '{}')
        put(os.path.join(self.game, 'recomp_player.json'), json.dumps({'exe': 'RETUBED.exe', 'content': 'Content', 'env': {}}))
        put(os.path.join(self.game, 'launch.py'), FAKE_LAUNCH)
        for p in (mock.patch.object(RP, 'openxr_runtime', lambda: r'C:\runtime\openxr.json'),
                  mock.patch.object(RP, 'game_processes', lambda game, exe: []),
                  mock.patch.object(RP.time, 'sleep', lambda s: None),
                  mock.patch.dict(os.environ, {}, clear=False), mock.patch.object(sys, 'argv', list(sys.argv))):
            p.start()
            self.addCleanup(p.stop)
        for k in ('RETUBED_LOGS', 'RECOMPLAUNCHER_DATA', 'RETUBED_XR_LAYER'):
            os.environ.pop(k, None)

    def tearDown(self):
        if RP._log:
            RP._log.close()
            RP._log = None

    def runs(self):
        p = os.path.join(self.game, 'runs.jsonl')
        if not os.path.exists(p):
            return []
        with open(p, encoding='utf-8') as f:
            return [json.loads(x) for x in f.read().splitlines()]

    def play(self, args, plan=(('all fine\n', 0),)):
        put(os.path.join(self.game, 'plan.json'), json.dumps([list(x) for x in plan]))
        with mock.patch.object(sys, 'stdout', io.StringIO()), mock.patch.object(sys, 'stderr', io.StringIO()), \
                warnings.catch_warnings():
            warnings.simplefilter('ignore', ResourceWarning)
            code = RP.main(['--game', self.game] + list(args))
        self.tearDown()
        logs = os.path.join(self.data, 'logs')
        play = sorted(n for n in os.listdir(logs) if n.startswith('play_'))[-1]
        with open(os.path.join(logs, play), encoding='utf-8') as f:
            return code, self.runs(), f.read()

    def assertGameGets(self, argv, switch=True):
        """launch.py's own parser on what it was given: the switch reaches the game's command line (extra), once"""
        opts, values, extra, unknown = LP.parse(argv)
        self.assertEqual(unknown, [])
        self.assertEqual(extra.count(SWITCH), 1 if switch else 0, argv)
        return opts, extra

    def test_given_to_retubed_it_goes_after_the_dashes_and_the_play_log_says_so(self):
        code, runs, text = self.play([SWITCH])
        self.assertEqual(code, 0)
        self.assertEqual(runs, [['--', SWITCH]])
        self.assertGameGets(runs[0])
        self.assertEqual(text.count(LOG_LINE), 1, text)
        self.assertIn('the muzzle flash light stays off for this start', text)

    def test_absent_nothing_is_added(self):
        code, runs, text = self.play(['--hub'])
        self.assertEqual(runs, [['--hub']], 'no `--` and no switch added')
        self.assertGameGets(runs[0], switch=False)
        self.assertNotIn('debug switch', text)
        self.assertNotIn(SWITCH, text)

    def test_any_letter_case_and_given_twice_is_passed_once(self):
        code, runs, text = self.play(['-NO-Muzzle-Flash', '--', SWITCH])
        self.assertEqual(runs, [['--', SWITCH]])
        self.assertEqual(text.count(LOG_LINE), 1)

    def test_after_the_dashes_already_it_stays_and_is_logged(self):
        code, runs, text = self.play(['--', '-x', SWITCH])
        self.assertEqual(runs, [['--', '-x', SWITCH]])
        self.assertEqual(text.count(LOG_LINE), 1)

    def test_with_mods_both_go_after_one_set_of_dashes(self):
        extra = ['--doorstop-enabled', 'true', '--doorstop-target-assembly', 'C:\\x\\BepInEx.Preloader.dll']
        stub = types.SimpleNamespace(start=lambda data, game, say: list(extra), T=lambda key: key)
        with mock.patch.dict(sys.modules, {'modman': stub}):
            code, runs, text = self.play([SWITCH])
        self.assertEqual(runs[0].count('--'), 1)
        self.assertEqual(sorted(after_dashes(runs[0])), sorted([SWITCH] + extra))
        self.assertGameGets(runs[0])
        self.assertIn(LOG_LINE, text)

    def test_without_mods_the_mods_part_adds_nothing(self):
        stub = types.SimpleNamespace(start=lambda data, game, say: [], T=lambda key: key)
        with mock.patch.dict(sys.modules, {'modman': stub}):
            code, runs, text = self.play([SWITCH])
        self.assertEqual(runs, [['--', SWITCH]])

    def test_every_try_gets_it(self):
        code, runs, text = self.play([SWITCH], plan=((REFUSED_LOG, CRASH), (REFUSED_LOG, CRASH), ('all fine\n', 0)))
        self.assertEqual(code, 0)
        self.assertEqual(len(runs), 3)
        for r in runs:
            self.assertEqual(r, ['--', SWITCH])
        self.assertEqual(text.count(LOG_LINE), 1, 'said once for the start, not per try')

    def test_a_start_without_a_headset(self):
        code, runs, text = self.play(['--desktop', SWITCH])
        self.assertEqual(runs, [['--desktop', '--', SWITCH]])
        opts, extra = self.assertGameGets(runs[0])
        self.assertEqual(opts, {'--desktop'})
        self.assertIn(LOG_LINE, text)

    def test_a_play_debug_start(self):
        import rl_debug as RD
        session = types.SimpleNamespace(log='debug.log', system='system.txt', finish=lambda code: None)
        with mock.patch.object(RD, 'begin', lambda *a, **k: session):
            code, runs, text = self.play(['--debug', SWITCH])
        r = runs[0]
        self.assertEqual(r.count('--'), 1)
        self.assertIn(SWITCH, after_dashes(r))
        self.assertIn(RD.GAME_SWITCH, after_dashes(r))
        self.assertGameGets(r)
        self.assertIn(LOG_LINE, text)

    def test_a_check_start_is_not_disturbed(self):
        # --check goes to launch.py as before; the switch after `--` is ignored there (it starts nothing)
        code, runs, text = self.play(['--check', SWITCH])
        self.assertEqual(runs, [['--check', '--', SWITCH]])


class LaunchPyTests(unittest.TestCase):
    def test_launch_py_takes_the_switch_before_the_dashes(self):
        self.assertEqual(LP.parse([SWITCH]), (set(), {}, [SWITCH], []))
        self.assertEqual(LP.parse(['--hub', '-No-Muzzle-Flash']), ({'--hub'}, {}, [SWITCH], []))
        self.assertEqual(LP.parse([SWITCH, '--', SWITCH])[2], [SWITCH], 'once')
        self.assertEqual(LP.parse(['--', '-x', SWITCH])[2], ['-x', SWITCH])

    def test_other_unknown_options_are_still_refused(self):
        self.assertEqual(LP.parse(['-no-muzzle-flashes'])[3], ['-no-muzzle-flashes'])
        self.assertEqual(LP.parse(['-no-muzzle'])[3], ['-no-muzzle'])

    def test_the_switch_names_agree(self):
        self.assertEqual(set(RP.GAME_FLAGS), LP.GAME_FLAGS)
        kit = os.path.normpath(os.path.join(HERE, '..', '..', 'port', 'patches', '573_PortMuzzleLight.cs'))
        if os.path.isfile(kit):          # the working repo (the exported tree has no port/)
            with open(kit, encoding='utf-8') as f:
                self.assertIn(f'public const string Switch = "{SWITCH}";', f.read())


if __name__ == '__main__':
    unittest.main()
