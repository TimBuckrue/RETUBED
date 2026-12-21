"""A PC with less than 16 GB of memory: the build lets Windows use the page file there (recomplib/procmon.py
low_memory, watch_rule), runs its heavy steps one at a time with the fewest workers (convert.py), and says so once
(rl_build.py LOW_MEMORY_LINE; the window's red line is tested in test_gui.py). Windows' own readings are stubbed."""
import io
import os
import sys
import types
import unittest
from unittest import mock

RECOMP = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, RECOMP)
sys.path.insert(0, os.path.join(RECOMP, 'release'))
from recomplib import procmon  # noqa: E402
import convert  # noqa: E402
import rl_build as RB  # noqa: E402

GB = 2**30
OWNER = 'Warning: system memory is less than 16 GB. Build times may be extended.'


def no_test_switch():
    return mock.patch.dict(os.environ, {procmon.TEST_INSTALLED_ENV: ''})


class LowMemoryRuleTests(unittest.TestCase):
    def low(self, fitted_gb, total_gb=None):
        with no_test_switch(), \
                mock.patch.object(procmon, '_installed_kb', lambda: int(fitted_gb * 2**20)), \
                mock.patch.object(procmon, 'machine_memory', lambda: (int((total_gb or 0) * GB), GB)):
            return procmon.low_memory()

    def test_by_what_is_fitted(self):
        self.assertTrue(self.low(8, 7.8))
        self.assertTrue(self.low(12, 11.9))
        self.assertFalse(self.low(16, 15.2), 'a 16 GB PC whose graphics chip keeps some is not low')
        self.assertFalse(self.low(32, 31.9))

    def test_by_what_windows_can_use_where_the_fitted_size_is_unknown(self):
        self.assertTrue(self.low(0, 7.9))
        self.assertTrue(self.low(0, 14.9))
        self.assertFalse(self.low(0, 15.2))
        self.assertFalse(self.low(0, 0), 'nothing known: the rule for 16 GB or more')

    def test_the_test_switch(self):
        with mock.patch.dict(os.environ, {procmon.TEST_INSTALLED_ENV: '8'}), \
                mock.patch.object(procmon, '_installed_kb', lambda: 96 * 2**20):
            self.assertEqual(procmon.installed_memory(), 8 * GB)
            self.assertTrue(procmon.low_memory())
        with mock.patch.dict(os.environ, {procmon.TEST_INSTALLED_ENV: '16'}):
            self.assertFalse(procmon.low_memory())
        with no_test_switch(), mock.patch.object(procmon, '_installed_kb', lambda: 96 * 2**20):
            self.assertEqual(procmon.installed_memory(), 96 * GB)

    def test_the_real_reading(self):
        if sys.platform == 'win32':
            with no_test_switch():
                fitted = procmon.installed_memory()
            self.assertGreaterEqual(fitted, procmon.machine_memory()[0])

    def test_the_watchdogs_rule(self):
        with mock.patch.object(procmon, 'low_memory', lambda: True):
            self.assertEqual(procmon.watch_rule(), {'min_free_gb': None, 'min_commit_gb': 1.0})
            self.assertEqual(procmon.watch_rule(1.5), {'min_free_gb': 1.5}, 'a floor given: the free-memory rule')
            self.assertEqual(procmon.stopped_why(procmon.watch_rule()), 'free memory fell below 1 GB, page file included')
        with mock.patch.object(procmon, 'low_memory', lambda: False):
            self.assertEqual(procmon.watch_rule(), {'min_free_gb': 1.5}, '16 GB or more: as before')
            self.assertEqual(procmon.stopped_why(procmon.watch_rule()), 'free memory fell below 1.5 GB')

    def test_page_file_growth_is_a_number(self):
        n = procmon.page_file_growth()
        self.assertIsInstance(n, int)
        self.assertGreaterEqual(n, 0)


