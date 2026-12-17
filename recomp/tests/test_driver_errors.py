"""Play (Debug): the graphics driver events of a session (rl_debug.py), their raw strings when Windows has no text for
them, the short count with its time, the graphics live kernel reports, and the count's line in the logs zip's about.txt
(gui.py). Made-up events only. Nothing here starts PowerShell or the game."""
import argparse
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'release')))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..')))
import gui as G  # noqa: E402
import headset as H  # noqa: E402
import rl_debug as D  # noqa: E402

EXE = 'RETUBED.exe'
START = time.mktime((2026, 12, 14, 16, 40, 0, 0, 0, -1))
END = time.mktime((2026, 12, 14, 16, 50, 0, 0, 0, -1))


def ev(t, provider, eid, msg='', log='System', level='Error', lv=2, strings=None):
    return {'Time': f'2026-12-14 {t}', 'Log': log, 'Provider': provider, 'Id': eid, 'Level': level, 'Lv': lv,
            'Message': msg, 'Strings': strings or []}


LIVE_141 = ('Fault bucket LKD_0x141_Tdr:6_IMAGE_examplegpu.sys, type 0\r\nEvent Name: LiveKernelEvent\r\nResponse: Not available\r\n'
            'Cab Id: 0\r\n\r\nProblem signature:\r\nP1: 141\r\nP2: ffff0000aaaa0000\r\nP3: fffff80000000000\r\nP4: 0\r\n\r\n'
            'Attached files:\r\n\\\\?\\C:\\Windows\\LiveKernelReports\\WATCHDOG\\WATCHDOG-20260102-0304.dmp\r\n'
            '\\\\?\\C:\\ProgramData\\Microsoft\\Windows\\WER\\Temp\\WER0000.tmp.WERInternalMetadata.xml\r\n')
LIVE_OTHER = 'Fault bucket LKD_0x1A1_Win32k, type 0\r\nEvent Name: LiveKernelEvent\r\nP1: 1a1\r\n'

SESSION = {'events': [
    ev('16:39:00', 'nvlddmkm', 153, strings=['\\Device\\Video3', 'Error occurred on GPUID: 100']),        # before the start
    ev('16:43:28', 'nvlddmkm', 13, strings=['\\Device\\Video3', 'Graphics Exception: ESR 0x404490=0x80000001', {'Bytes': 48}]),
    ev('16:43:28', 'nvlddmkm', 153, strings=['\\Device\\Video3', 'Error occurred on GPUID: 100', {'Bytes': 40}]),
    ev('16:43:29', 'Display', 4101, 'Display driver nvlddmkm stopped responding and has successfully recovered.',
       level='Warnung', lv=3),                                                                       # a German PC
    ev('16:43:30', 'Microsoft-Windows-DxgKrnl', 2, 'Informational only.', level='Information', lv=4),
    ev('16:43:31', 'Windows Error Reporting', 1001, LIVE_141, log='Application', level='Information', lv=4),
    ev('16:44:00', 'Windows Error Reporting', 1001, LIVE_OTHER, log='Application', level='Information', lv=4),
    ev('16:45:00', 'AmdK8', 1, 'a processor driver, not graphics'),
], 'errors': []}


