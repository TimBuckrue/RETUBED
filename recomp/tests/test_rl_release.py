"""Tests of the RecompLauncher release pieces (recomp/release): the setup step's protocol (progress lines, wrong-input,
"Already built", exit codes) against a fake convert.py, the start wrapper's checks, and recomplauncher.json (against
RecompLauncher's schema when a copy is at hand, and against our own rules always). Synthetic input only.

    python -m unittest discover -s recomp/tests -v
RecompLauncher's schema: set RECOMPLAUNCHER_SCHEMA=<recomplauncher.schema.json> (downloaded from
https://recomplauncher.com/schema/recomplauncher.json); without it the schema test is skipped.
"""
import argparse
import io
import json
import os
import re
import sys
import tempfile
import textwrap
import time
import unittest
import unittest.mock
import zipfile

RECOMP = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
RELEASE = os.path.join(RECOMP, 'release')
sys.path.insert(0, RELEASE)
sys.path.insert(0, RECOMP)

import rl_build as RB  # noqa: E402
import rl_play as RP  # noqa: E402
import schema_check as SC  # noqa: E402

def put(path, data, mode='w'):
    with open(path, mode, **({} if 'b' in mode else {'encoding': 'utf-8'})) as f:
        f.write(data)


class Out:
    """json.dump(obj, Out(path)): a file that closes itself after the one write json.dump makes in pieces"""
    def __init__(self, path):
        self.f = open(path, 'w', encoding='utf-8')

    def write(self, s):
        self.f.write(s)

    def __del__(self):
        self.f.close()


PROGRESS = re.compile(r'^progress (\d\.\d{3}) (.+)$')

FAKE_CONVERT = textwrap.dedent(r'''
    import os, sys, time
    a = sys.argv[1:]
    work, out = a[a.index('--work') + 1], a[a.index('--out') + 1]
    def log(m): print(time.strftime('%H:%M:%S'), m, flush=True)
    def stage(s, body=None):
        log(s + ': running')
        if body: body()
        log(s + ': done in 0.1 s')
    if os.environ.get('FAKE_UPTODATE'):
        for s in ['verify', 'unpack', 'recover', 'sanitize', 'derive', 'patch', 'compile', 'ilpp', 'stubs', 'content', 'textures',
                  'assemble']:
            log(s + ': up to date')
    else:
        stage('verify'); stage('unpack')
        def recover():
            log('recover: Rewind Group'); log('recover:   1.0 s, peak 4.6 GB')
        stage('recover', recover); stage('sanitize'); stage('derive')
        def patch():
            os.makedirs(os.path.join(work, 'patch'), exist_ok=True)
            with open(os.path.join(work, 'patch', 'patch.log'), 'w') as f:
                for i in range(6):
                    f.write('== %03d_x.py\n' % i); f.flush(); time.sleep(0.15)
        stage('patch', patch)
        if os.environ.get('FAKE_FAIL'):
            log('compile: running'); print('Rewind was stopped: free memory fell below 1.5 GB.', file=sys.stderr); sys.exit(1)
        def comp():
            for i in range(3): log('compile: Asm%d    errors    0    1.0s' % i)
        stage('compile', comp); stage('ilpp'); stage('stubs')
        def content():
            with open(os.path.join(work, 'content.log'), 'w') as f:
                for i in (50, 100, 2815):
                    f.write('  %d/2815 entries, 1 file(s), 1s\n' % i); f.flush(); time.sleep(0.15)
        stage('content', content)
        def textures():
            for i in (0, 40, 100): log('textures: %d %%' % i)
        stage('textures', textures); stage('assemble')
    os.makedirs(out, exist_ok=True)
    for n in ('RETUBED.exe', 'recomp_assembly.json'):
        with open(os.path.join(out, n), 'w') as f: f.write('x')
''')


HOLDER = textwrap.dedent(r'''
    import sys
    sys.path.insert(0, sys.argv[1])
    import rl_build as RB
    lock = RB.SetupLock(sys.argv[2])
    print('held' if lock.acquire(0) and lock.held else 'busy', flush=True)
    sys.stdin.read()            # until the test closes stdin (a normal end) or kills this process
''')


