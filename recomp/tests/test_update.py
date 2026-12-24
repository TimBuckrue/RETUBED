"""recomp/release/update.py (RETUBED.exe --update) with made-up release zips and a release page read from files.

    python -m unittest recomp.tests.test_update        (standard library only; no network)
"""
import contextlib
import hashlib
import io
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'release')))
import update as U  # noqa: E402


def make_zip(path, version, build_id, game='v200584', leave_out=(), extra=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with zipfile.ZipFile(path, 'w') as z:
        for n in U.NEEDED:
            if n in leave_out:
                continue
            if n == 'app/release.json':
                z.writestr(n, json.dumps({'name': 'RETUBED', 'version': version, 'build_id': build_id, 'game_build': game,
                                          'built': '2026-12-10'}))
            else:
                z.writestr(n, f'{n} of {version}')
        z.writestr('README.txt', 'read me ' + version)
        for n, data in (extra or {}).items():
            z.writestr(n, data)
    return path


class UpdateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='retubed_update_')
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.app = os.path.join(self.tmp, 'top', 'app')
        self.data = os.path.join(self.tmp, 'top', 'recompdata')
        os.makedirs(self.app)
        with open(os.path.join(self.app, 'release.json'), 'w', encoding='utf-8') as f:
            json.dump({'name': 'RETUBED', 'version': '0.1.0', 'build_id': 'aaa', 'game_build': 'v200584', 'built': '2026-12-09'}, f)
        self.answers = []
        p = mock.patch.object(U, 'INPUT', lambda prompt='': self.answers.pop(0) if self.answers else (_ for _ in ()).throw(EOFError()))
        p.start()
        self.addCleanup(p.stop)

    def run_update(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = U.main(['--data', self.data, '--app', self.app, '--no-pause'] + list(args))
        self.text = buf.getvalue()
        return code

    def page(self, releases):
        """a release page as files: [(version, build_id, game, draft, with_feed)] -> the feed's address"""
        out = []
        for version, build_id, game, draft, with_feed in releases:
            d = os.path.join(self.tmp, 'page', version)
            zp = make_zip(os.path.join(d, f'RETUBED-v{version}-Windows-x64.zip'), version, build_id, game)
            assets = [{'name': os.path.basename(zp), 'browser_download_url': pathlib.Path(zp).as_uri()}]
            if with_feed:
                fp = os.path.join(d, U.FEED_ASSET)
                with open(fp, 'w', encoding='utf-8') as f:
                    json.dump({'version': version, 'build_id': build_id, 'game_build': game, 'built': '2026-12-10',
                               'zip': os.path.basename(zp), 'size': os.path.getsize(zp),
                               'sha256': hashlib.sha256(open(zp, 'rb').read()).hexdigest()}, f)
                assets.append({'name': U.FEED_ASSET, 'browser_download_url': pathlib.Path(fp).as_uri()})
            out.append({'tag_name': 'v' + version, 'draft': draft, 'prerelease': True, 'html_url': 'page', 'assets': assets})
        feed = os.path.join(self.tmp, 'page', 'releases.json')
        with open(feed, 'w', encoding='utf-8') as f:
            json.dump(out, f)
        return pathlib.Path(feed).as_uri()

    def ready(self):
        with open(os.path.join(self.data, 'update', 'ready.json'), encoding='utf-8') as f:
            return json.load(f)

    def test_versions(self):
        self.assertGreater(U.version_key('0.10.0'), U.version_key('0.9.3'))
        self.assertEqual(U.version_key('v1.2'), (1, 2))
        have = {'version': '0.1.0', 'build_id': 'aaa', 'built': '2026-12-09'}
        self.assertTrue(U.newer({'version': '0.2.0', 'build_id': 'bbb'}, have))
        self.assertFalse(U.newer({'version': '0.0.9', 'build_id': 'bbb'}, have))
        self.assertFalse(U.newer({'version': '0.1.0', 'build_id': 'aaa'}, have))
        self.assertTrue(U.newer({'version': '0.1.0', 'build_id': 'bbb', 'built': '2026-12-10'}, have), 'the same version built again')
        self.assertFalse(U.newer({'version': '0.1.0', 'build_id': 'bbb', 'built': '2026-12-01'}, have))

    def test_the_first_middle_number_change(self):
        # 0.3.0 is the first release whose middle number moved (a new game build): it must read as newer than every
        # 0.2.x, the two-digit last numbers included, wherever versions are compared
        import modman as MM
        import modupdate as MU
        self.assertGreater(U.version_key('0.3.0'), U.version_key('0.2.22'))
        self.assertGreater(U.version_key('0.3.0'), U.version_key('0.2.9'))
        self.assertGreater(U.version_key('0.2.22'), U.version_key('0.2.9'))
        for old in ('0.2.22', '0.2.9'):
            have = {'version': old, 'build_id': 'aaa', 'game_build': 'v200599', 'built': '2026-12-22'}
            offer = {'version': '0.3.0', 'build_id': 'bbb', 'game_build': 'v200609', 'built': '2026-12-01'}
            self.assertTrue(U.newer(offer, have), old)
            self.assertFalse(U.newer(have, dict(offer, built='2026-12-24')), old)
            view = U.offer_view(offer, have)
            self.assertEqual((view['version'], view['have'], view['needs_quest']), ('0.3.0', old, True))
        # a mod's "retubed" / "retubed_min" of 0.3.0 waits for 0.3.0, and one of 0.2.9 or 0.2.22 is met by it
        self.assertGreater(MM.version_tuple('0.3.0'), MM.version_tuple('0.2.22'))
        self.assertLessEqual(MM.version_tuple('0.2.22'), MM.version_tuple('0.3.0'))
        self.assertLessEqual(MM.version_tuple('0.2.9'), MM.version_tuple('0.3.0'))
        self.assertTrue(MU.newer('0.3.0', '0.2.22'))
        self.assertFalse(MU.newer('0.2.22', '0.3.0'))

    def test_0_3_0_is_offered_over_0_2_22_from_the_release_page(self):
        with open(os.path.join(self.app, 'release.json'), 'w', encoding='utf-8') as f:
            json.dump({'name': 'RETUBED', 'version': '0.2.22', 'build_id': 'aaa', 'game_build': 'v200599',
                       'built': '2026-12-22'}, f)
        feed = self.page([('0.2.9', 'nnn', 'v200596', False, True), ('0.3.0', 'ddd', 'v200609', False, True),
                          ('0.2.22', 'aaa', 'v200599', False, True), ('0.2.10', 'ttt', 'v200596', False, True)])
        self.assertEqual(U.find_offer(feed)['version'], '0.3.0')
        self.assertEqual(self.run_update('--feed', feed, '--yes'), U.EXIT_STAGED, self.text)
        self.assertEqual(self.ready()['version'], '0.3.0')
        self.assertIn('Available: RETUBED 0.3.0 (for game build v200609)', self.text)
        self.assertIn('another version of the game', self.text)

    def test_a_zip_on_this_pc_is_staged(self):
        zp = make_zip(os.path.join(self.tmp, 'dl', 'RETUBED-v0.2.0.zip'), '0.2.0', 'bbb')
        self.assertEqual(self.run_update(zp, '--yes'), U.EXIT_STAGED, self.text)
        r = self.ready()
        self.assertEqual((r['version'], r['build_id'], r['game_build']), ('0.2.0', 'bbb', 'v200584'))
        self.assertTrue(os.path.isfile(os.path.join(r['staged'], 'app', 'python', 'python.exe')))
        self.assertTrue(os.path.isfile(os.path.join(r['staged'], 'RETUBED.exe')))
        self.assertIn('no headset needed', self.text)
        # nothing of the release that is here was touched: RETUBED.exe does the swap
        self.assertEqual(os.listdir(self.app), ['release.json'])

    def test_another_game_build_says_the_quest_is_needed(self):
        zp = make_zip(os.path.join(self.tmp, 'dl', 'new.zip'), '0.2.0', 'bbb', game='v200700')
        self.answers = ['']                          # Update now? [Y]
        self.assertEqual(self.run_update(zp), U.EXIT_STAGED, self.text)
        self.assertIn('another version of the game', self.text)
        self.assertIn('Quest', self.text)
        self.assertIn('saves and your settings are kept', self.text)

    def test_declined_or_same_release_changes_nothing(self):
        zp = make_zip(os.path.join(self.tmp, 'dl', 'new.zip'), '0.2.0', 'bbb')
        self.answers = ['n']
        self.assertEqual(self.run_update(zp), U.EXIT_OK)
        self.assertFalse(os.path.exists(os.path.join(self.data, 'update', 'ready.json')))
        same = make_zip(os.path.join(self.tmp, 'dl', 'same.zip'), '0.1.0', 'aaa')
        self.assertEqual(self.run_update(same, '--yes'), U.EXIT_OK)
        self.assertIn('already here', self.text)
        older = make_zip(os.path.join(self.tmp, 'dl', 'older.zip'), '0.0.5', 'ccc')
        self.answers = ['']                          # not newer: put it in place anyway? [N]
        self.assertEqual(self.run_update(older), U.EXIT_OK)
        self.assertFalse(os.path.exists(os.path.join(self.data, 'update', 'ready.json')))

    def test_not_a_release_zip(self):
        bad = make_zip(os.path.join(self.tmp, 'dl', 'bad.zip'), '0.2.0', 'bbb', leave_out=('app/python/python.exe',))
        self.assertEqual(self.run_update(bad, '--yes'), U.EXIT_FAILED)
        self.assertIn('not a RETUBED release zip', self.text)
        old = make_zip(os.path.join(self.tmp, 'dl', 'old.zip'), '0.2.0', 'bbb', leave_out=('app/converter/recomp/release/update.py',))
        self.assertEqual(self.run_update(old, '--yes'), U.EXIT_FAILED)
        self.assertIn('older release', self.text)
        self.assertEqual(self.run_update(os.path.join(self.tmp, 'nowhere.zip'), '--yes'), U.EXIT_FAILED)
        evil = make_zip(os.path.join(self.tmp, 'dl', 'evil.zip'), '0.2.0', 'bbb', extra={'../outside.txt': 'x'})
        self.assertEqual(self.run_update(evil, '--yes'), U.EXIT_FAILED)
        self.assertFalse(os.path.exists(os.path.join(self.data, 'update', 'outside.txt')))
        self.assertFalse(os.path.exists(os.path.join(self.data, 'update', 'ready.json')))

    def test_from_the_release_page(self):
        feed = self.page([('0.1.0', 'aaa', 'v200584', False, True), ('0.3.0', 'ddd', 'v200700', True, True),
                          ('0.2.0', 'bbb', 'v200584', False, True), ('0.2.5', 'eee', 'v200584', False, False)])
        self.assertEqual(self.run_update('--feed', feed, '--yes'), U.EXIT_STAGED, self.text)
        # the draft and the release without update information are passed over
        self.assertEqual(self.ready()['version'], '0.2.0')
        self.assertIn('Available: RETUBED 0.2.0 (for game build v200584)', self.text)
        self.assertTrue(os.path.isfile(os.path.join(self.data, 'update', 'RETUBED-v0.2.0-Windows-x64.zip')))

    def test_page_with_nothing_newer_or_unreadable(self):
        feed = self.page([('0.1.0', 'aaa', 'v200584', False, True)])
        self.assertEqual(self.run_update('--feed', feed, '--yes'), U.EXIT_OK)
        self.assertIn('newest release', self.text)
        self.assertEqual(self.run_update('--feed', pathlib.Path(os.path.join(self.tmp, 'gone.json')).as_uri(), '--yes'), U.EXIT_FAILED)
        self.assertIn('drag it onto RETUBED.exe', self.text)

    def test_a_damaged_download_is_refused(self):
        feed = self.page([('0.2.0', 'bbb', 'v200584', False, True)])
        zp = os.path.join(self.tmp, 'page', '0.2.0', 'RETUBED-v0.2.0-Windows-x64.zip')
        with open(zp, 'r+b') as f:
            f.seek(10)
            f.write(b'\xff\xff')
        self.assertEqual(self.run_update('--feed', feed, '--yes'), U.EXIT_FAILED)
        self.assertIn('damaged', self.text)
        self.assertFalse(os.path.exists(os.path.join(self.data, 'update', 'ready.json')))


if __name__ == '__main__':
    unittest.main()