class GraphicsEventTests(unittest.TestCase):
    def test_graphics_sources_by_name(self):
        for p in ('nvlddmkm', 'Display', 'amdkmdag', 'amdkmdap', 'amdwddmg', 'atikmdag', 'igfx', 'igfxn', 'igdkmd64',
                  'igdkmdn64', 'igdkmdnd64', 'Microsoft-Windows-DxgKrnl', 'dxgkrnl', 'NVLDDMKM'):
            self.assertTrue(D.is_graphics(p), p)
        for p in ('AmdK8', 'nvstor', 'nvdimm', 'nvmedisk', 'Disk', 'Microsoft-Windows-Kernel-Power', '', None):
            self.assertFalse(D.is_graphics(p), p)

    def test_the_raw_strings_stand_in_for_a_missing_text(self):
        three = ev('16:43:28', 'nvlddmkm', 153, strings=['\\Device\\Video3', 'Error occurred on GPUID: 100', {'Bytes': 40}])
        self.assertEqual(D.event_message(three, EXE), 'Windows has no text for this event. Its strings are "\\Device\\Video3", '
                                                      '"Error occurred on GPUID: 100", and 40 bytes of data.')
        two = ev('16:43:28', 'nvlddmkm', 153, strings=['\\Device\\Video3', 'x'])
        self.assertTrue(D.event_message(two, EXE).endswith('are "\\Device\\Video3" and "x".'))
        self.assertEqual(D.event_message(ev('16:43:28', 'nvlddmkm', 14), EXE), 'Windows has no text for this event.')
        # a text when there is one; a graphics driver's whole, up to its own limit
        long = ev('16:43:28', 'amdkmdag', 4101, 'word ' * 1000, strings=['ignored'])
        self.assertEqual(len(D.event_message(long, EXE)), D.GRAPHICS_MESSAGE_MOST + 3)
        other = ev('16:43:28', 'Microsoft-Windows-WER-SystemErrorReporting', 1001, 'word ' * 1000)
        self.assertEqual(len(D.event_message(other, EXE)), D.MESSAGE_MOST + 3)

    def test_the_session_lines_list_every_graphics_event_with_its_text(self):
        lines, errors, dropped = D.parse_events(json.dumps(SESSION), EXE)
        text = '\n'.join(lines)
        self.assertIn('2026-12-14 16:43:28 System "nvlddmkm" 13 Error: Windows has no text for this event. Its strings are '
                      '"\\Device\\Video3", "Graphics Exception: ESR 0x404490=0x80000001", and 48 bytes of data.', text)
        self.assertIn('"Display" 4101 Warnung: Display driver nvlddmkm stopped responding', text)
        self.assertIn('"Microsoft-Windows-DxgKrnl" 2', text)
        self.assertIn('WATCHDOG-20260102-0304.dmp', text)
        self.assertNotIn('AmdK8', text)
        self.assertEqual(dropped, 1)

    def test_the_count_its_time_and_the_live_kernel_reports(self):
        lines = D.graphics_lines(json.dumps(SESSION), START, END)
        self.assertEqual(lines[0], 'Graphics driver errors during this session: 3 at 16:43:28.',
                         'the one before the start and the information-level one do not count')
        self.assertEqual(lines[1], 'Graphics live kernel reports during this session: 1')
        self.assertEqual(lines[2], '  2026-12-14 16:43:31 code 141, a graphics engine stopped responding and was reset, '
                                   'file WATCHDOG-20260102-0304.dmp')
        self.assertEqual(len(lines), 3, 'the 1a1 report is not a graphics one')
        spread = {'events': [ev('16:41:00', 'igdkmd64', 1), ev('16:48:10', 'igdkmd64', 2)]}
        self.assertEqual(D.graphics_lines(json.dumps(spread), START, END)[0],
                         'Graphics driver errors during this session: 2 between 16:41:00 and 16:48:10.')
        quiet = {'events': [ev('16:41:00', 'Display', 1, 'fine', level='Information', lv=4)]}
        self.assertEqual(D.graphics_lines(json.dumps(quiet), START, END),
                         ['Graphics driver errors during this session: none.', 'Graphics live kernel reports during this session: 0'])
        self.assertEqual(D.graphics_lines(None, START, END), [])
        self.assertEqual(D.graphics_lines('not json', START, END), [])
        self.assertEqual(D.graphics_lines(json.dumps({'events': [{'Time': 'garbage'}, 'x', None]}), START, END)[0],
                         'Graphics driver errors during this session: none.')

    def test_the_query_names_this_pcs_driver_sources_and_asks_for_the_strings(self):
        s = D.events_script(START, END, extra=['igdkmd64'])
        self.assertIn('@("System","igdkmd64")', s)
        self.assertIn('Strings=', s)
        self.assertIn('Lv=[int]$_.Level', s)
        self.assertIn('InvariantCulture', s)
        self.assertIn('-MaxEvents 60', s)
        self.assertEqual(s.count('{'), s.count('}'))
        self.assertEqual(s.count('('), s.count(')'))
        # the registry's sources: only graphics ones, only new ones, a bounded number
        names = ['nvlddmkm', 'AmdK8', 'igdkmd64', 'IGDKMD64', 'igfxn', 'Display'] + [f'amdkm{i}' for i in range(40)]
        with mock.patch.object(D, 'reg_subkeys', lambda hive, path, most=4000: names):
            got = D.graphics_sources()
        self.assertEqual(got[:1], ['igdkmd64'])
        self.assertNotIn('AmdK8', got)
        self.assertNotIn('nvlddmkm', got)
        self.assertEqual(len(got), D.GRAPHICS_SOURCES_MOST)

    def test_a_session_file_carries_the_count(self):
        with tempfile.TemporaryDirectory() as t, \
                mock.patch.object(D, 'event_query', lambda s, e: json.dumps(SESSION)), \
                mock.patch.object(D, 'crash_lines', lambda s, e, exe: ['crash reports of the session: 0']), \
                mock.patch.object(D, 'powershell', lambda script, timeout=60: None), \
                mock.patch.object(D, 'graphics_sources', lambda: []), \
                mock.patch.object(D, 'start_sampler', lambda path: None), \
                mock.patch.object(D.time, 'time', lambda: END):
            s = D.Session(t, '20261214_164000', os.path.join(t, 'game'), [], None, started=START).start()
            s.thread.join(30)
            s.finish(0)
            text = open(s.system, encoding='utf-8').read()
        self.assertIn('display-driver, crash, and hang events during the session: 7', text)
        self.assertIn('\nGraphics driver errors during this session: 3 at 16:43:28.\n', text)
        self.assertIn('code 141', text)
        self.assertTrue(text.rstrip().endswith(D.END_MARK))


class AboutLineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def put(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(text)

    def test_the_line_is_read_from_the_system_file(self):
        p = os.path.join(self.tmp, 's.txt')
        self.put(p, 'x\nGraphics driver errors during this session: 9 at 16:43:28.\nGraphics live kernel reports during this session: 2\n')
        self.assertEqual(G.driver_errors_about([(p, 'debug/debug_20261214_164000_system.txt')]),
                         '    Graphics driver errors during this session: 9 at 16:43:28.')
        self.put(p, 'Graphics driver errors during this session: none.\n')
        self.assertIsNone(G.driver_errors_about([(p, 'debug/debug_20261214_164000_system.txt')]))
        self.assertIsNone(G.driver_errors_about([(p, 'launcher/play_20261214_164000.log')]))
        self.assertIsNone(G.driver_errors_about([(os.path.join(self.tmp, 'missing.txt'), 'debug/debug_20261214_164000_system.txt')]))

    def test_the_logs_zip_says_it_in_about_txt(self):
        data = os.path.join(self.tmp, 'recompdata')
        st = '20261214_164000'
        self.put(os.path.join(data, 'logs', f'play_{st}.log'), 'play')
        self.put(os.path.join(data, 'logs', 'debug', f'debug_{st}_system.txt'),
                 '--- after the game ended ---\nGraphics driver errors during this session: 9 at 16:43:28.\n--- end ---\n')
        out = os.path.join(self.tmp, 'sent', 'logs.zip')
        with mock.patch.object(H, 'locallow_dir', lambda: os.path.join(self.tmp, 'LocalLow')), \
                mock.patch.dict(os.environ, {'RETUBED_CRASHES': os.path.join(self.tmp, 'no_crashes'),
                                             'RETUBED_VR_LOGS': os.path.join(self.tmp, 'no_vr_apps')}), \
                mock.patch.object(sys, 'stdout', io.StringIO()):
            G.cmd_logs(argparse.Namespace(data=data, out=out, max_bytes=None))
        about = zipfile.ZipFile(out).read('about.txt').decode('utf-8').splitlines()
        i = about.index('session 1: started 2026-12-14 16:40:00')
        self.assertEqual(about[i + 1], '    Graphics driver errors during this session: 9 at 16:43:28.')


if __name__ == '__main__':
    unittest.main()