class HeldLock:
    """another RETUBED that holds <data>\\setup.lock: a process of its own, as a build from a command line would be.
    end(): it ends normally; kill(): it is killed (taskkill /F, as Stop and the job object do)"""

    def __init__(self, data):
        import subprocess
        self.p = subprocess.Popen([sys.executable, '-c', HOLDER, RELEASE, data], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, encoding='utf-8')
        self.said = self.p.stdout.readline().strip()

    def end(self):
        if self.p.poll() is None:
            self.p.stdin.close()
            self.p.wait(timeout=30)
        self.p.stdout.close()

    def kill(self):
        RB.kill_tree(self.p)
        for f in (self.p.stdin, self.p.stdout):
            try:
                f.close()
            except OSError:
                pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.end()


def snapshot(folder):
    """every file and folder under folder with its size and time: what "nothing was changed" is checked against"""
    out = {}
    for dp, dns, fns in os.walk(folder):
        for n in dns + fns:
            p = os.path.join(dp, n)
            st = os.stat(p)
            out[os.path.relpath(p, folder)] = (os.path.isdir(p), st.st_size if not os.path.isdir(p) else 0, st.st_mtime_ns)
    return out


def run_args(**kw):
    d = dict(apk=None, data=None, install=None, datadir=None, fmod=None, atmoky=None, fetch_haptics=False,
             accept_oculus_license=False, haptics=None, jobs=None, verify_release=False, rebuild=False)
    d.update(kw)
    return argparse.Namespace(**d)


class FakeRelease(unittest.TestCase):
    """an install folder with release.json and an empty file list; small stand-in APK / content files"""

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        t = self.t = self._td.name
        self.install = os.path.join(t, 'install')
        self.data = os.path.join(self.install, 'recompdata')
        os.makedirs(self.install)
        json.dump({'version': '0.0.1', 'build_id': 'B1', 'vendor': 'bundled', 'files': 'RELEASE_FILES.tsv',
                   'layout': {'python': 'python', 'dotnet': 'dotnet', 'converter': 'converter',
                              'player': 'player/RETUBED', 'vendor': 'vendor'},
                   'tools': {'rewind': 'tools/rewind', 'roslyn': 'tools/roslyn', 'netstandard': ['tools/ns'],
                             'unity_packages': 'tools/up'}},
                  Out(os.path.join(self.install, 'release.json')))
        put(os.path.join(self.install, 'RELEASE_FILES.tsv'), 'path\tsize\tsha256\n', 'w')
        self.apk = os.path.join(t, 'game.apk')
        with zipfile.ZipFile(self.apk, 'w') as z:
            z.writestr('AndroidManifest.xml', b'x')
        self.hdog = os.path.join(t, 'footlong.base.hdog')
        put(self.hdog, b'HDOG\x00' + b'\x00' * 64, 'wb')
        self.fake = os.path.join(t, 'fake_convert.py')
        put(self.fake, FAKE_CONVERT, 'w')

    def tearDown(self):
        self._td.cleanup()

    def build(self, out, **kw):
        a = run_args(apk=self.apk, data=self.hdog, install=self.install, datadir=self.data, **kw)
        p = RB.Protocol(out=out)
        b = RB.Build(a, p)
        b.log_path = os.path.join(self.t, 'build.log')
        b.convert_program = [sys.executable, self.fake]
        b.poll_seconds = 0.05

        def inputs(stamp):
            prev = (stamp or {}).get('inputs', {})
            h1, i1 = RB.known_hash(self.apk, prev.get('apk'))
            h2, i2 = RB.known_hash(self.hdog, prev.get('data'))
            return {'apk': dict(i1, sha256=h1.upper()), 'data': dict(i2, sha256=h2)}
        b.check_inputs = inputs
        b.check_space = lambda: None
        vendor = os.path.join(self.data, 'build', 'vendor')

        def fake_vendor():
            os.makedirs(vendor, exist_ok=True)
            return vendor
        b.vendor = fake_vendor

        def finish(_inputs):
            os.makedirs(os.path.join(b.game, 'source'), exist_ok=True)
            put(os.path.join(b.game, 'source', 'com.rustltd.h3vr2.apk'), 'x', 'w')
        b.finish = finish
        return b, p

    def lines(self, out):
        return [ln for ln in out.getvalue().splitlines() if ln]


