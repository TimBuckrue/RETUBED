"""The PC VR app refused the game's graphics device as it started (rl_play.VR_REFUSED in the engine log): rl_play.main
starts the game again by itself, up to rl_play.START_TRIES starts, once the old game's programs are gone. A stand-in for
the game folder's launch.py plays "the game"; nothing here starts the game."""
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
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'release')))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..')))
import rl_play as RP  # noqa: E402

REFUSED_LOG = '[XR] [Error  ] xrGetVulkanGraphicsDevice2KHR: XR_ERROR_RUNTIME_FAILURE\nCrash!!!\n'
CRASH = 3765269347              # the exit code of a start the runtime refused

# a stand-in for launch.py: each start takes the next ending of plan.json ([log text, exit code]), writes the engine log
# under the play log's stamp as the real launch.py names it, and counts itself in runs.txt
FAKE_LAUNCH = """import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
plan = json.load(open(os.path.join(here, 'plan.json')))
runs = os.path.join(here, 'runs.txt')
n = len(open(runs).read().splitlines()) if os.path.exists(runs) else 0
text, code = plan[min(n, len(plan) - 1)]
with open(runs, 'a') as f:
    f.write(str(n + 1) + '\\n')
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


class StartAgainTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.data = os.path.join(self.tmp, 'recompdata')
        self.game = os.path.join(self.data, 'game')
        put(os.path.join(self.game, RP.STAMP), '{}')
        put(os.path.join(self.game, 'recomp_player.json'), json.dumps({'exe': 'RETUBED.exe', 'content': 'Content', 'env': {}}))
        put(os.path.join(self.game, 'launch.py'), FAKE_LAUNCH)
        self.events = []        # ('poll', run count) for each look at the old game's programs, ('sleep', seconds)
        self.linger = 0         # looks that still find the old game's crash handler
        for p in (mock.patch.object(RP, 'openxr_runtime', lambda: r'C:\runtime\openxr.json'),
                  mock.patch.object(RP, 'game_processes', self.fake_processes),
                  mock.patch.object(RP.time, 'sleep', self.fake_sleep),
                  mock.patch.dict(os.environ, {}, clear=False), mock.patch.object(sys, 'argv', list(sys.argv))):
            p.start()
            self.addCleanup(p.stop)
        for k in ('RETUBED_LOGS', 'RECOMPLAUNCHER_DATA'):
            os.environ.pop(k, None)
        self.on_sleep = None

    def tearDown(self):
        if RP._log:
            RP._log.close()
            RP._log = None

    def fake_processes(self, game, exe):
        self.events.append(('poll', self.runs()))
        if self.linger > 0:
            self.linger -= 1
            return [os.path.join(game, RP.CRASH_HANDLER)]
        return []

    def fake_sleep(self, s):
        self.events.append(('sleep', s))
        if self.on_sleep:
            self.on_sleep(s)

    def runs(self):
        p = os.path.join(self.game, 'runs.txt')
        return len(open(p).read().splitlines()) if os.path.exists(p) else 0

    def play(self, plan):
        put(os.path.join(self.game, 'plan.json'), json.dumps(plan))
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, 'stdout', out), mock.patch.object(sys, 'stderr', err), warnings.catch_warnings():
            warnings.simplefilter('ignore', ResourceWarning)      # the window's lines only, not the test runner's
            code = RP.main(['--game', self.game])
        self.tearDown()
        logs = os.path.join(self.data, 'logs')
        play = [n for n in os.listdir(logs) if n.startswith('play_')][0]
        with open(os.path.join(logs, play), encoding='utf-8') as f:
            text = f.read()
        return code, out.getvalue().splitlines(), err.getvalue().strip().splitlines(), text

    def test_the_refusal_starts_again_and_then_the_game_runs(self):
        code, out, said, text = self.play([[REFUSED_LOG, CRASH], [REFUSED_LOG, CRASH], ['all fine\n', 0]])
        self.assertEqual(code, 0)
        self.assertEqual(self.runs(), 3)
        self.assertEqual(said, [], 'nothing for the window when a try ran')
        self.assertEqual([o for o in out if o.startswith('retry ')], ['retry 2 5', 'retry 3 5'])
        self.assertIn('try 1 of up to 5: the last game ended', text)
        self.assertIn('try 2 of up to 5: the PC VR app refused the graphics device on try 1 '
                      '(xrGetVulkanGraphicsDevice2KHR: XR_ERROR_RUNTIME_FAILURE), the last game ended', text)
        self.assertIn('try 3 of up to 5: the PC VR app refused the graphics device on try 2', text)
        self.assertEqual(text.count('game finished with exit code'), 3)
        self.assertIn(('sleep', RP.PAUSE), self.events)
        # the refused tries' engine logs are kept beside the one that ran, and go into the logs zip with the session
        engine = os.path.join(self.data, 'logs', 'game')
        names = sorted(os.listdir(engine))
        tries = [n for n in names if '.try' in n]
        self.assertEqual(len(tries), 2)
        stamp = tries[0][len('player_'):-len('.log.try1.txt')]
        self.assertEqual(tries, [f'player_{stamp}.log.try1.txt', f'player_{stamp}.log.try2.txt'])
        with open(os.path.join(engine, f'player_{stamp}.log'), encoding='utf-8') as f:
            self.assertEqual(f.read(), 'all fine\n')
        import gui as G
        sessions = G.log_sessions(self.data, game_logs=os.path.join(self.tmp, 'no_game_logs'), crashes=[])
        zipped = [z for _, z in sessions[0]['files']]
        self.assertIn(f'engine/player_{stamp}.log.try1.txt', zipped)
        self.assertIn(f'engine/player_{stamp}.log.try2.txt', zipped)

    def test_the_refusal_every_time_stops_after_the_limit_with_one_message(self):
        import mods as MO
        with mock.patch.object(MO, 'is_on', lambda d: True):
            code, out, said, text = self.play([[REFUSED_LOG, CRASH]])
        self.assertEqual(code, CRASH)
        self.assertEqual(self.runs(), RP.START_TRIES)
        self.assertEqual(said, ['The game closed as it started, 5 times in a row: the PC VR app answered the game with an '
                                'error (xrGetVulkanGraphicsDevice2KHR: XR_ERROR_RUNTIME_FAILURE).'],
                         'one message, the tries counted, no mods hint')
        for advice in ('try', 'turn off', 'Steam', 'please', 'should', ';'):
            self.assertNotIn(advice, said[0])
        self.assertEqual(len([o for o in out if o.startswith('retry ')]), RP.START_TRIES - 1)
        self.assertIn('try 5 of up to 5', text)
        self.assertNotIn('try 6', text)

    def test_another_failure_does_not_start_again(self):
        code, out, said, text = self.play([['all fine until it was not\nCrash!!!\n', 1], ['all fine\n', 0]])
        self.assertEqual(code, 1)
        self.assertEqual(self.runs(), 1)
        self.assertFalse([o for o in out if o.startswith('retry ')])
        self.assertFalse(any('PC VR app' in s for s in said))
        self.assertNotIn('try 2', text)

    def test_a_lost_vr_session_does_not_start_again(self):
        code, _, said, _ = self.play([[REFUSED_LOG, RP.EXIT_VR_LOST], ['all fine\n', 0]])
        self.assertEqual((code, self.runs()), (RP.EXIT_VR_LOST, 1))
        self.assertTrue(said[0].startswith('The VR session was lost'))

    def test_a_refusal_long_after_the_start_is_not_taken_for_it(self):
        with mock.patch.object(RP, 'REFUSED_WITHIN', -1.0):
            code, _, said, _ = self.play([[REFUSED_LOG, CRASH], ['all fine\n', 0]])
        self.assertEqual((code, self.runs()), (CRASH, 1))
        self.assertEqual(said, ['The game closed as it started: the PC VR app answered the game with an error '
                                '(xrGetVulkanGraphicsDevice2KHR: XR_ERROR_RUNTIME_FAILURE).'], 'the message as before')

    def test_a_game_the_player_closed_does_not_start_again(self):
        code, out, said, _ = self.play([[REFUSED_LOG, 0], [REFUSED_LOG, 0]])
        self.assertEqual((code, self.runs(), said), (0, 1, []))
        self.assertFalse([o for o in out if o.startswith('retry ')])

    def test_a_cancel_between_tries_stops_them(self):
        def interrupt(s):
            raise KeyboardInterrupt
        self.on_sleep = interrupt
        code, out, said, text = self.play([[REFUSED_LOG, CRASH], ['all fine\n', 0]])
        self.assertEqual((code, self.runs()), (CRASH, 1))
        self.assertFalse([o for o in out if o.startswith('retry ')])
        self.assertIn('try 2 not started: stopped by the player', text)
        self.assertEqual(said, ['The game closed as it started: the PC VR app answered the game with an error '
                                '(xrGetVulkanGraphicsDevice2KHR: XR_ERROR_RUNTIME_FAILURE).'])

    def test_the_old_game_is_waited_for(self):
        self.linger = 3                 # the crash handler still writes its report for three looks
        code, _, said, text = self.play([[REFUSED_LOG, CRASH], ['all fine\n', 0]])
        self.assertEqual((code, self.runs(), said), (0, 2, []))
        polls = [e for e in self.events if e[0] == 'poll']
        self.assertEqual(polls, [('poll', 1)] * 4, 'looked until it was gone, all before the second start')
        first_pause = self.events.index(('sleep', RP.PAUSE))
        self.assertEqual(self.events[first_pause - 1], ('poll', 1), 'the pause comes after the old game is gone')

    def test_an_old_game_that_stays_stops_the_tries(self):
        self.linger = 10 ** 6
        with mock.patch.object(RP, 'GONE_WAIT', 0.0):
            code, _, said, text = self.play([[REFUSED_LOG, CRASH], ['all fine\n', 0]])
        self.assertEqual((code, self.runs()), (CRASH, 1))
        self.assertIn('try 2 not started: a program of the last game still ran after 0 s', text)
        self.assertEqual(len(said), 1)
        self.assertIn('the PC VR app answered the game with an error', said[0])

    def test_the_window_reads_the_retry_line(self):
        self.assertEqual(RP.RETRY_LINE.format(2, RP.START_TRIES), 'retry 2 5')
        with open(os.path.join(HERE, '..', 'release', 'launcher', 'Retubed.cs'), encoding='utf-8') as f:
            cs = f.read()
        self.assertIn('w[0] == "retry"', cs)
        self.assertIn('Lang.T("LauncherText.StartingAgain", "Starting again (try {0} of {1}).")', cs)

    def test_the_last_game_end_is_read_from_the_newest_engine_log(self):
        engine = os.path.join(self.data, 'logs', 'game')
        put(os.path.join(engine, 'player_20261216_100000.log'), 'old')
        put(os.path.join(engine, 'player_20261216_110000.log'), 'mine')
        os.utime(os.path.join(engine, 'player_20261216_100000.log'), (1000, 1000))
        os.utime(os.path.join(engine, 'player_20261216_110000.log'), (5000, 5000))
        self.assertEqual(RP.last_game_end(self.data, '20261216_110000'), 1000, 'this session\'s own log does not count')
        self.assertIsNone(RP.last_game_end(os.path.join(self.tmp, 'none'), 'x'))
        self.assertEqual(RP.ago(None), 'not known')


if __name__ == '__main__':
    unittest.main()
