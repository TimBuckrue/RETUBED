"""recomp/release/vr_logs.py and its part of "Zip my logs" (gui.py cmd_logs): the PC VR apps' own recent logs, with
made-up SteamVR, Virtual Desktop, and Quest Link folders (RETUBED_VR_LOGS): present, absent, too large, too old, a
hostile file name, another game's log, a link out of the folder, and the personal details scrubbed. Reads and writes
only below a temporary folder; nothing here starts the game or reads this PC's own VR logs."""
import argparse
import io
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
import vr_logs as VL  # noqa: E402

NOW = time.mktime((2026, 12, 16, 20, 0, 0, 0, 0, -1))
USER = 'testplayer'
PC = 'GAMINGRIG'
BS = chr(92)                                           # a backslash
HOME = BS.join(('C:', 'Users', USER))                # built, so the file holds no path of its own
MAIL = 'someone.name+vr' + '@' + 'mail-provider.test'
HOSTILE = 'vrclient_RETUBED \u00fcn\u00ef;&%$#!.txt'


class VrLogsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='vrlogs_')
        self.root = os.path.join(self.tmp, 'pc')
        self.steam = os.path.join(self.root, 'Steam', 'logs')
        self.vd = os.path.join(self.root, 'ProgramData', 'Virtual Desktop')
        self.ovr = os.path.join(self.root, 'LocalAppData', 'Oculus')
        self.env = {'RETUBED_VR_LOGS': self.root, 'USERPROFILE': HOME, 'USERNAME': USER,
                    'COMPUTERNAME': PC}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def put(self, folder, name, text, age_hours=1.0):
        os.makedirs(folder, exist_ok=True)
        p = os.path.join(folder, name)
        with open(p, 'w', encoding='utf-8', newline='') as f:
            f.write(text)
        t = NOW - age_hours * 3600
        os.utime(p, (t, t))
        return p

    def every_app(self):
        self.put(self.steam, 'vrserver.txt', 'Fri Dec 16 2026 19:59:58.123 - Driver lighthouse loaded\n')
        self.put(self.steam, 'vrcompositor.txt', 'compositor: frame timing ok\n')
        self.put(self.steam, 'vrclient_vrmonitor.txt', 'monitor up\n')
        self.put(self.steam, 'vrclient_RETUBED.txt', 'RETUBED connected\n')
        self.put(self.steam, 'vrclient_VRChat.txt', 'a game the player has\n')               # another program: never named
        self.put(self.steam, 'vrserver.previous.txt', 'last week\n', age_hours=72)              # too old
        self.put(self.vd, 'OpenXR.log', '[Error] xrEndFrame failed\n')
        self.put(self.vd, 'StreamerLog.txt', 'streamer started\n')
        self.put(self.vd, 'StreamerSettings.json', '{"settings": 1}\n')                          # not a log
        self.put(self.ovr, 'Service_2026-12-16_19.00.00.txt', 'OVRServer: Link connected\n')
        self.put(self.ovr, 'OculusClient_2026-12-16.txt', 'store page, account\n')               # the app's window: not taken

    def collect(self, data=None):
        return VL.collect(data, now=NOW, env=self.env)

    def test_present_taken_with_a_list(self):
        self.every_app()
        files, listing = self.collect()
        names = sorted(n for n, _ in files)
        self.assertEqual(names, sorted([
            'vr apps/steamvr/vrserver.txt', 'vr apps/steamvr/vrcompositor.txt', 'vr apps/steamvr/vrclient_vrmonitor.txt',
            'vr apps/steamvr/vrclient_RETUBED.txt', 'vr apps/virtual desktop/OpenXR.log',
            'vr apps/virtual desktop/StreamerLog.txt', 'vr apps/quest link/Service_2026-12-16_19.00.00.txt']))
        self.assertIn('SteamVR: 4 taken from Steam\\logs', listing)
        self.assertIn('left out: 1 older than 2 days', listing)
        self.assertIn('left out: 1 of other programs (not named here)', listing)
        self.assertNotIn('VRChat', listing)
        self.assertNotIn('OculusClient', listing)
        self.assertIn('Virtual Desktop: 2 taken', listing)
        self.assertIn('Quest Link: 1 taken', listing)
        self.assertEqual(dict(files)['vr apps/virtual desktop/OpenXR.log'], b'[Error] xrEndFrame failed\n')

    def test_absent_folders_said_not_found(self):
        files, listing = self.collect()
        self.assertEqual(files, [])
        for app, where in (('SteamVR', 'Steam\\logs'), ('Virtual Desktop', '%ProgramData%\\Virtual Desktop'),
                           ('Quest Link', '%LOCALAPPDATA%\\Oculus')):
            self.assertIn(f'{app}: not found ({where})', listing)

    def test_steamvr_logs_of_the_linux_host(self):
        # under Wine or Proton SteamVR writes to the host's Steam folder: found through Steam's own variable, the
        # host's root standing in as a folder, and the Linux user's name taken out the way the Windows one is
        tux = 'tuxplayer'
        host = os.path.join(self.tmp, 'host')
        logs = os.path.join(host, 'home', tux, '.local', 'share', 'Steam', 'logs')
        self.put(logs, 'vrserver.txt', f'driver loaded from /home/{tux}/.local/share/Steam/steamapps\n'
                                       f'config Z:{BS}home{BS}{tux}{BS}cfg read for {tux}\n')
        self.put(self.steam, 'vrserver.txt', 'the prefix has its own, empty of VR\n')
        env = dict(self.env, RETUBED_HOST_ROOT=host, STEAM_COMPAT_CLIENT_INSTALL_PATH=f'/home/{tux}/.local/share/Steam')
        self.assertEqual(VL.host_steam_logs(env), logs)
        files, listing = VL.collect(None, now=NOW, env=env)
        got = dict(files)
        self.assertEqual(list(got), ['vr apps/steamvr/vrserver.txt'])
        text = got['vr apps/steamvr/vrserver.txt'].decode('utf-8')
        self.assertEqual(text, 'driver loaded from /home/<user>/.local/share/Steam/steamapps\n'
                               f'config Z:{BS}home{BS}<user>{BS}cfg read for <user>\n')
        self.assertIn('SteamVR: 1 taken from Steam/logs on the Linux host', listing)
        self.assertNotIn(tux, listing)
        # without Steam's variable: the usual places below HOME, here the .steam/steam link's target as a folder
        shutil.rmtree(os.path.join(host, 'home', tux, '.local'))
        logs = os.path.join(host, 'home', tux, '.steam', 'steam', 'logs')
        self.put(logs, 'vrcompositor.txt', 'compositor up\n')
        env = dict(self.env, RETUBED_HOST_ROOT=host, HOME=f'/home/{tux}')
        self.assertEqual(VL.host_steam_logs(env), logs)
        self.assertEqual([z for z, _ in VL.collect(None, now=NOW, env=env)[0]], ['vr apps/steamvr/vrcompositor.txt'])
        # on Windows nothing changes: no host variables, or values that are no host paths
        self.assertIsNone(VL.host_steam_logs(self.env))
        for bad in ('', 'relative/Steam', '//server/share', f'C:{BS}Steam', '/home/x/../../etc', None):
            self.assertIsNone(VL.host_path(bad, env), bad)
        self.assertIsNone(VL.host_steam_logs(dict(self.env, RETUBED_HOST_ROOT=host, HOME=HOME)))
        self.assertEqual(VL.scrub(f'/home/{tux}/x and {tux}', self.env), f'/home/{tux}/x and {tux}')

    def test_no_steam_on_this_pc(self):
        with mock.patch.object(VL, 'steam_dir', lambda: None):
            src = VL.sources({'ProgramData': self.root, 'LOCALAPPDATA': self.root})
        self.assertIsNone(src[0][2])
        self.assertEqual(src[1][2], os.path.join(self.root, 'Virtual Desktop'))

    def test_too_large_keeps_the_end_from_a_whole_line(self):
        line = 'x' * 99 + '\n'
        body = ''.join(f'{i:08d} ' + line for i in range(20000)) + 'THE LAST LINE\n'      # about 2.1 MB
        self.put(self.steam, 'vrserver.txt', body)
        files, listing = self.collect()
        blob = dict(files)['vr apps/steamvr/vrserver.txt']
        self.assertLessEqual(len(blob), VL.FILE_CAP)
        self.assertTrue(blob.endswith(b'THE LAST LINE\n'))
        self.assertRegex(blob[:9].decode(), r'^\d{8} $')                                     # a whole line first
        self.assertIn('the end only', listing)

    def test_total_cap_and_per_app_cap(self):
        big = ('y' * 1000 + '\n') * 1100                                                       # 1.1 MB each
        for i in range(10):
            self.put(self.steam, f'vrclient_vrwebhelper_{i}.txt', big, age_hours=1 + i)
        files, listing = self.collect()
        self.assertLessEqual(len(files), VL.PER_APP)
        self.assertLessEqual(sum(len(b) for _, b in files), VL.TOTAL_CAP)
        self.assertIn('the VR app logs are full', listing)
        self.assertIn('vrclient_vrwebhelper_0.txt', [n.split('/')[-1] for n, _ in files])        # the newest first

    def test_hostile_names_dirs_and_links(self):
        self.put(self.steam, HOSTILE, 'ok\n')
        os.makedirs(os.path.join(self.steam, 'vrcompositor.txt'))                                # a folder, not a file
        outside = self.put(os.path.join(self.tmp, 'elsewhere'), 'secret.txt', 'not a log of SteamVR\n')
        try:
            os.symlink(outside, os.path.join(self.steam, 'vrserver.txt'))
            linked = True
        except (OSError, NotImplementedError):
            linked = False                                                                       # no right to make links here
        files, listing = self.collect()
        names = [n for n, _ in files]
        self.assertEqual(len(names), 1, names)
        self.assertRegex(names[0], r'^vr apps/steamvr/[A-Za-z0-9._ -]+$')
        self.assertTrue(names[0].startswith('vr apps/steamvr/vrclient_RETUBED'))
        self.assertNotIn('not a log of SteamVR', ''.join(b.decode() for _, b in files))
        if linked:
            self.assertNotIn('vr apps/steamvr/vrserver.txt', names)

    def test_scrubbed(self):
        text = (f'path {HOME}\\AppData\\Local\\x and {HOME.replace(chr(92), "/").lower().replace(USER, USER.upper())}/Documents\n'
                'user testplayer on GAMINGRIG; not testplayers\n'
                f'mail {MAIL}\n'
                'steam 76561198012345678 [U:1:52079950] meta user 4567890123456789\n'
                'access_token=abcDEF123456 "password": "hunter2" Authorization: Bearer abc.def.ghi1234567890\n'
                'token OC|1234567890|abcdefABCDEF0123456789\n'
                'peer 203.0.113.7 local 192.168.1.20 10.0.0.5 version 1.2.3.4567\n'
                'frame 123456 took 11.1 ms\n')
        out = VL.scrub(text, self.env)
        for gone in ('testplayer\\', 'TESTPLAYER/', 'GAMINGRIG', 'mail-provider.test', '76561198012345678', '52079950',
                     '4567890123456789', 'abcDEF123456', 'hunter2', 'abc.def.ghi1234567890', 'OC|1234567890', '203.0.113.7'):
            self.assertNotIn(gone, out)
        for kept in ('%USERPROFILE%\\AppData\\Local\\x', 'user <user> on <PC>', 'testplayers', '<e-mail>', '[U:1:<id>]',
                     '192.168.1.20', '10.0.0.5', 'frame 123456 took 11.1 ms', '1.2.3.4567'):
            self.assertIn(kept, out)

    def test_in_the_logs_zip(self):
        self.every_app()
        self.put(self.steam, 'vrcompositor.txt', 'path ' + HOME + BS + 'x\n')
        data = os.path.join(self.tmp, 'recompdata')
        os.makedirs(os.path.join(data, 'logs'))
        with open(os.path.join(data, 'logs', 'play_20261216_195000.log'), 'w') as f:
            f.write('play\n')
        out = os.path.join(self.tmp, 'sent', 'logs.zip')
        env = dict(self.env, RETUBED_CRASHES=os.path.join(self.tmp, 'no_crashes'))
        with mock.patch.object(H, 'locallow_dir', lambda: os.path.join(self.tmp, 'LocalLow')), \
                mock.patch.dict(os.environ, env), mock.patch.object(VL.time, 'time', lambda: NOW), \
                mock.patch.object(sys, 'stdout', io.StringIO()):
            G.cmd_logs(argparse.Namespace(data=data, out=out, max_bytes=None))
        z = zipfile.ZipFile(out)
        names = z.namelist()
        self.assertIn('vr apps/list.txt', names)
        self.assertIn('vr apps/steamvr/vrcompositor.txt', names)
        self.assertIn('VR app logs: 7 (see vr apps/list.txt)', z.read('about.txt').decode().splitlines())
        self.assertEqual(z.read('vr apps/steamvr/vrcompositor.txt'), ('path %USERPROFILE%' + BS + 'x\n').encode())
        everything = b''.join(z.read(n) for n in names)
        self.assertNotIn(b'VRChat', everything)
        self.assertNotIn(b'a game the player has', everything)

    def test_left_out_first_when_the_zip_is_too_large(self):
        noise = os.urandom(400_000).hex() + '\n'                                                # hard to compress
        self.put(self.steam, 'vrserver.txt', noise)
        data = os.path.join(self.tmp, 'recompdata')
        os.makedirs(os.path.join(data, 'logs'))
        with open(os.path.join(data, 'logs', 'play_20261216_195000.log'), 'w') as f:
            f.write(os.urandom(100_000).hex())
        out = os.path.join(self.tmp, 'sent', 'logs.zip')
        env = dict(self.env, RETUBED_CRASHES=os.path.join(self.tmp, 'no_crashes'))
        with mock.patch.object(H, 'locallow_dir', lambda: os.path.join(self.tmp, 'LocalLow')), \
                mock.patch.dict(os.environ, env), mock.patch.object(VL.time, 'time', lambda: NOW), \
                mock.patch.object(sys, 'stdout', io.StringIO()):
            G.cmd_logs(argparse.Namespace(data=data, out=out, max_bytes=300_000))
        z = zipfile.ZipFile(out)
        self.assertFalse(any(n.startswith('vr apps/') for n in z.namelist()))
        self.assertIn('VR app logs: left out to stay under the size limit', z.read('about.txt').decode().splitlines())
        self.assertTrue(any(n.endswith('play_20261216_195000.log') for n in z.namelist()))