class ProtocolTests(FakeRelease):
    def test_full_build_progress_is_monotonic_and_ends_ready(self):
        out = io.StringIO()
        b, p = self.build(out)
        b.run()
        p.close()
        # the note about this machine's memory (check_memory) depends on what else runs here
        lines = [ln for ln in self.lines(out) if not ln.startswith(('Note: ', 'Warning: '))]
        fr = [float(PROGRESS.match(ln).group(1)) for ln in lines if PROGRESS.match(ln)]
        self.assertTrue(all(PROGRESS.match(ln) for ln in lines), [ln for ln in lines if not PROGRESS.match(ln)])
        self.assertEqual(fr, sorted(fr), 'progress never goes backwards')
        self.assertEqual(lines[-1], 'progress 1.000 Ready to play')
        texts = '\n'.join(lines)
        self.assertNotIn('parts done', texts, 'one Rewind run: nothing to count')
        for t in ('Recovering the game code (done)', 'Repairing the code (6 of',
                  'Compiling the game (3 of 24 assemblies)', "Converting the game's content (2815 of 2815 bundles)",
                  'Building the texture quality options (40 %)', 'Putting the game folder together'):
            self.assertIn(t, texts)
        # the share of each stage follows the measured timings
        sm = RB.StageMap()
        secs = dict(RB.STAGE_SECONDS)
        total = RB.PRE_SECONDS + sum(secs.values()) + RB.POST_SECONDS
        self.assertAlmostEqual(sm.span['recover'], secs['recover'] / total, places=6)
        self.assertAlmostEqual(sm.start['patch'] + sm.span['patch'], sm.start['compile'], places=6)
        self.assertTrue(sm.span['patch'] > sm.span['recover'] > sm.span['compile'])
        self.assertTrue(os.path.isfile(os.path.join(b.game, RB.STAMP)))
        self.assertFalse(os.path.exists(os.path.join(b.build, 'rl_build.lock')))

    def test_second_run_is_already_built(self):
        b, p = self.build(io.StringIO())
        b.run()
        p.close()
        out = io.StringIO()
        b2, p2 = self.build(out)
        b2.convert_program = [sys.executable, '-c', 'raise SystemExit("must not run")']
        b2.run()
        p2.close()
        self.assertEqual(self.lines(out), ['progress 1.000 Already built'])

    def test_new_release_or_changed_input_builds_again(self):
        b, p = self.build(io.StringIO())
        b.run()
        p.close()
        rel = json.load(open(os.path.join(self.install, 'release.json')))
        rel['build_id'] = 'B2'
        json.dump(rel, Out(os.path.join(self.install, 'release.json')))
        out = io.StringIO()
        b2, p2 = self.build(out)
        os.environ['FAKE_UPTODATE'] = '1'
        try:
            b2.run()
        finally:
            del os.environ['FAKE_UPTODATE']
        p2.close()
        lines = self.lines(out)
        self.assertTrue(any(ln.endswith("Converting the game's content (already done)") for ln in lines), lines)
        self.assertEqual(lines[-1], 'progress 1.000 Ready to play')

    def test_failure_maps_to_exit_code_and_reason_last(self):
        out = io.StringIO()
        b, p = self.build(out)
        os.environ['FAKE_FAIL'] = '1'
        try:
            with self.assertRaises(RB.Stop) as cm:
                b.run()
        finally:
            del os.environ['FAKE_FAIL']
        p.close()
        self.assertEqual(cm.exception.code, RB.EXIT['memory'])
        self.assertIn('out of memory', cm.exception.lines[0])
        self.assertFalse(os.path.exists(os.path.join(b.game, RB.STAMP)), 'a cut-short build never looks finished')

    def test_heartbeat_repeats_the_line(self):
        now = [1000.0]
        out = io.StringIO()
        p = RB.Protocol(out=out, heartbeat=25, clock=lambda: now[0])
        p.progress(0.3, 'Recovering the game code', new_stage=True)
        now[0] += 10
        p.tick()
        self.assertEqual(len(self.lines(out)), 1)
        now[0] += 120
        p.tick()
        self.assertEqual(self.lines(out)[-1], 'progress 0.300 Recovering the game code (still working, 2 min)')
        now[0] += 60
        p.tick()
        self.assertEqual(self.lines(out)[-1], 'progress 0.300 Recovering the game code (still working, 3 min)',
                         'each repeat is the stage line with one note, not the last repeat with another')
        p.progress(0.2, 'x')
        self.assertTrue(self.lines(out)[-1].startswith('progress 0.300 '), 'never backwards')

    def test_wrong_input_lines(self):
        out = io.StringIO()
        rc = RB.main(['--apk=' + os.path.join(self.t, 'missing.apk'), '--data=' + self.hdog, '--install', self.install,
                      '--datadir', self.data], out=out)
        self.assertEqual(rc, RB.EXIT['wrong_input'])
        self.assertTrue(self.lines(out)[-1].startswith('wrong-input game '))
        out = io.StringIO()
        rc = RB.main(['--apk=' + self.apk, '--data=' + self.hdog, '--install', self.install, '--datadir', self.data],
                     out=out)
        self.assertEqual(rc, RB.EXIT['wrong_input'])
        self.assertRegex(self.lines(out)[-1], r'^wrong-input game This APK is another build .* v200599')
        out = io.StringIO()
        rc = RB.main(['--apk=' + self.apk, '--install', self.install, '--datadir', self.data], out=out)
        self.assertEqual(rc, RB.EXIT['args'])

    def test_incomplete_release(self):
        put(os.path.join(self.install, 'RELEASE_FILES.tsv'), 'python/python.exe\t10\tab\n', 'a')
        out = io.StringIO()
        rc = RB.main(['--apk=' + self.apk, '--data=' + self.hdog, '--install', self.install, '--datadir', self.data],
                     out=out)
        self.assertEqual(rc, RB.EXIT['release'])

    def test_path_too_long_message(self):
        a = run_args(apk=self.apk, data=self.hdog, install=self.install, datadir='C:' + os.sep + 'x' * 200)
        b = RB.Build(a, RB.Protocol(out=io.StringIO()))
        old = RB.long_paths_enabled
        RB.long_paths_enabled = lambda: False
        try:
            with self.assertRaises(RB.Stop) as cm:
                b.check_path()
        finally:
            RB.long_paths_enabled = old
        self.assertEqual(cm.exception.code, RB.EXIT['path'])
        self.assertIn('The filename or extension is too long', cm.exception.lines[0])


