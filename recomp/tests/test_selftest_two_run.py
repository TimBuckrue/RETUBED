"""recomp/player/selftest.py: the two-run probes h3modsave / h3modload (H3ModSavesProbe.cs). The second run's save folder
begins as a copy of what the first run left in the report, the first run's own folder and its copy are never written
by the second, and neither runs on a launcher data folder. The game itself is replaced by a stand-in process."""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'player')))
import selftest as ST  # noqa: E402


class FakeGame:
    """stands in for the player: records the arguments and the save folder it was given, writes the summary line"""
    seen = []

    def __init__(self, cmd, env=None):
        log = cmd[cmd.index('-logFile') + 1]
        userdata = cmd[cmd.index('-recomp-userdata') + 1]
        files = sorted(os.path.relpath(os.path.join(dp, f), userdata).replace(os.sep, '/')
                       for dp, _, fs in os.walk(userdata) for f in fs) if os.path.isdir(userdata) else None
        FakeGame.seen.append({'cmd': cmd, 'userdata': userdata, 'files': files})
        name = 'h3modload' if '-porttest-h3modload' in cmd else 'h3modsave'
        with open(log, 'w', encoding='utf-8') as f:
            f.write(f"[PortTest] boot: scene 'Hub' active\n[PortTest] {name}: 3 passed, 0 failed\n")
        if name == 'h3modsave':
            # what the first run leaves: a copy of its saves under the report
            report = cmd[cmd.index('-porttest-content') + 1]
            put(os.path.join(report, 'h3modsaves', 'userdata', 'SaveData', 'Profile0', 'footlong.base', 'PlayerHubState.json.gz'), b'hub')
            put(os.path.join(report, 'h3modsaves', 'userdata', 'Vault', 'Objects', 'PortTestH3Mod_mod_alone_1.json.gz'), b'v')
            put(os.path.join(userdata, 'SaveData', 'Profile0', 'own.json.gz'), b'first run own folder')
        else:
            put(os.path.join(userdata, 'SaveData', 'Profile0', 'footlong.base', 'PlayerHubState.json.gz'), b'rewritten by the game')

    def poll(self):
        return 0

    def wait(self, timeout=None):
        return 0

    def kill(self):
        pass


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(data)


def rd(path):
    with open(path, 'rb') as f:
        return f.read()


class TwoRun(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='selftest_two_run_')
        self.report = os.path.join(self.tmp, 'report')
        self.content = os.path.join(self.tmp, 'Content')
        os.makedirs(self.content)
        os.makedirs(self.report)
        FakeGame.seen = []

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_one(self, name, seed=None):
        with mock.patch.object(ST.subprocess, 'Popen', FakeGame):
            return ST.run_probe(name, os.path.join(self.tmp, 'RETUBED.exe'), self.content, self.report, {}, seed=seed)

    def test_both_are_on_request_only(self):
        for n in ('h3modsave', 'h3modload'):
            self.assertIn(n, ST.PROBES)
            self.assertIn(n, ST.ON_REQUEST)
            self.assertNotIn(n, ST.probes_for(['port/x.cs']))
            self.assertNotIn(n, ST.probes_for([]))

    def test_the_second_run_starts_from_a_copy_of_the_first_runs_copy(self):
        stale = os.path.join(self.report, 'h3modsaves', 'old.txt')
        put(stale, b'from an earlier run')
        seed = os.path.join(self.tmp, 'locallow')
        put(os.path.join(seed, 'SaveData', 'Profile0', 'played.json.gz'), b'a played profile')
        r1 = self.run_one('h3modsave', seed=seed)
        self.assertTrue(r1['ok'], r1)
        self.assertFalse(os.path.exists(stale), 'the first run starts without an earlier run\'s output')
        r2 = self.run_one('h3modload', seed=seed)
        self.assertTrue(r2['ok'], r2)
        first, second = FakeGame.seen
        self.assertIn('-porttest-h3modsave', first['cmd'])
        self.assertIn('-porttest-h3modload', second['cmd'])
        self.assertNotEqual(first['userdata'], second['userdata'])
        # the second run began with exactly the first run's copy, not the played profile and not the first run's own folder
        self.assertEqual(second['files'], ['SaveData/Profile0/footlong.base/PlayerHubState.json.gz',
                                           'Vault/Objects/PortTestH3Mod_mod_alone_1.json.gz'])
        # what the second run wrote stayed in its own folder
        copy = os.path.join(self.report, 'h3modsaves', 'userdata', 'SaveData', 'Profile0', 'footlong.base', 'PlayerHubState.json.gz')
        self.assertEqual(rd(copy), b'hub')
        self.assertEqual(rd(os.path.join(first['userdata'], 'SaveData', 'Profile0', 'own.json.gz')), b'first run own folder')

    def test_the_second_run_without_a_first_one_starts_empty(self):
        r = self.run_one('h3modload')
        self.assertTrue(r['ok'], r)
        self.assertIsNone(FakeGame.seen[0]['files'])

    def test_never_on_a_launcher_data_folder(self):
        folder = os.path.join(self.tmp, 'game')
        put(os.path.join(folder, 'recomp_player.json'), b'{"exe": "RETUBED.exe", "content": "Content"}')
        for n in ('h3modsave', 'h3modload'):
            argv = ['selftest.py', folder, '--only', n, '--launcher-data', os.path.join(self.tmp, 'data')]
            with mock.patch.object(sys, 'argv', argv), mock.patch.object(ST, 'test_copy') as tc:
                with self.assertRaises(SystemExit) as cm:
                    ST.main()
            self.assertIn('save folders of their own', str(cm.exception.code))
            tc.assert_not_called()


if __name__ == '__main__':
    unittest.main()