class WatchdogTests(unittest.TestCase):
    """A child that a free-memory floor would end survives the page-file rule, and is ended when commit runs out."""
    CHILD = [sys.executable, '-c', 'import time; time.sleep(1.5)']

    def run_child(self, free_gb, room_gb, **rule):
        with mock.patch.object(procmon, 'machine_memory', lambda: (8 * GB, int(free_gb * GB))), \
                mock.patch.object(procmon, 'commit_room', lambda growth=None: int(room_gb * GB)), \
                mock.patch.object(procmon, 'page_file_growth', lambda total=None: 0):
            return procmon.run(self.CHILD, poll=0.05, **rule)

    def test_the_free_memory_rule_ends_it(self):
        r = self.run_child(1.0, 10.0, min_free_gb=1.5)
        self.assertTrue(r['killed'])
        self.assertLess(r['wall_s'], 1.4)

    def test_the_page_file_rule_lets_it_finish(self):
        r = self.run_child(0.3, 6.0, min_free_gb=None, min_commit_gb=1.0)
        self.assertFalse(r['killed'])
        self.assertEqual(r['rc'], 0)
        self.assertEqual(procmon.gb(r['min_free']), 0.3, 'free memory is still recorded')
        self.assertEqual(procmon.gb(r['min_commit']), 6.0)

    def test_the_page_file_rule_ends_it_when_commit_runs_out(self):
        r = self.run_child(0.3, 0.8, min_free_gb=None, min_commit_gb=1.0)
        self.assertTrue(r['killed'])

    def test_commit_unknown_never_ends_it(self):
        with mock.patch.object(procmon, 'machine_memory', lambda: (8 * GB, int(0.2 * GB))), \
                mock.patch.object(procmon, 'commit_room', lambda growth=None: None), \
                mock.patch.object(procmon, 'page_file_growth', lambda total=None: 0):
            r = procmon.run(self.CHILD, poll=0.05, min_free_gb=None, min_commit_gb=1.0)
        self.assertFalse(r['killed'])


def fake_ctx(low, content_jobs=None, min_free_gb=None):
    a = types.SimpleNamespace(recover_jobs=None, content_jobs=content_jobs, min_free_gb=min_free_gb, data='x.hdog',
                              content_beside='auto')
    c = types.SimpleNamespace(a=a, low_memory=low, apk='x.apk', root=RECOMP, work='w')
    c.p = lambda *parts: os.path.join('w', *parts)
    c.watch = (procmon.watch_rule(min_free_gb) if min_free_gb is not None
               else {'min_free_gb': None, 'min_commit_gb': 1.0} if low else {'min_free_gb': 1.5})
    return c