class LockTests(FakeRelease):
    """one build at a time per data folder (RB.SetupLock, <data>\\setup.lock)"""

    def main(self, out):
        return RB.main(['--apk=' + self.apk, '--data=' + self.hdog, '--install', self.install, '--datadir', self.data],
                       out=out)

    def test_a_second_build_is_refused_and_changes_nothing(self):
        # what a first build has written so far (the one that lost its work files to a second build, 0.2.14)
        put_runs = os.path.join(self.data, 'cache', 'work', 'recover', 'runs', 'g00', 'src', 'x.cs')
        os.makedirs(os.path.dirname(put_runs))
        put(put_runs, 'class X {}')
        with HeldLock(self.data) as first:
            self.assertEqual(first.said, 'held')
            before = snapshot(self.data)
            out = io.StringIO()
            t0 = time.time()
            self.assertEqual(self.main(out), RB.EXIT['busy'])
            self.assertLess(time.time() - t0, RB.LOCK_WAIT + 5, 'it ends at once, it does not wait for the first')
            self.assertEqual(self.lines(out), [RB.BUSY_LINE])
            self.assertEqual(snapshot(self.data), before, 'not a file changed, not even a log')
            self.assertTrue(RB.setup_busy(self.data, wait=0))
        self.assertEqual(snapshot(self.data), before)

    def test_the_lock_is_free_after_a_normal_end_and_after_a_kill(self):
        first = HeldLock(self.data)
        self.assertEqual(first.said, 'held')
        first.end()
        self.assertFalse(RB.setup_busy(self.data))
        # a build that ends (here at once: the stand-in APK is not the game) lets go of it too
        self.assertEqual(self.main(io.StringIO()), RB.EXIT['wrong_input'])
        self.assertFalse(RB.setup_busy(self.data))
        killed = HeldLock(self.data)
        self.assertEqual(killed.said, 'held')
        self.assertTrue(RB.setup_busy(self.data, wait=0))
        killed.kill()                            # no finally of its own runs: Windows lets go of the lock
        self.assertFalse(RB.setup_busy(self.data))
        lock = RB.SetupLock(self.data)
        self.assertTrue(lock.acquire(0) and lock.held)
        lock.release()
        self.assertTrue(os.path.isfile(os.path.join(self.data, RB.LOCK)), 'the file stays, empty')
        self.assertEqual(os.path.getsize(os.path.join(self.data, RB.LOCK)), 0)

    def test_looking_never_creates_the_file(self):
        self.assertFalse(RB.setup_busy(self.data))
        self.assertFalse(os.path.exists(self.data))

    def test_play_is_refused_while_a_build_holds_the_folder(self):
        game = os.path.join(self.data, 'game')
        os.makedirs(game)
        put(os.path.join(game, RP.STAMP), '{}', 'w')
        json.dump({}, Out(os.path.join(game, 'recomp_player.json')))
        old = RP.openxr_runtime
        RP.openxr_runtime = lambda: None
        try:
            with HeldLock(self.data):
                before = snapshot(self.data)
                err = io.StringIO()
                with unittest.mock.patch('sys.stderr', err):
                    self.assertEqual(RP.main(['--game', game]), RP.EXIT_BUSY)
                self.assertEqual(err.getvalue().strip(), RP.BUSY)
                self.assertEqual(snapshot(self.data), before, 'no play log either')
            self.assertEqual(RP.main(['--game', game]), RP.EXIT_NO_RUNTIME, 'free again: the usual checks')
            # the build's own key check runs while the build holds the lock
            with HeldLock(self.data), unittest.mock.patch.object(RP, 'key_check', lambda g: 0):
                self.assertEqual(RP.main(['--game', game, '--key-check']), 0)
        finally:
            RP.openxr_runtime = old
            if RP._log:
                RP._log.close()
                RP._log = None

    def test_the_lock_file_is_not_counted_as_a_file_of_the_release(self):
        # the data folder inside the install folder (as here) with the lock held: the release check counts only its list
        tool = os.path.join(self.install, 'tools', 'a.dll')
        os.makedirs(os.path.dirname(tool))
        put(tool, 'dll')
        put(os.path.join(self.install, 'RELEASE_FILES.tsv'), 'path\tsize\tsha256\ntools/a.dll\t3\tab\n', 'w')
        with HeldLock(self.data):
            out = io.StringIO()
            b, p = self.build(out, verify_release=False)
            p.log = io.StringIO()
            b.check_release()
            self.assertIn('1 files present', p.log.getvalue())


