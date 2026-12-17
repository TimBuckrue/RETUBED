"""The game's debug switch -pc-light-limits (port/REPAIRS.md #574: URP's desktop light limits for one
start, as before the fix) given to RETUBED.exe: rl_play.main passes it to the game folder's launch.py after `--`, as
it does -no-muzzle-flash (test_no_muzzle_flash.py has the full set for that one: every try, mods, a debug start), and
says so in the play log; launch.py also takes it before `--`. Both switches together reach the game once each.
A stand-in for launch.py records what it was given; nothing here starts the game."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_no_muzzle_flash as M  # noqa: E402  (its stand-in launch.py and play helper)

RP, LP = M.RP, M.LP
SWITCH = '-pc-light-limits'
MUZZLE = M.SWITCH
LOG_LINE = 'debug switch for the game: -pc-light-limits'


class LightLimitsPassThrough(M.PassThroughTests):
    pass


# the inherited tests are the muzzle switch's own (they run in test_no_muzzle_flash.py, not twice)
for _n in [n for n in dir(M.PassThroughTests) if n.startswith('test_')]:
    setattr(LightLimitsPassThrough, _n, None)


def _test(f):
    setattr(LightLimitsPassThrough, f.__name__, f)
    return f


@_test
def test_given_to_retubed_it_goes_after_the_dashes_and_the_play_log_says_so(self):
    code, runs, text = self.play([SWITCH])
    self.assertEqual(code, 0)
    self.assertEqual(runs, [['--', SWITCH]])
    opts, values, extra, unknown = LP.parse(runs[0])
    self.assertEqual((unknown, extra), ([], [SWITCH]))
    self.assertEqual(text.count(LOG_LINE), 1, text)
    self.assertIn("URP's desktop light limits for this start", text)


@_test
def test_absent_nothing_is_added(self):
    code, runs, text = self.play(['--hub'])
    self.assertEqual(runs, [['--hub']])
    self.assertNotIn(SWITCH, text)


@_test
def test_any_letter_case_and_given_twice_is_passed_once(self):
    code, runs, text = self.play(['-PC-Light-Limits', '--', SWITCH])
    self.assertEqual(runs, [['--', SWITCH]])
    self.assertEqual(text.count(LOG_LINE), 1)


@_test
def test_with_the_muzzle_switch_both_reach_the_game_once(self):
    code, runs, text = self.play([MUZZLE, SWITCH])
    self.assertEqual(runs[0].count('--'), 1)
    self.assertEqual(sorted(M.after_dashes(runs[0])), sorted([MUZZLE, SWITCH]))
    opts, values, extra, unknown = LP.parse(runs[0])
    self.assertEqual(unknown, [])
    self.assertEqual(sorted(extra), sorted([MUZZLE, SWITCH]))
    self.assertIn(LOG_LINE, text)
    self.assertIn(M.LOG_LINE, text)


@_test
def test_every_try_gets_it(self):
    code, runs, text = self.play([SWITCH], plan=((M.REFUSED_LOG, M.CRASH), ('all fine\n', 0)))
    self.assertEqual(code, 0)
    self.assertEqual(runs, [['--', SWITCH], ['--', SWITCH]])
    self.assertEqual(text.count(LOG_LINE), 1)


@_test
def test_a_start_without_a_headset(self):
    code, runs, text = self.play(['--desktop', SWITCH])
    self.assertEqual(runs, [['--desktop', '--', SWITCH]])


class LaunchPyTests(unittest.TestCase):
    def test_launch_py_takes_the_switch_before_the_dashes(self):
        self.assertEqual(LP.parse([SWITCH]), (set(), {}, [SWITCH], []))
        self.assertEqual(LP.parse(['--hub', '-PC-LIGHT-LIMITS']), ({'--hub'}, {}, [SWITCH], []))
        self.assertEqual(LP.parse([SWITCH, '--', SWITCH])[2], [SWITCH], 'once')

    def test_near_names_are_still_refused(self):
        self.assertEqual(LP.parse(['-pc-light-limit'])[3], ['-pc-light-limit'])
        self.assertEqual(LP.parse(['-light-limits'])[3], ['-light-limits'])

    def test_the_help_text_names_it(self):
        self.assertIn(f'RETUBED.cmd {SWITCH}', LP.__doc__)

    def test_the_switch_names_agree(self):
        self.assertEqual(set(RP.GAME_FLAGS), LP.GAME_FLAGS)
        self.assertIn(SWITCH, LP.GAME_FLAGS)
        kit = os.path.normpath(os.path.join(HERE, '..', '..', 'port', 'unity_test_kit', 'Assets', 'PortTest', 'Game', 'RecompLightLimits.cs'))
        if os.path.isfile(kit):          # the working repo (the exported tree has no port/)
            with open(kit, encoding='utf-8') as f:
                self.assertIn(f'public const string Switch = "{SWITCH}";', f.read())


if __name__ == '__main__':
    unittest.main()