class JobCountTests(unittest.TestCase):
    def test_rewind_runs_one_at_a_time(self):
        with mock.patch('os.cpu_count', lambda: 16):
            self.assertEqual(convert.recover_jobs(fake_ctx(True), 10, 84 * GB), 1)
            self.assertEqual(convert.recover_jobs(fake_ctx(False), 10, 84 * GB), 10)
            c = fake_ctx(True)
            c.a.recover_jobs = 3
            self.assertEqual(convert.recover_jobs(c, 10, 84 * GB), 3, 'asked for: as asked')

    def test_two_content_workers_at_most(self):
        self.assertEqual(convert.content_jobs(fake_ctx(True)), 2)
        self.assertIsNone(convert.content_jobs(fake_ctx(False)), '16 GB or more: its own choice')
        self.assertEqual(convert.content_jobs(fake_ctx(True, content_jobs=1)), 1)
        self.assertEqual(convert.content_jobs(fake_ctx(False, content_jobs=4)), 4)

    def test_never_beside_the_code_stages(self):
        c = fake_ctx(True)
        c.m = types.SimpleNamespace(stage=lambda s: None)
        wanted = convert.STAGES
        with mock.patch.object(procmon, 'machine_memory', lambda: (96 * GB, 80 * GB)):
            self.assertFalse(convert.content_beside_wanted(c, wanted))
            c.low_memory = False
            self.assertTrue(convert.content_beside_wanted(c, wanted))

    def content_runs(self, low, killed, content_jobs=None):
        """content_run with procmon.run stubbed: the commands it ran, and how it ended"""
        c = fake_ctx(low, content_jobs)
        runs = []

        def run(cmd, **kw):
            runs.append((cmd, kw))
            return {'rc': 1 if killed else 0, 'killed': killed, 'wall_s': 1.0, 'peak_private': GB, 'peak_ws': GB,
                    'min_free': GB // 2, 'min_commit': 3 * GB if low else None}
        out = io.StringIO()
        with mock.patch.object(procmon, 'run', run), mock.patch.object(convert, 'file_sha256', lambda p: 'h'), \
                mock.patch('os.replace'), mock.patch('sys.stdout', out):
            try:
                convert.content_run(c)
                err = None
            except SystemExit as e:
                err = str(e)
        return runs, err, out.getvalue()

    def jobs_of(self, cmd):
        return cmd[cmd.index('--jobs') + 1] if '--jobs' in cmd else None

    def test_content_on_a_low_memory_pc(self):
        runs, err, said = self.content_runs(True, killed=False)
        self.assertIsNone(err)
        self.assertEqual(len(runs), 1)
        self.assertEqual(self.jobs_of(runs[0][0]), '2')
        self.assertEqual(runs[0][1].get('min_commit_gb'), 1.0, 'the page-file rule')
        self.assertIsNone(runs[0][1].get('min_free_gb'))
        self.assertIn('with the page file 3.0 GB', said)

    def test_content_tries_once_more_with_one_worker_then_says_why(self):
        runs, err, _ = self.content_runs(True, killed=True)
        self.assertEqual([self.jobs_of(cmd) for cmd, _ in runs], ['2', '1'])
        self.assertIn('low memory', err)
        self.assertIn('page file included', err)
        code, lines = RB.Build.convert_failure(types.SimpleNamespace(log_path='x.log'), 1, [err])
        self.assertEqual(code, RB.EXIT['memory'])
        self.assertTrue(lines[0].startswith('The build ran out of memory: close other programs'))

    def test_content_elsewhere_as_before(self):
        runs, err, _ = self.content_runs(False, killed=True)
        self.assertEqual([self.jobs_of(cmd) for cmd, _ in runs], [None, '2'])
        self.assertEqual(runs[0][1].get('min_free_gb'), 1.5)
        self.assertIsNone(runs[0][1].get('min_commit_gb'))
        self.assertEqual(err.split('(')[1].split(')')[0], 'exit 1, low memory: free memory fell below 1.5 GB')

    def test_the_reason_shown_is_the_line_that_stopped_it(self):
        # the content side logged its memory line after the failed repair: the repair is the reason (issue 8)
        tail = ['04:14:15 patch: 316 patches, compiler-guided ones via the shim gate',
                'patch 099_x.py failed (exit 1); see W\\patch\\patch.log',
                '04:14:16 content: least free memory 14.08 GB']
        code, lines = RB.Build.convert_failure(types.SimpleNamespace(log_path='x.log'), 1, tail)
        self.assertEqual(code, RB.EXIT['convert'])
        self.assertEqual(lines[0], 'The conversion stopped: patch 099_x.py failed (exit 1); see W\\patch\\patch.log')
        # an exception: its last line. Only lines with a time: the last of them
        code, lines = RB.Build.convert_failure(types.SimpleNamespace(log_path='x.log'), 1, [
            '04:00:00 compile: running', 'Traceback (most recent call last):', '  File "x.py", line 1', 'ValueError: bad'])
        self.assertEqual(lines[0], 'The conversion stopped: ValueError: bad')
        code, lines = RB.Build.convert_failure(types.SimpleNamespace(log_path='x.log'), 1, ['04:00:00 a', '04:00:01 b'])
        self.assertEqual(lines[0], 'The conversion stopped: 04:00:01 b')

    def test_rewinds_message_names_the_rule(self):
        for watch, gb in (({'min_free_gb': 1.5}, '1.5 GB.'), ({'min_free_gb': None, 'min_commit_gb': 1.0},
                                                              '1 GB, page file included.')):
            text = f'Rewind was stopped: {procmon.stopped_why(watch)}. Close other programs'
            self.assertIn(gb, text)
            code, _ = RB.Build.convert_failure(types.SimpleNamespace(log_path='x.log'), 1, [text])
            self.assertEqual(code, RB.EXIT['memory'])


class SaidOnceTests(unittest.TestCase):
    def said(self, low, total_gb=8, free_gb=5):
        lines = []
        b = types.SimpleNamespace(p=types.SimpleNamespace(say=lines.append, note=lambda ln: None))
        with mock.patch.object(RB, 'low_memory', lambda: low), \
                mock.patch.object(procmon, 'machine_memory', lambda: (int(total_gb * GB), int(free_gb * GB))):
            RB.Build.check_memory(b)
        return lines

    def test_the_owners_sentence(self):
        self.assertEqual(RB.LOW_MEMORY_LINE, OWNER)

    def test_a_low_memory_pc_gets_the_warning_once_and_nothing_else(self):
        self.assertEqual(self.said(True, 8, 5), [OWNER])
        self.assertEqual(self.said(True, 12, 2), [OWNER], 'not also the note about free memory')

    def test_other_pcs(self):
        self.assertEqual(self.said(False, 32, 20), [])
        lines = self.said(False, 16, 4)
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith('Note: only 4.0 GB of memory is free right now'))


if __name__ == '__main__':
    unittest.main()