class DebugLogTrimTest(unittest.TestCase):
    def test_a_shortened_debug_log_keeps_its_xr_and_enemy_shot_lines(self):
        tmp = tempfile.mkdtemp(prefix='vrlogs_trim_')
        try:
            p = os.path.join(tmp, 'debug_20261216_195000.log')
            hb = b''.join(b'19:50:%02d.000 f%d HB fps 90 ' % (i % 60, i) + b'z' * 400 + b'\n' for i in range(4000))
            with open(p, 'wb') as f:
                f.write(b'=== RETUBED debug log (Play (Debug)) ===\n=== end of header ===\n')
                f.write(b'19:50:00.100 f10 XR engine log: [XR] [1][19:50:00.100][Error  ] xrEndFrame: XR_ERROR_RUNTIME_FAILURE\n')
                f.write(b"19:50:00.200 f11 ESHOT Sosig 'S' with SosigGun 'G' at (0.0, 1.0, 2.0), 3.0 m from the player's head\n")
                f.write(hb)
            out = G.trim_debug_log(p, 64 << 10)
            self.assertIn(b' XR engine log: [XR] [1][19:50:00.100][Error  ] xrEndFrame', out)
            self.assertIn(b" ESHOT Sosig 'S' with SosigGun 'G'", out)
            self.assertLess(len(out), os.path.getsize(p))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