class StageMapTests(unittest.TestCase):
    def test_lines_outside_the_format_are_ignored(self):
        sm = RB.StageMap(groups=10)     # a supported.json with several Rewind groups
        self.assertFalse(sm.feed('recover: machine 95 GB'))
        self.assertFalse(sm.feed('12:00:00 nostage: running'))
        self.assertTrue(sm.feed('12:00:00 recover: running'))
        self.assertAlmostEqual(sm.fraction(), sm.start['recover'])
        # several Rewind runs start at once; the count shown is of the runs that have finished
        self.assertTrue(sm.feed('12:00:01 recover: Rewind A, B'))
        self.assertFalse(sm.feed('12:00:01 recover: Rewind C'))
        self.assertAlmostEqual(sm.fraction(), sm.start['recover'])
        self.assertEqual(sm.text(), 'Recovering the game code (0 of 10 parts done)')
        self.assertTrue(sm.feed('12:00:40 recover:   35.6 s, peak 4.45 GB  [C]'))
        self.assertAlmostEqual(sm.fraction(), sm.start['recover'] + sm.span['recover'] * 0.1)
        self.assertEqual(sm.text(), 'Recovering the game code (1 of 10 parts done)')
        # the content conversion starting beside the code stages does not move the shown stage
        self.assertFalse(sm.feed('12:00:41 content: started beside the code stages'))
        self.assertEqual(sm.stage, 'recover')
        # one group (supported.json since 0.2.1): the stage line alone
        one = RB.StageMap()
        one.feed('12:00:00 recover: running')
        one.feed('12:00:01 recover: Rewind A, B')
        self.assertEqual(one.text(), 'Recovering the game code')
        one.feed('12:01:20 recover:   79.0 s, peak 4.93 GB  [A, B]')
        self.assertEqual(one.text(), 'Recovering the game code')

    def test_content_and_patch_files(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, 'content.log')
            put(p, '[bundles] running ...\n  50/2815 entries, 1 file(s), 21s\n  100/2815 entries, 1 file(s)\n', 'w')
            self.assertEqual(RB.content_entries(p), (100, 2815))
            q = os.path.join(t, 'patch.log')
            put(q, '== 001_a.py\nout\n== 002_b.py\n', 'w')
            self.assertEqual(RB.count_patch_lines(q), 2)
        self.assertIsNone(RB.content_entries(os.path.join(t, 'gone')))


