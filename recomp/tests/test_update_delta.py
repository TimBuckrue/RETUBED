"""recomp/release/update.py: only the changed files of a release are downloaded (stage_delta, read out of the zip on a
web server with Range requests), and the look for a new version by itself (check / start_check / pending).

    python -m unittest recomp.tests.test_update_delta     (standard library only; a web server on 127.0.0.1)
"""
import contextlib
import functools
import hashlib
import http.server
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'release')))
import update as U  # noqa: E402
import build_release as B  # noqa: E402


def rd(path):
    with open(path, 'rb') as f:
        return f.read()


def wr(path, data):
    with open(path, 'wb') as f:
        f.write(data if isinstance(data, bytes) else data.encode('utf-8'))


def rj(path):
    return json.loads(rd(path).decode('utf-8'))


class Handler(http.server.BaseHTTPRequestHandler):
    """files of one folder; Range requests (a-b, a-) answered with 206 unless the server is told not to. The last n
    bytes (-n) get 501, as GitHub's file server answers them, unless stats['suffix'] says otherwise."""
    def __init__(self, *a, root=None, stats=None, **kw):
        self.root, self.stats = root, stats
        super().__init__(*a, **kw)

    def log_message(self, *a):
        pass

    def do_GET(self):
        path = os.path.join(self.root, *self.path.lstrip('/').split('/'))
        if not os.path.isfile(path):
            self.send_error(404)
            return
        data = rd(path)
        rng = self.headers.get('Range')
        self.stats['requests'] += 1
        if rng:
            self.stats.setdefault('asked', []).append(rng)
        if rng and self.stats.get('ranges', True):
            a, b = rng.split('=')[1].split('-')
            if a == '' and not self.stats.get('suffix'):
                self.send_error(501, 'Unsupported client range')
                return
            if a == '':
                start, end = max(0, len(data) - int(b)), len(data) - 1
            else:
                start, end = int(a), min(int(b) if b else len(data) - 1, len(data) - 1)
            body = data[start:end + 1]
            self.send_response(206)
            self.send_header('Content-Range', f'bytes {start}-{end}/{len(data)}')
        else:
            body = data
            self.send_response(200)
        self.stats['bytes'] += len(body)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def make_release(top, version, files, game='v200596'):
    """a release folder as build_release.py lays it out: RETUBED.exe and README.txt at the top, the rest in app/ with
    RELEASE_FILES.tsv (size and SHA-256 of every other file in app/) and release.json (build_id = the list's hash)"""
    app = os.path.join(top, 'app')
    base = {'python/python.exe': b'python ' * 3000, 'converter/recomp/release/rl_build.py': b'# build\n',
            'converter/recomp/release/update.py': b'# update\n', 'player/RETUBED/big.bin': os.urandom(2_500_000),
            'tools/rewind/a.dll': os.urandom(1_200_000)}
    base.update(files)
    for rel, data in base.items():
        p = os.path.join(app, *rel.split('/'))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        wr(p, data)
    exe = f'launcher {version}'.encode() if 'launcher' not in files else files['launcher']
    wr(os.path.join(top, 'RETUBED.exe'), exe)
    wr(os.path.join(top, 'README.txt'), b'read me, the same in every version')
    rows = sorted((r, len(d), hashlib.sha256(d).hexdigest()) for r, d in base.items() if r != 'launcher')
    table = 'path\tsize\tsha256\n' + ''.join(f'{r}\t{s}\t{h}\n' for r, s, h in rows)
    wr(os.path.join(app, 'RELEASE_FILES.tsv'), table)
    rel = {'name': 'RETUBED', 'version': version, 'game_build': game, 'built': '2026-12-11',
           'build_id': hashlib.sha256(table.encode()).hexdigest(),
           'launcher': {'program': '../RETUBED.exe', 'sha256': hashlib.sha256(exe).hexdigest()}}
    wr(os.path.join(app, 'release.json'), json.dumps(rel))
    return rel


def zip_tree(top, path):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for dp, _, fns in os.walk(top):
            for fn in sorted(fns):
                p = os.path.join(dp, fn)
                z.write(p, os.path.relpath(p, top).replace(os.sep, '/'))
    return path


def tree(folder):
    out = {}
    for dp, _, fns in os.walk(folder):
        for fn in fns:
            p = os.path.join(dp, fn)
            out[os.path.relpath(p, folder).replace(os.sep, '/')] = hashlib.sha256(rd(p)).hexdigest()
    return out


class DeltaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='retubed_delta_')
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.top = os.path.join(self.tmp, 'here')
        self.app = os.path.join(self.top, 'app')
        self.data = os.path.join(self.top, 'recompdata')
        self.common = {'converter/docs/CHANGELOG.md': b'## 0.3.0\n- a\n', 'converter/recomp/convert.py': b'x = 1\n' * 500}
        self.old = make_release(self.top, '0.2.2', self.common)
        # the new release: one file changed, one added, the big ones as they were
        self.newtop = os.path.join(self.tmp, 'new', 'RETUBED')
        shutil.copytree(self.top, self.newtop)
        files = {k: rd(os.path.join(self.app, *k.split('/'))) for k in
                 ('python/python.exe', 'player/RETUBED/big.bin', 'tools/rewind/a.dll')}
        files.update(self.common)
        files.update({'converter/recomp/convert.py': b'x = 2\n' * 500, 'converter/recomp/new_tool.py': b'# new\n'})
        self.new = make_release(self.newtop, '0.3.0', files)
        self.page = os.path.join(self.tmp, 'page')
        os.makedirs(self.page)
        self.zip = zip_tree(self.newtop, os.path.join(self.page, 'RETUBED-v0.3.0-Windows-x64.zip'))
        self.stats = {'requests': 0, 'bytes': 0, 'ranges': True}
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Handler, root=self.page, stats=self.stats))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f'http://127.0.0.1:{self.server.server_address[1]}'
        self.offer = {'version': '0.3.0', 'build_id': self.new['build_id'], 'game_build': 'v200596', 'built': '2026-12-11',
                      'zip': os.path.basename(self.zip), 'size': os.path.getsize(self.zip),
                      'sha256': hashlib.sha256(rd(self.zip)).hexdigest(), 'notes': ['Faster updates.'],
                      'url': f'{self.url}/{os.path.basename(self.zip)}'}
        U.save_settings(self.data, check=True)      # the setup's question, answered yes

    def feed(self):
        wr(os.path.join(self.page, U.FEED_ASSET), json.dumps(self.offer))
        wr(os.path.join(self.page, 'releases.json'), json.dumps([{'tag_name': 'v0.3.0', 'draft': False, 'html_url': 'page', 'assets': [
            {'name': self.offer['zip'], 'browser_download_url': self.offer['url']},
            {'name': U.FEED_ASSET, 'browser_download_url': f'{self.url}/{U.FEED_ASSET}'}]}]))
        return f'{self.url}/releases.json'

    def staged(self):
        return os.path.join(self.data, 'update', 'staged')

    def test_only_what_changed_is_downloaded_and_the_result_is_the_unpacked_zip(self):
        got = U.stage_delta(self.offer, self.app, self.data)
        with zipfile.ZipFile(self.zip) as z:
            z.extractall(os.path.join(self.tmp, 'whole'))
        self.assertEqual(tree(self.staged()), tree(os.path.join(self.tmp, 'whole')))
        # convert.py, new_tool.py, RELEASE_FILES.tsv, release.json and RETUBED.exe (its text names the version)
        self.assertEqual(got['downloaded'], 5)
        self.assertEqual(got['reused'], len(tree(self.staged())) - 5)
        self.assertLess(self.stats['bytes'], os.path.getsize(self.zip) // 4, 'the big files did not travel')
        self.assertLess(got['requests'], 12)
        ready = rj(os.path.join(self.data, 'update', 'ready.json'))
        self.assertEqual((ready['version'], ready['build_id']), ('0.3.0', self.new['build_id']))

    def test_the_setup_lock_is_not_part_of_the_release(self):
        # gui.py holds <data>\setup.lock while it stages an update: the staged release is still the unpacked zip
        import rl_build as RB
        listed = B.file_table(self.app)
        lock = RB.SetupLock(self.data)
        self.assertTrue(lock.acquire(0) and lock.held)
        try:
            got = U.stage_delta(self.offer, self.app, self.data)
            self.assertEqual(B.file_table(self.app), listed, 'the list of app/ (RELEASE_FILES.tsv) does not see it')
        finally:
            lock.release()
        with zipfile.ZipFile(self.zip) as z:
            z.extractall(os.path.join(self.tmp, 'whole'))
        self.assertEqual(tree(self.staged()), tree(os.path.join(self.tmp, 'whole')))
        self.assertEqual(got['downloaded'], 5)
        self.assertFalse([n for n in tree(self.staged()) if n.endswith(RB.LOCK)])

    def test_a_file_changed_on_this_pc_is_downloaded_again(self):
        wr(os.path.join(self.app, 'tools', 'rewind', 'a.dll'), rd(os.path.join(self.app, 'tools', 'rewind', 'a.dll')) + b'x')   # another size
        p = os.path.join(self.app, 'python', 'python.exe')
        d = bytearray(rd(p)); d[10] ^= 1; wr(p, bytes(d))               # same size, other bytes
        got = U.stage_delta(self.offer, self.app, self.data)
        self.assertEqual(got['downloaded'], 7)
        self.assertEqual(tree(self.staged())['app/python/python.exe'],
                         hashlib.sha256(rd(os.path.join(self.newtop, 'app', 'python', 'python.exe'))).hexdigest())

    def test_a_large_changed_file_takes_few_requests(self):
        big = os.urandom(3_000_000)       # does not compress: 3 MB travel
        files = {k: rd(os.path.join(self.newtop, 'app', *k.split('/'))) for k in
                 ('python/python.exe', 'tools/rewind/a.dll', 'converter/recomp/convert.py', 'converter/docs/CHANGELOG.md')}
        files['player/RETUBED/big.bin'] = big
        top2 = os.path.join(self.tmp, 'new2', 'RETUBED')
        rel = make_release(top2, '0.4.0', files)
        zp = zip_tree(top2, os.path.join(self.page, 'RETUBED-v0.4.0-Windows-x64.zip'))
        offer = dict(self.offer, version='0.4.0', build_id=rel['build_id'], url=f'{self.url}/{os.path.basename(zp)}',
                     size=os.path.getsize(zp))
        got = U.stage_delta(offer, self.app, self.data)
        self.assertEqual(rd(os.path.join(self.staged(), 'app', 'player', 'RETUBED', 'big.bin')), big)
        self.assertLess(got['requests'], 16, 'reads that carry on ask for more at a time')

    def test_every_request_names_both_ends_as_github_wants(self):
        # GitHub's file server answers bytes=-n with 501: before 0.2.13 every update fell back to the whole zip
        got = U.stage_delta(self.offer, self.app, self.data)
        self.assertEqual(got['downloaded'], 5)
        self.assertTrue(self.stats['asked'])
        for rng in self.stats['asked']:
            a, b = rng.split('=')[1].split('-')
            self.assertTrue(a and b, rng)
        self.assertLess(self.stats['bytes'], os.path.getsize(self.zip) // 4)

    def test_without_the_size_one_byte_tells_the_length(self):
        offer = dict(self.offer)
        del offer['size']
        got = U.stage_delta(offer, self.app, self.data)
        self.assertEqual(got['downloaded'], 5)
        self.assertEqual(self.stats['asked'][0], 'bytes=0-0')

    def test_a_zip_of_another_size_than_the_release_names_means_the_whole_zip(self):
        with self.assertRaises(U.NoDelta):
            U.stage_delta(dict(self.offer, size=self.offer['size'] - 10), self.app, self.data)
        self.assertFalse(os.path.exists(os.path.join(self.data, 'update', 'ready.json')))

    def test_a_server_without_ranges_means_the_whole_zip(self):
        self.stats['ranges'] = False
        with self.assertRaises(U.NoDelta):
            U.stage_delta(self.offer, self.app, self.data)
        self.assertFalse(os.path.exists(os.path.join(self.data, 'update', 'ready.json')))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = U.main(['--data', self.data, '--app', self.app, '--feed', self.feed(), '--yes', '--no-pause'])
        self.assertEqual(code, U.EXIT_STAGED)
        self.assertIn('Downloading the whole release', buf.getvalue())
        self.assertTrue(os.path.isfile(os.path.join(self.data, 'update', self.offer['zip'])))
        self.assertEqual(tree(self.staged())['app/converter/recomp/convert.py'], hashlib.sha256(b'x = 2\n' * 500).hexdigest())

    def test_another_zip_than_the_page_describes_is_refused(self):
        with self.assertRaises(U.Stop):
            U.stage_delta(dict(self.offer, build_id='ffff'), self.app, self.data)
        self.assertFalse(os.path.isdir(self.staged()) and os.listdir(self.staged()))

    def test_a_list_that_is_not_the_releases_is_not_trusted(self):
        # release.json names another list hash: no delta from it (the whole zip has its own SHA-256 to answer to)
        with zipfile.ZipFile(self.zip) as z:
            members = {n: z.read(n) for n in z.namelist()}
        rel = json.loads(members['app/release.json']); rel['build_id'] = '0' * 64
        members['app/release.json'] = json.dumps(rel).encode()
        with zipfile.ZipFile(self.zip, 'w', zipfile.ZIP_DEFLATED) as z:
            for n, d in members.items():
                z.writestr(n, d)
        with self.assertRaises(U.NoDelta):
            U.stage_delta(dict(self.offer, build_id='0' * 64), self.app, self.data)

    def test_the_update_window_from_the_page(self):
        answers = ['']          # Update now? [Y]
        with mock.patch.object(U, 'INPUT', lambda prompt='': answers.pop(0)):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = U.main(['--data', self.data, '--app', self.app, '--feed', self.feed()])
        text = buf.getvalue()
        self.assertEqual(code, U.EXIT_STAGED)
        self.assertEqual(answers, [], 'one question, and no "press Enter" when RETUBED.exe carries on by itself')
        self.assertIn('- Faster updates.', text)
        self.assertIn('5 files downloaded', text)
        self.assertFalse(os.path.exists(os.path.join(self.data, 'update', self.offer['zip'])), 'the zip was not downloaded')
        acc = rj(os.path.join(self.data, 'update', U.ACCEPTED))
        self.assertEqual(acc['build_id'], self.new['build_id'])

    def test_accepted_asks_nothing_and_waits_only_when_it_failed(self):
        with mock.patch.object(U, 'INPUT', side_effect=AssertionError('asked')):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(U.main(['--data', self.data, '--app', self.app, '--feed', self.feed(), '--accepted']),
                                 U.EXIT_STAGED)
        asked = []
        with mock.patch.object(U, 'INPUT', lambda prompt='': asked.append(prompt) or ''):
            with contextlib.redirect_stdout(io.StringIO()):
                code = U.main(['--data', self.data, '--app', self.app, '--feed', f'{self.url}/nothing.json', '--accepted'])
        self.assertEqual(code, U.EXIT_FAILED)
        self.assertEqual(len(asked), 1, 'the window stays so the reason can be read')

    # ---- by itself
    def test_check_leaves_the_offer_and_is_not_repeated_within_the_day(self):
        feed = self.feed()
        self.assertEqual(U.check(self.data, self.app, feed, now=1_000_000)['version'], '0.3.0')
        offer = rj(os.path.join(self.data, 'update', U.OFFER))
        self.assertEqual((offer['version'], offer['notes']), ('0.3.0', ['Faster updates.']))
        n = self.stats['requests']
        self.assertIsNone(U.check(self.data, self.app, feed, now=1_000_000 + 3600))
        self.assertEqual(self.stats['requests'], n, 'no request an hour later')
        self.assertIsNotNone(U.check(self.data, self.app, feed, now=1_000_000 + U.CHECK_EVERY + 1))
        # nothing newer: the offer goes away
        self.assertIsNone(U.check(self.data, self.newtop + os.sep + 'app', feed, force=True, now=2_000_000))
        self.assertFalse(os.path.exists(os.path.join(self.data, 'update', U.OFFER)))

    def test_check_without_a_connection_is_quiet(self):
        self.assertIsNone(U.check(self.data, self.app, 'http://127.0.0.1:9/none.json', now=1_000_000))
        self.assertEqual(U.settings(self.data)['last_check'], 1_000_000, 'and it is not tried again at every start')

    def test_a_known_newer_release_is_shown_and_the_look_starts_when_due(self):
        spawned = []
        self.assertTrue(U.start_check(self.data, spawn=spawned.append, now=1_000_000))
        self.assertIsNone(U.pending(self.data, self.app), 'nothing known yet')
        U.check(self.data, self.app, self.feed(), now=1_000_000)
        self.assertFalse(U.start_check(self.data, spawn=spawned.append, now=1_000_100), 'looked a moment ago: not again')
        self.assertEqual(len(spawned), 1)
        view = U.offer_view(U.pending(self.data, self.app), U.here_now(self.app))
        self.assertEqual(view, {'version': '0.3.0', 'have': '0.2.2', 'notes': ['Faster updates.'],
                                'game_build': 'v200596', 'needs_quest': False})
        self.assertTrue(U.start_check(self.data, spawn=spawned.append, now=1_000_000 + U.CHECK_EVERY + 1))

    def test_the_offer_says_when_the_quest_is_needed(self):
        view = U.offer_view(dict(self.offer, game_build='v200700'), U.here_now(self.app))
        self.assertEqual((view['needs_quest'], view['game_build']), (True, 'v200700'))

    def test_switched_off_and_under_the_launcher_nothing_happens(self):
        U.write_json(os.path.join(self.data, 'update', U.OFFER), self.offer)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(U.main(['--data', self.data, '--app', self.app, 'off', '--no-pause']), U.EXIT_OK)
        self.assertIn('no longer looks', out.getvalue())
        spawned = []
        self.assertFalse(U.start_check(self.data, spawn=spawned.append, now=5_000_000))
        self.assertIsNone(U.pending(self.data, self.app))
        self.assertIsNone(U.check(self.data, self.app, self.feed(), now=5_000_000))
        with contextlib.redirect_stdout(io.StringIO()):
            U.main(['--data', self.data, '--app', self.app, 'on', '--no-pause'])
        with mock.patch.dict(os.environ, {'RECOMPLAUNCHER': '1'}):
            self.assertFalse(U.start_check(self.data, spawn=spawned.append, now=5_000_000))
        self.assertEqual(spawned, [])
        self.assertTrue(U.start_check(self.data, spawn=spawned.append, now=5_000_000))
        self.assertEqual(U.pending(self.data, self.app)['version'], '0.3.0')

    def test_nothing_by_itself_until_the_question_is_answered_yes(self):
        os.remove(os.path.join(self.data, 'update', U.SETTINGS))
        self.assertFalse(U.asked(self.data))
        U.write_json(os.path.join(self.data, 'update', U.OFFER), self.offer)
        spawned, n = [], self.stats['requests']
        self.assertFalse(U.start_check(self.data, spawn=spawned.append, now=5_000_000))
        self.assertEqual(spawned, [], 'no look at the release page')
        self.assertIsNone(U.check(self.data, self.app, self.feed(), now=5_000_000))
        self.assertIsNone(U.pending(self.data, self.app))
        self.assertEqual(self.stats['requests'], n, 'no request')
        self.assertFalse(U.asked(self.data), 'and opening the window does not answer it')
        U.save_settings(self.data, check=False)
        self.assertTrue(U.asked(self.data))
        self.assertFalse(U.start_check(self.data, spawn=spawned.append, now=5_000_000))
        # asking for it by hand works all the same
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(U.main(['--data', self.data, '--app', self.app, '--feed', self.feed(), '--yes', '--no-pause']),
                             U.EXIT_STAGED)

    def test_broken_files_never_stop_the_window(self):
        os.makedirs(os.path.join(self.data, 'update'), exist_ok=True)
        wr(os.path.join(self.data, 'update', U.OFFER), '{not json')
        wr(os.path.join(self.data, 'update', U.SETTINGS), '[1, 2]')
        self.assertFalse(U.start_check(self.data, spawn=lambda d: None, now=1_000_000))
        self.assertIsNone(U.pending(self.data, self.app))


class NotesTest(unittest.TestCase):
    def test_bullets_of_one_version(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, 'CHANGELOG.md')
            wr(p, (
                '# Changelog\n\n## 0.10.0, 2027-01-02\n\nFor game build v1.\n\n- First `thing`.\n- A long one that\n  goes on.\n\n'
                '## 0.1.0, 2026-12-09\n\n- Old.\n'))
            self.assertEqual(B.changelog_notes(p, '0.10.0'), ['First thing.', 'A long one that goes on.'])
            self.assertEqual(B.changelog_notes(p, '0.1.0'), ['Old.'])
            self.assertEqual(B.changelog_notes(p, '0.1'), [], '0.1 is not 0.1.0 or 0.10.0')
            self.assertEqual(B.changelog_notes(os.path.join(t, 'none.md'), '0.1.0'), [])


if __name__ == '__main__':
    unittest.main()
