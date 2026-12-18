"""The debug switches for the AMD reports of a freeze on a shot in the Facility (port/REPAIRS.md #573, 2026-12-17):
-muzzle-light-tiny and -muzzle-light-dark (the game's own: rl_play.py passes them after `--`, launch.py takes them before
it too, and the game's helper has the same names), -no-obs-capture (launch.py takes it off the game's command line and
sets the OBS capture layer's own disable variable in the game's environment only), the #573 patch's last statement in
BeginRendering on a fresh tree and on a tree patched before it, the selftest probes, and Play (Debug)'s record: the
game's graphics engine load sampler (started once, at the game's first heartbeat) and the Vulkan implicit layers' names
and disable variables. Nothing here starts the game or typeperf."""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_no_muzzle_flash as M  # noqa: E402  (its stand-in launch.py and play helper)

sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'player')))
import selftest as ST  # noqa: E402
import rl_debug as D  # noqa: E402  (on the path through test_no_muzzle_flash)

RP, LP = M.RP, M.LP
TINY, DARK, OBS = '-muzzle-light-tiny', '-muzzle-light-dark', '-no-obs-capture'
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
PATCH = os.path.join(ROOT, 'port', 'patches', '573_MuzzleFlashManager_no_muzzle_flash.py')
HELPER = os.path.join(ROOT, 'port', 'patches', '573_PortMuzzleLight.cs')


class SwitchesPassThrough(M.PassThroughTests):
    pass


# the inherited tests are the muzzle switch's own (they run in test_no_muzzle_flash.py, not twice)
for _n in [n for n in dir(M.PassThroughTests) if n.startswith('test_')]:
    setattr(SwitchesPassThrough, _n, None)


def _test(f):
    setattr(SwitchesPassThrough, f.__name__, f)
    return f


@_test
def test_each_goes_after_the_dashes_and_the_play_log_says_so(self):
    for switch, words in ((TINY, 'a range of 0.01 m'), (DARK, 'intensity 0.0001'), (OBS, 'DISABLE_VULKAN_OBS_CAPTURE=1')):
        shutil.rmtree(os.path.join(self.data, 'logs'), True)
        p = os.path.join(self.game, 'runs.jsonl')
        if os.path.exists(p):
            os.remove(p)
        code, runs, text = self.play([switch.upper()])
        self.assertEqual(runs, [['--', switch]], switch)
        opts, values, extra, unknown = LP.parse(runs[0])
        self.assertEqual((unknown, extra), ([], [switch]))
        self.assertEqual(text.count(f'debug switch for the game: {switch}'), 1, text)
        self.assertIn(words, text)


@_test
def test_all_together_once_each_with_the_earlier_ones(self):
    code, runs, text = self.play([TINY, DARK, M.SWITCH, OBS, '--', TINY])
    self.assertEqual(runs[0].count('--'), 1)
    self.assertEqual(sorted(M.after_dashes(runs[0])), sorted([TINY, DARK, M.SWITCH, OBS]))


class LaunchPyTests(unittest.TestCase):
    def test_launch_py_takes_them_before_the_dashes(self):
        self.assertEqual(LP.parse([TINY, '-Muzzle-Light-Dark', OBS]), (set(), {}, [TINY, DARK, OBS], []))
        self.assertEqual(LP.parse(['-muzzle-light'])[3], ['-muzzle-light'])

    def test_no_obs_capture_is_the_environment_not_the_command_line(self):
        env = {'PATH': 'x'}
        with mock.patch.object(sys, 'stdout', io.StringIO()) as out:
            rest = LP.env_flags(['-x', '-No-OBS-Capture', TINY], env)
        self.assertIn('DISABLE_VULKAN_OBS_CAPTURE=1', out.getvalue())
        self.assertEqual(rest, ['-x', TINY])
        self.assertEqual(env, {'PATH': 'x', 'DISABLE_VULKAN_OBS_CAPTURE': '1'})
        env = {}
        self.assertEqual(LP.env_flags([TINY, DARK], env), [TINY, DARK])
        self.assertEqual(env, {}, 'nothing set without the switch')

    def test_the_variable_is_the_obs_manifests_own(self):
        # the disable_environment of OBS's Vulkan layer manifest (obs-vulkan64.json, as OBS installs it)
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, 'obs-vulkan64.json')
            with open(path, 'w') as f:
                json.dump({'file_format_version': '1.1.2', 'layer': {
                    'name': 'VK_LAYER_OBS_HOOK', 'type': 'GLOBAL', 'library_path': '.\\graphics-hook64.dll',
                    'api_version': '1.3.216', 'disable_environment': {'DISABLE_VULKAN_OBS_CAPTURE': '1'}}}, f)
            detail = D.vulkan_layer_detail(path)
        var, value = LP.ENV_FLAGS[OBS]
        self.assertIn(f'{var}={value}', detail)
        self.assertIn('VK_LAYER_OBS_HOOK', detail)
        self.assertEqual(D.vulkan_layer_detail(os.path.join(HERE, 'no such manifest.json')), '')

    def test_the_switch_names_agree(self):
        self.assertEqual(set(RP.GAME_FLAGS), LP.GAME_FLAGS)
        self.assertTrue(set(LP.ENV_FLAGS) <= LP.GAME_FLAGS)
        if os.path.isfile(HELPER):          # the working repo (the exported tree has no port/)
            with open(HELPER, encoding='utf-8') as f:
                text = f.read()
            self.assertIn(f'public const string TinySwitch = "{TINY}";', text)
            self.assertIn(f'public const string DarkSwitch = "{DARK}";', text)
            self.assertIn('public const float TinyRange = 0.01f;', text)
            self.assertIn('public const float DarkIntensity = 0.0001f;', text)