class PlayTests(unittest.TestCase):
    def test_player_json_gets_this_folders_paths(self):
        with tempfile.TemporaryDirectory() as t:
            game = os.path.join(t, 'moved', 'game')
            os.makedirs(game)
            old = os.path.join(t, 'old-place')   # where the folder was before the launcher moved it
            json.dump({'exe': 'RETUBED.exe', 'content': 'Content', 'apk': os.path.join(old, 'x.apk'),
                       'container': os.path.join(old, 'y'), 'kit_tools': os.path.join(old, 'tools'), 'env': {}},
                      Out(os.path.join(game, 'recomp_player.json')))
            self.assertTrue(RP.fix_player_json(game, os.path.join(t, 'conv')))
            cfg = json.load(open(os.path.join(game, 'recomp_player.json')))
            self.assertEqual(cfg['apk'], os.path.join(game, 'source', 'com.rustltd.h3vr2.apk'))
            self.assertEqual(cfg['container'], os.path.join(game, 'Content', 'footlong.base.1.hdog'))
            self.assertEqual(cfg['content'], 'Content')
            self.assertFalse(RP.fix_player_json(game, os.path.join(t, 'conv')), 'second time: unchanged')

    def test_not_built_and_no_runtime_codes(self):
        with tempfile.TemporaryDirectory() as t:
            game = os.path.join(t, 'game')
            os.makedirs(game)
            self.assertEqual(RP.main(['--game', game]), RP.EXIT_NOT_BUILT)
            put(os.path.join(game, RP.STAMP), '{}', 'w')
            json.dump({}, Out(os.path.join(game, 'recomp_player.json')))
            old = RP.openxr_runtime
            RP.openxr_runtime = lambda: None
            try:
                self.assertEqual(RP.main(['--game', game]), RP.EXIT_NO_RUNTIME)
            finally:
                RP.openxr_runtime = old
            if RP._log:
                RP._log.close()
                RP._log = None


# --------------------------------------------------------------------------------------------- recomplauncher.json
def manifest():
    return json.load(open(os.path.join(RELEASE, 'recomplauncher.json'), encoding='utf-8'))


def supplied_manifest():
    import build_release
    return build_release.manifest(argparse.Namespace(repo='someone/RETUBED', vendor='supplied'))


