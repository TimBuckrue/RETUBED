"""The log zip's line about the graphics card's memory (gui.py graphics_memory_facts / graphics_memory_about, from
the engine log: the game's start line and one-time "Graphics memory is full" line of RecompGpuMemory, and the
engine's own card size and low-memory messages). Nothing here starts the game."""
import argparse
import io
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'release')))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..')))
import gui as G  # noqa: E402
import headset as H  # noqa: E402

# an engine log of a release with the lines (as RecompGpuMemory writes them)
NEW = """[D3D12 Device Filter] Graphics Memory: 3962 MB
[Recomp] Graphics memory: Some GPU with 4096 MB. The game's budget is 3600 MB. It uses 150 MB now.
Vulkan - Suboptimal memory type used for buffer because of low memory
Vulkan - Suboptimal memory type used for image because of low memory
[Recomp] Graphics memory is full. The game uses 3500 MB of its 3600 MB budget on this 4096 MB card. The picture may slow down or freeze.
"""
# an earlier release: only the engine's own lines
OLD = """[D3D12 Device Filter] Graphics Memory: 3962 MB
Vulkan - Suboptimal memory type used for buffer because of low memory
Vulkan - Suboptimal memory type used for buffer because of low memory
Vulkan - Suboptimal memory type used for image because of low memory
"""


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


class GpuMemoryAboutTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_facts_of_a_release_with_the_lines(self):
        p = os.path.join(self.tmp, 'new.log')
        put(p, NEW)
        f = G.graphics_memory_facts(p)
        self.assertEqual(f, {'card_mb': 4096, 'start': True, 'full': (3500, 3600), 'low': 2})
        line = G.graphics_memory_about([(p, 'engine/player_20261215_120000.log')])
        self.assertEqual(line, '    Graphics memory: 4096 MB card. The game said it was full: yes, at 3500 of 3600 MB. '
                               'Engine low-memory messages: 2.')
        self.assertNotIn(';', line)

    def test_the_lines_the_game_writes_are_the_ones_read_here(self):
        with open(os.path.join(HERE, '..', '..', 'port', 'unity_test_kit', 'Assets', 'PortTest', 'Game',
                               'RecompGpuMemory.cs'), encoding='utf-8') as f:
            cs = f.read()
        self.assertIn('public const string StartPrefix = "[Recomp] Graphics memory: ";', cs)
        self.assertIn('public const string FullPrefix = "[Recomp] Graphics memory is full. ";', cs)
        self.assertIn('{StartPrefix}{(string.IsNullOrEmpty(card) ? "a card" : card)} with {cardMB} MB. ', cs)
        self.assertIn('"[Recomp] Graphics memory: a card with {unityMB} MB. ', cs)
        self.assertIn('{FullPrefix}The game uses {usedMB} MB of its {budgetMB} MB budget on this {cardMB} MB card.', cs)
        # as the game writes them, with the numbers filled in
        self.assertEqual(G.GPU_MEM_START.search('[Recomp] Graphics memory: a card with 3962 MB. The game cannot measure its use.').group(1), '3962')
        m = G.GPU_MEM_FULL.search('[Recomp] Graphics memory is full. The game uses 3890 MB of its 3900 MB budget on this 3962 MB card.')
        self.assertEqual(m.groups(), ('3890', '3900'))

    def test_no_full_line_says_no(self):
        p = os.path.join(self.tmp, 'fine.log')
        put(p, NEW.split('Vulkan')[0])
        self.assertIn('4096 MB card. The game said it was full: no. Engine low-memory messages: 0.',
                      G.graphics_memory_about([(p, 'engine/player_20261215_120000.log')]))

    def test_an_earlier_release_still_gives_the_card_and_the_engine_messages(self):
        p = os.path.join(self.tmp, 'old.log')
        put(p, OLD)
        self.assertEqual(G.graphics_memory_about([(p, 'engine/player_20261214_153110.log')]),
                         '    Graphics memory: 3962 MB card. The game said it was full: not checked by this release. '
                         'Engine low-memory messages: 3.')

    def test_no_engine_log_no_line(self):
        p = os.path.join(self.tmp, 'play.log')
        put(p, 'play')
        self.assertIsNone(G.graphics_memory_about([(p, 'launcher/play_20261214_153110.log')]))
        self.assertIsNone(G.graphics_memory_facts(os.path.join(self.tmp, 'missing.log')))

    def test_the_logs_zip_says_it_in_about_txt(self):
        data = os.path.join(self.tmp, 'recompdata')
        st = '20261214_153110'
        put(os.path.join(data, 'logs', f'play_{st}.log'), 'play')
        put(os.path.join(data, 'logs', 'game', f'player_{st}.log'), OLD)
        out = os.path.join(self.tmp, 'sent', 'logs.zip')
        with mock.patch.object(H, 'locallow_dir', lambda: os.path.join(self.tmp, 'LocalLow')), \
                mock.patch.dict(os.environ, {'RETUBED_CRASHES': os.path.join(self.tmp, 'no_crashes'),
                                             'RETUBED_VR_LOGS': os.path.join(self.tmp, 'no_vr_apps')}), \
                mock.patch.object(sys, 'stdout', io.StringIO()):
            G.cmd_logs(argparse.Namespace(data=data, out=out, max_bytes=None))
        about = zipfile.ZipFile(out).read('about.txt').decode('utf-8').splitlines()
        i = about.index('session 1: started 2026-12-14 15:31:10')
        self.assertEqual(about[i + 1], '    Graphics memory: 3962 MB card. The game said it was full: not checked by this '
                                       'release. Engine low-memory messages: 3.')

    def test_the_logs_zip_takes_an_engine_log_named_seconds_later(self):
        """a launch.py before 0.2.14 named the engine log by its own clock: 7 s after the play log when placing the mods'
        winhttp.dll took that long. It still goes with its session, and the next session keeps its own."""
        import time
        data = os.path.join(self.tmp, 'recompdata')
        logs = os.path.join(data, 'logs')
        put(os.path.join(logs, 'play_20261214_153110.log'), 'play')
        put(os.path.join(logs, 'game', 'player_20261214_153117.log'), NEW)
        put(os.path.join(logs, 'game', 'player_20261214_153117.log.summary.txt'), 'summary')
        put(os.path.join(logs, 'play_20261214_160000.log'), 'play')
        put(os.path.join(logs, 'game', 'player_20261214_160000.log'), OLD)
        put(os.path.join(logs, 'game', 'player_20261214_170000.log'), OLD)     # after every play log ended: no session's
        for st, ended in (('20261214_153110', 600), ('20261214_160000', 600)):
            t = time.mktime(time.strptime(st, '%Y%m%d_%H%M%S')) + ended
            os.utime(os.path.join(logs, f'play_{st}.log'), (t, t))
        sessions = G.log_sessions(data, game_logs=os.path.join(self.tmp, 'no_game_logs'), crashes=[])
        self.assertEqual([sorted(z for _, z in s['files']) for s in sessions],
                         [['engine/player_20261214_160000.log', 'launcher/play_20261214_160000.log'],
                          ['engine/player_20261214_153117.log', 'engine/player_20261214_153117.log.summary.txt',
                           'launcher/play_20261214_153110.log']])
        out = os.path.join(self.tmp, 'sent', 'logs.zip')
        with mock.patch.object(H, 'locallow_dir', lambda: os.path.join(self.tmp, 'LocalLow')), \
                mock.patch.dict(os.environ, {'RETUBED_CRASHES': os.path.join(self.tmp, 'no_crashes'),
                                             'RETUBED_VR_LOGS': os.path.join(self.tmp, 'no_vr_apps')}), \
                mock.patch.object(sys, 'stdout', io.StringIO()):
            G.cmd_logs(argparse.Namespace(data=data, out=out, max_bytes=None))
        z = zipfile.ZipFile(out)
        about = z.read('about.txt').decode('utf-8').splitlines()
        i = about.index('session 2: started 2026-12-14 15:31:10')
        self.assertEqual(about[i + 1], '    Graphics memory: 4096 MB card. The game said it was full: yes, at 3500 of 3600 '
                                       'MB. Engine low-memory messages: 2.')
        self.assertIn('session 2 (2026-12-14 15.31)/engine/player_20261214_153117.log', z.namelist())

    def test_a_late_engine_log_stays_inside_its_session(self):
        """not before the start, not after the play log's last line, not past the next start"""
        import time
        logs = os.path.join(self.tmp, 'logs')
        when = time.mktime(time.strptime('20261214_153110', '%Y%m%d_%H%M%S'))
        put(os.path.join(logs, 'play_20261214_153110.log'), 'play')
        os.utime(os.path.join(logs, 'play_20261214_153110.log'), (when + 30, when + 30))
        engines = G.stamped(['player_20261214_153105.log', 'player_20261214_153150.log'], 'player_')
        self.assertIsNone(G.late_engine_log(logs, 'play_20261214_153110.log', when, [when], {'20261214_153110': when}, engines))
        engines = G.stamped(['player_20261214_153105.log', 'player_20261214_153117.log', 'player_20261214_153125.log'],
                            'player_')
        self.assertEqual(G.late_engine_log(logs, 'play_20261214_153110.log', when, [when], {'20261214_153110': when},
                                           engines), '20261214_153117')
        self.assertIsNone(G.late_engine_log(logs, 'play_20261214_153110.log', when, [when, when + 5],
                                            {'20261214_153110': when}, engines), 'the next session began first')


if __name__ == '__main__':
    unittest.main()