# a made-up MuzzleFlashManager with the parts the patch finds by signature (none of the game's code)
FAKE_MANAGER = """using UnityEngine;
using UnityEngine.Rendering;
namespace Footlong
{
	public class MuzzleFlashManager : MonoBehaviour
	{
		private Light light;

		public void CreateLightFlash(Vector3 at, Color color, float strength, float size, float time)
		{
			Debug.Log(at);
		}

		private void BeginRendering(ScriptableRenderContext context, Camera cam)
		{
			if (cam != null)
			{
				light.enabled = true;
			}
		}
	}
}
"""


@unittest.skipUnless(os.path.isfile(PATCH), 'the working repo (the exported tree has no port/)')
class PatchTests(unittest.TestCase):
    def run_patch(self, src):
        env = dict(os.environ, PORT_SRC=src)
        r = subprocess.run([sys.executable, PATCH], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def tree(self, text):
        t = tempfile.mkdtemp(prefix='retubed_573_')
        self.addCleanup(shutil.rmtree, t, True)
        os.makedirs(os.path.join(t, 'Footlong', 'Footlong', 'PortCompat'))
        with open(os.path.join(t, 'Footlong', 'Footlong', 'MuzzleFlashManager.cs'), 'w', encoding='utf-8', newline='') as f:
            f.write(text)
        return t

    def read(self, t):
        with open(os.path.join(t, 'Footlong', 'Footlong', 'MuzzleFlashManager.cs'), encoding='utf-8', newline='') as f:
            return f.read()

    def check(self, s):
        api = 'global::Footlong.PortCompat.PortMuzzleLight'
        self.assertEqual(s.count(f'{api}.Adjust(this.light);'), 1)
        self.assertEqual(s.count(f'{api}.Off)'), 1)
        self.assertEqual(s.count(f'{api}.Report(at, strength, size, time);'), 1)
        body = s[s.index('private void BeginRendering'):]
        lines = [ln.strip() for ln in body.splitlines()]
        i = next(k for k, ln in enumerate(lines) if '.Adjust(' in ln)
        self.assertEqual(lines[i + 1], '}', 'the adjustment is the body\'s last statement')
        self.assertLess(body.index('.Off)'), body.index('light.enabled = true;'), 'the hold-off is the first')
        self.assertLess(body.index('light.enabled = true;'), body.index('.Adjust('))

    def test_a_fresh_tree_gets_all_three_and_twice_is_once(self):
        t = self.tree(FAKE_MANAGER)
        self.run_patch(t)
        first = self.read(t)
        self.check(first)
        self.assertIn('already applied', self.run_patch(t))
        self.assertEqual(self.read(t), first)
        with open(os.path.join(t, 'Footlong', 'Footlong', 'PortCompat', 'PortMuzzleLight.cs'), encoding='utf-8') as f, \
                open(HELPER, encoding='utf-8') as g:
            self.assertEqual(f.read().replace('\r\n', '\n'), g.read().replace('\r\n', '\n'))

    def test_a_tree_patched_before_the_switches_gets_only_the_adjustment(self):
        t = self.tree(FAKE_MANAGER)
        self.run_patch(t)
        full = self.read(t)
        older = '\n'.join(ln for ln in full.split('\n') if '.Adjust(' not in ln)
        with open(os.path.join(t, 'Footlong', 'Footlong', 'MuzzleFlashManager.cs'), 'w', encoding='utf-8', newline='') as f:
            f.write(older)
        self.assertIn('adjustment', self.run_patch(t))
        self.assertEqual(self.read(t), full)


class ProbeTests(unittest.TestCase):
    def test_the_probes(self):
        for name, switch in (('muzzlelighttiny', TINY), ('muzzlelightdark', DARK)):
            scene, args = ST.PROBES[name][0], ST.PROBES[name][1]
            self.assertEqual(args, ['-porttest-muzzlelight', switch])
            self.assertNotIn(name, ST.ON_REQUEST)
            self.assertEqual(ST.PROBES[name][4], ST.PROBES['muzzlelight'][4])
        f = ST.PROBES['muzzlelightfacility']
        self.assertIn('-porttest-facility', f[1])
        self.assertIn('-porttest-muzzlelight-facility', f[1])
        self.assertIn('muzzlelightfacility', ST.ON_REQUEST)


class TimeScaleTests(unittest.TestCase):
    def test_the_environment_variable(self):
        self.assertEqual(ST.time_scale({}), 1.0)
        self.assertEqual(ST.time_scale({ST.TIME_SCALE_ENV: '6'}), 6.0)
        self.assertEqual(ST.time_scale({ST.TIME_SCALE_ENV: '2.5'}), 2.5)
        self.assertEqual(ST.time_scale({ST.TIME_SCALE_ENV: '0.2'}), 1.0, 'never shorter')
        self.assertEqual(ST.time_scale({ST.TIME_SCALE_ENV: '1000'}), 100.0)
        self.assertEqual(ST.time_scale({ST.TIME_SCALE_ENV: 'slow'}), 1.0)
        self.assertEqual(ST.time_scale({ST.TIME_SCALE_ENV: 'nan'}), 1.0)
        self.assertEqual(ST.time_scale({ST.TIME_SCALE_ENV: ''}), 1.0)

    def test_times_and_the_players_switch(self):
        extra = ['-porttest-muzzlelight']
        self.assertEqual(ST.scaled(extra, 60, 240, 1.0), (extra, 60, 240))
        self.assertEqual(ST.scaled(extra, 60, 240, 6.0), (extra + ['-porttest-time-scale', '6'], 360, 1440))
        self.assertEqual(ST.scaled(extra, 300, 600, 2.5)[0][-1], '2.5')
        self.assertEqual(extra, ['-porttest-muzzlelight'], 'the probe table is not changed')

    def test_the_probe_reads_the_same_switch(self):
        kit = os.path.join(ROOT, 'port', 'unity_test_kit', 'Assets', 'PortTest', 'Game', 'RecompMuzzleLightProbe.cs')
        if os.path.isfile(kit):
            with open(kit, encoding='utf-8') as f:
                self.assertIn('"-porttest-time-scale"', f.read())


class EngineSamplerTests(unittest.TestCase):
    def test_the_counters_name_the_games_process(self):
        self.assertEqual(D.engine_counters(4242), [r'\GPU Engine(pid_4242_*engtype_3D)\Utilization Percentage',
                                                    r'\GPU Engine(pid_4242_*engtype_Compute)\Utilization Percentage'])
        self.assertTrue(D.HEARTBEAT_LINE.search('20:33:32.738 f3312 HB fps 87 frame ms'))
        self.assertIsNone(D.HEARTBEAT_LINE.search('20:33:32.738 f3312 LOG [Recomp] HB'))

    @unittest.skipUnless(sys.platform == 'win32', 'the stall watcher runs on Windows')
    def test_it_starts_once_at_the_first_heartbeat_and_ends_with_the_session(self):
        started, stopped = [], []

        class P:
            pass

        def fake_start(pid, path):
            started.append((pid, path))
            with open(path, 'w') as f:
                f.write('"(PDH-CSV 4.0)","\\\\SOMEPC\\GPU Engine(pid_77_x_engtype_3D)\\Utilization Percentage"\n"t","99.5"\n"t","100"\n')
            return P()

        with tempfile.TemporaryDirectory() as t, \
                mock.patch.object(D, 'event_lines', lambda *a, **k: ['events: 0']), \
                mock.patch.object(D, 'crash_lines', lambda *a, **k: []), \
                mock.patch.object(D, 'event_query', lambda *a, **k: None), \
                mock.patch.object(D, 'graphics_lines', lambda *a, **k: []), \
                mock.patch.object(D, 'powershell', lambda script, timeout=60: None), \
                mock.patch.object(D, 'start_sampler', lambda path: None), \
                mock.patch.object(D, 'find_process', lambda exe: 77), \
                mock.patch.object(D, 'start_engine_sampler', fake_start), \
                mock.patch.object(D, 'stop_sampler', lambda p: stopped.append(p)), \
                mock.patch.dict(os.environ, {'COMPUTERNAME': 'SOMEPC'}):
            s = D.Session(t, time.strftime('%Y%m%d_%H%M%S'), os.path.join(t, 'game'), ['--'], None).start()
            with open(s.log, 'w', encoding='utf-8') as f:
                f.write('20:00:00.000 f0 LOG start\n20:00:01.000 f90 HB fps 90\n20:00:02.000 f180 HB fps 90\n')
            for _ in range(40):
                if started:
                    break
                time.sleep(0.1)
            time.sleep(0.6)
            s.finish(0)
            with open(s.system, encoding='utf-8') as f:
                text = f.read()
            with open(s.engine_csv, encoding='utf-8') as f:
                csv = f.read()
        self.assertEqual(len(started), 1, 'once, though two heartbeats came')
        self.assertEqual(started[0][0], 77)
        self.assertTrue(started[0][1].endswith('_gpu_engine.csv'))
        self.assertIn("the game's graphics engine load (3D and Compute engines of its process): typeperf every 2 s", text)
        self.assertIn('graphics engine load samples: 2 in debug_', text)
        self.assertEqual(sum(1 for p in stopped if isinstance(p, P)), 1)
        self.assertNotIn('SOMEPC', csv)
        self.assertTrue(re.search(r'\\\\PC\\GPU Engine', csv))


if __name__ == '__main__':
    unittest.main()