class ManifestTests(unittest.TestCase):
    def test_against_recomplaunchers_schema(self):
        path = os.environ.get('RECOMPLAUNCHER_SCHEMA') or os.path.join(RECOMP, '..', '_analysis', 'work', 'rl',
                                                                         'reference', 'docs_recomplauncher.schema.json')
        if not os.path.isfile(path):
            self.skipTest('no copy of recomplauncher.schema.json (set RECOMPLAUNCHER_SCHEMA)')
        schema = json.load(open(path, encoding='utf-8'))
        self.assertEqual(SC.validate(schema, manifest()), [])
        self.assertEqual(SC.validate(schema, supplied_manifest()), [])
        bad = manifest()
        bad['inputs'][0]['role'] = 'runtime'     # runtime only with shared nvidia.dlss
        self.assertTrue(SC.validate(schema, bad))
        bad = manifest()
        bad['inputs'][1]['role'] = 'other'       # other: no sha256
        self.assertTrue(SC.validate(schema, bad))
        bad = manifest()
        bad['unknown'] = 1
        self.assertTrue(SC.validate(schema, bad))

    def test_own_rules(self):
        for m in (manifest(), supplied_manifest()):
            ids = [i['id'] for i in m['inputs']]
            self.assertEqual(len(ids), len(set(ids)))
            text = json.dumps({k: m[k] for k in ('prepare', 'start', 'folders', 'saves', 'config')})
            # the game writes under {data}/userdata when RECOMPLAUNCHER_DATA is set (port/REPAIRS.md #550)
            for p in m['saves'] + [f['path'] for c in m['config'] for f in c['file']] + [f['path'] for f in m['folders']['saves']]:
                self.assertTrue(p.startswith('{data}/userdata'), p)
            for ref in re.findall(r'\{input:([^}]+)\}', text):
                self.assertIn(ref, ids)
            for p in re.findall(r'"(\{[a-z]+\}[^"]*)"', text):
                self.assertTrue(p.startswith(('{install}', '{data}', '{input:')), p)
                self.assertNotIn('..', p)
            for prog in m['prepare']['program'] + m['start']['program']:
                self.assertFalse(os.path.isabs(prog) or '..' in prog or '{' in prog)
            for arg in m['prepare']['args']:   # an optional input's flag and value must be one argument
                if '{input:' in arg:
                    self.assertTrue(arg.startswith('--') and '=' in arg, arg)
        m = manifest()
        self.assertEqual({RB.INPUT_APK, RB.INPUT_DATA}, {i['id'] for i in m['inputs']})
        sup = json.load(open(os.path.join(RECOMP, 'supported.json')))['game']
        apk = next(i for i in m['inputs'] if i['id'] == RB.INPUT_APK)
        self.assertEqual(apk['sha256'].upper(), sup['apk_sha256'].upper())
        self.assertEqual(apk['dumps'][0]['size'], sup['apk_size'])
        data = next(i for i in m['inputs'] if i['id'] == RB.INPUT_DATA)
        self.assertEqual(data['sha256'].lower(), RB.supported_container_sha256().lower())
        codes = {int(k) for k in m['exit_codes']}
        self.assertTrue(set(RB.EXIT.values()) <= codes)
        self.assertTrue({RP.EXIT_NOT_BUILT, RP.EXIT_NO_RUNTIME, RP.EXIT_BUSY} <= codes)
        self.assertEqual(RP.EXIT_BUSY, RB.EXIT['busy'])
        done = {os.path.basename(d) for d in m['prepare']['done']}
        self.assertTrue(done <= {'RETUBED.exe', RB.STAMP})
        self.assertNotIn('repo', m, 'repo is added at release time (build_release.py --repo)')

    def test_validator_basics(self):
        s = {'type': 'object', 'required': ['a'], 'additionalProperties': False,
             'properties': {'a': {'$ref': '#/definitions/x'}, 'b': {'type': 'string'}},
             'definitions': {'x': {'type': 'integer', 'minimum': 1}},
             'if': {'required': ['b']}, 'then': {'properties': {'a': {'const': 2}}}}
        self.assertEqual(SC.validate(s, {'a': 1}), [])
        self.assertTrue(SC.validate(s, {'a': 0}))
        self.assertTrue(SC.validate(s, {'a': 1, 'b': 'x'}))
        self.assertEqual(SC.validate(s, {'a': 2, 'b': 'x'}), [])
        self.assertTrue(SC.validate(s, {'a': 1, 'c': 1}))
        self.assertTrue(SC.validate(s, {'a': True}))


# --------------------------------------------------------------------------------------------- the release layout
class LayoutTests(unittest.TestCase):
    """build_release.py's layout pieces without the big caches: RETUBED.exe, README.txt and app/ at the top"""

    def setUp(self):
        import build_release
        self.BR = build_release
        self._td = tempfile.TemporaryDirectory()
        self.top = os.path.join(self._td.name, 'RETUBED-v0.0.1-Windows-x64')
        self.app = os.path.join(self.top, 'app')
        for rel in ('release.json', 'RELEASE_FILES.tsv', 'RETUBED-headset.cmd', 'LICENSE', 'NOTICE.md',
                    'converter/recomp/release/rl_build.py', 'converter/recomp/release/first_run.py', 'converter/recomp/release/gui.py', 'converter/recomp/release/update.py',
                    'converter/recomp/headset.py', 'python/python.exe', 'THIRD_PARTY/FILES.tsv'):
            os.makedirs(os.path.dirname(os.path.join(self.app, *rel.split('/'))), exist_ok=True)
            put(os.path.join(self.app, *rel.split('/')), 'x')
        put(os.path.join(self.top, 'RETUBED.exe'), 'MZ')
        put(os.path.join(self.top, 'README.txt'), 'x')

    def tearDown(self):
        self._td.cleanup()

    def args(self, root=False):
        return argparse.Namespace(repo='someone/RETUBED', vendor='bundled', launcher_manifest_at_root=root)

    def test_manifest_in_app_and_optionally_at_the_top(self):
        self.BR.write_manifests(self.top, self.args())
        self.assertTrue(os.path.isfile(os.path.join(self.app, 'recomplauncher.json')))
        self.assertFalse(os.path.exists(os.path.join(self.top, 'recomplauncher.json')))
        self.assertEqual(self.BR.layout_check(self.top), [])
        m = self.BR.write_manifests(self.top, self.args(root=True))
        a = json.load(open(os.path.join(self.app, 'recomplauncher.json'), encoding='utf-8'))
        r = json.load(open(os.path.join(self.top, 'recomplauncher.json'), encoding='utf-8'))
        self.assertEqual(a, r)
        self.assertEqual(r, m)
        # the top copy works where RecompLauncher reads it: its program is the RETUBED.exe next to it
        for prog in r['prepare']['program'] + r['start']['program']:
            self.assertTrue(os.path.isfile(os.path.join(self.top, prog)), prog)
        self.assertEqual(self.BR.layout_check(self.top), [])
        path = os.environ.get('RECOMPLAUNCHER_SCHEMA') or os.path.join(RECOMP, '..', '_analysis', 'work', 'rl',
                                                                         'reference', 'docs_recomplauncher.schema.json')
        if os.path.isfile(path):
            self.assertEqual(SC.validate(json.load(open(path, encoding='utf-8')), r), [])

    def test_layout_check_and_zip_names(self):
        self.assertEqual(self.BR.layout_check(self.top), ['app/recomplauncher.json is missing'])
        self.BR.write_manifests(self.top, self.args())
        put(os.path.join(self.top, 'LICENSE'), 'x')
        self.assertTrue(any('more than RETUBED.exe' in p for p in self.BR.layout_check(self.top)))
        os.remove(os.path.join(self.top, 'LICENSE'))
        names = self.BR.zip_names(self.top)
        self.assertEqual({n.split('/')[0] for n in names}, {'RETUBED.exe', 'README.txt', 'app'})
        put(os.path.join(self.top, 'RETUBED Saves.exe'), 'MZ')       # the separate save manager of earlier releases
        self.assertTrue(any('more than RETUBED.exe' in p for p in self.BR.layout_check(self.top)))
        os.remove(os.path.join(self.top, 'RETUBED Saves.exe'))
        self.assertEqual(names[-2:], ['app/RELEASE_FILES.tsv', 'app/release.json'])
        self.assertIn('app/converter/recomp/release/first_run.py', names)
        rows = self.BR.file_table(self.app)
        self.assertNotIn('RELEASE_FILES.tsv', [r[0] for r in rows])
        self.assertIn('python/python.exe', [r[0] for r in rows])     # RELEASE_FILES.tsv: relative to app/ (--install)

    def test_components(self):
        self.assertEqual(self.BR.component_of('app/python/Lib/site-packages/x.py'), 'python-packages')
        self.assertEqual(self.BR.component_of('app/tools/rewind/current/x.dll'), 'rewind')
        self.assertEqual(self.BR.component_of('app/vendor/fmodstudio.dll'), 'vendor')
        self.assertEqual(self.BR.component_of('RETUBED.exe'), 'RETUBED (own files)')
        self.assertTrue(self.BR.component_of('app/converter/recomp/headset.py').startswith('RETUBED'))

    def test_readme_for_a_novice(self):
        t = self.BR.readme_lines('0.1.0')
        text = '\n'.join(t)
        self.assertTrue(15 <= len([x for x in t if x.strip()]) <= 25, len(t))
        self.assertTrue(all(len(x) <= 120 for x in t))
        for need in ('RETUBED.exe', 'v200599', 'USB', self.BR.EXAMPLE_FOLDER, self.BR.PROJECT_PAGE, 'app folder', '15 GB',
                     'LocalLow'):
            self.assertIn(need, text)
        for never in ('RecompLauncher', '\u2014', '--prepare', 'python', 'converter', 'adb'):
            self.assertNotIn(never, text)


if __name__ == '__main__':
    unittest.main()
