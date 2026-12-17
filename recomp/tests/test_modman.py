"""The mod manager (recomp/release/modman.py) and its gui.py commands: BepInEx plugins and Quest mods in one list.

The Quest importer (recomp/h3mod.py) is a stand-in here (FakeImporter, its fixed interface); the BepInEx plugins are
small .NET assemblies made by modman_fixtures.py. Everything happens in a scratch data folder.
"""
import glob
import json
import os
import shutil
import stat
import subprocess
import sys
import unittest
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'release')))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..')))
import gui as G  # noqa: E402
import headset as H  # noqa: E402
import modman as MM  # noqa: E402
from modman import T  # noqa: E402  (the player's sentences: the tests compare with the table, not with copies)
import mods as M  # noqa: E402
import modman_fixtures as F  # noqa: E402
import test_first_run as TF  # noqa: E402
import test_gui as TG  # noqa: E402
import test_headset as TH  # noqa: E402
import test_mods as TM  # noqa: E402  (stand_in, fake_game; the game start through rl_play.py)

ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))


def h3mod(path, mid, name=None, version=2, **more):
    """a Quest mod as the stand-in importer reads it: a zip with mod.json"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    doc = dict({'format': 2, 'id': mid, 'name': name or mid, 'version': version, 'description': f'{mid} does things.',
                'author': 'Modder'}, **more)
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('mod.json', json.dumps(doc))
    return path


class FakeImporter:
    """recomp/h3mod.py's interface: inspect, check, compile. mod.json may hold, for these tests: "options" [{"id", "name",
    "description"?, "available"?}], "unfit_options" [ids] (check: not on this build), "warn" (a compile warning),
    "sets" (a field it sets: two mods setting one field conflict, the later wins), "broken", "fits": false"""
    VERSION = '1.0'

    def __init__(self):
        self.compiles = []          # the paths of each compile, in order
        self.chosen = []            # {path: [option ids]} of each compile

    @staticmethod
    def spec(m):
        """a compile() item, in the forms recomp/h3mod.py takes"""
        if isinstance(m, dict):
            return m['path'], list(m.get('options') or [])
        if isinstance(m, (tuple, list)):
            return m[0], list(m[1])
        p, _, opts = str(m).partition('::')
        return p, [x for x in opts.split(',') if x]

    @staticmethod
    def doc(path):
        with zipfile.ZipFile(path) as z:
            return json.loads(z.read('mod.json'))

    def inspect(self, path):
        if path.lower().endswith('.hdog'):
            with open(path, 'rb') as f:
                ok = f.read(5) == b'HDOG\0'
            stem = os.path.splitext(os.path.basename(path))[0]
            return {'kind': 'hdog' if ok else 'unknown', 'id': stem, 'name': stem, 'version': None, 'author': '',
                    'description': '', 'format': 'hdog', 'game_build': None, 'ok': ok,
                    'problems': [] if ok else ['It is not a content module.']}
        try:
            d = self.doc(path)
        except (zipfile.BadZipFile, KeyError, ValueError, OSError):
            return {'kind': 'unknown', 'id': None, 'name': None, 'version': None, 'author': None, 'description': None,
                    'format': None, 'game_build': None, 'ok': False, 'problems': ['It is not an .h3mod file.']}
        if d.get('sideloader'):
            return {'kind': 'h3vr1-sideloader', 'id': d.get('id'), 'name': d.get('name'), 'version': None,
                    'author': '', 'description': '', 'format': 'sideloader', 'game_build': None, 'ok': False,
                    'problems': ['It is a mod for the first game.']}
        opts = [{'id': o['id'], 'name': o.get('name') or o['id'], 'description': o.get('description'), 'kind': 'toggle',
                 'group': None, 'default': False, 'file_default': bool(o.get('default')),
                 'available': o.get('available', True), 'reason': o.get('reason')} for o in d.get('options') or []]
        return {'kind': 'h3mod', 'id': d['id'], 'name': d.get('name'), 'version': str(d.get('version')),
                'author': d.get('author'), 'description': d.get('description'), 'format': d.get('format'),
                'game_build': None, 'ok': True, 'problems': [], 'options': opts}

    def check(self, path, content_dir):
        if path.lower().endswith('.hdog'):
            return {'ok': True, 'problems': []}
        d = self.doc(path)
        opts = [{'id': o['id'], 'ok': True, 'fits': o['id'] not in (d.get('unfit_options') or []),
                 'problems': ['That item is not in this game build.'] if o['id'] in (d.get('unfit_options') or []) else []}
                for o in d.get('options') or []]
        if d.get('fits') is False:
            return {'ok': False, 'problems': ['Made for another game version (20261203O).'], 'options': opts}
        return {'ok': True, 'problems': [], 'options': opts}

    def compile(self, content_dir, mods, out_dir, progress=None):
        specs = [self.spec(m) for m in mods]
        self.compiles.append([p for p, _ in specs])
        self.chosen.append({p: o for p, o in specs})
        out, per, fields, conflicts = [], {}, {}, []
        for i, (p, opts) in enumerate(specs):
            if progress:
                progress(f'Compiling {os.path.basename(p)}', i / max(1, len(specs)))
            d = {} if p.lower().endswith('.hdog') else self.doc(p)
            if d.get('broken'):
                per[p] = {'ok': False, 'problems': ['It could not be compiled.'], 'warnings': []}
                continue
            name = 'mod_' + os.path.splitext(os.path.basename(p))[0] + '.hdog'
            with open(os.path.join(out_dir, name), 'wb') as f:
                f.write(b'HDOG\0module of ' + os.path.basename(p).encode() + ','.join(opts).encode())
            out.append(name)
            per[p] = {'ok': True, 'problems': [], 'warnings': [d['warn']] if d.get('warn') else [], 'options': opts,
                      'options_applied': opts}
            if d.get('sets'):
                if d['sets'] in fields:
                    a = fields[d['sets']]
                    conflicts.append({'kind': 'field', 'first': a, 'second': p, 'winner': p, 'class': 'X',
                                      'field': d['sets'], 'objects': ['Thing'], 'count': 1,
                                      'text': f'{d["id"]} and {self.doc(a)["id"]} both set {d["sets"]}: {d["id"]} wins.'})
                fields[d['sets']] = p
            if d.get('shared'):
                conflicts.append({'kind': 'shared', 'first': p, 'second': p, 'winner': p, 'text': 'shared folder'})
        return {'modules': out, 'per_mod': per, 'ok': all(v['ok'] for v in per.values()), 'conflicts': conflicts}


class PlacingImporter(FakeImporter):
    """the importer as recomp/h3mod.py has grown: compile() takes cache_dir, and place() / unplace() put the modules
    into the game (place refuses modules made from other content: refuse counts how many more times it does)"""
    def __init__(self):
        super().__init__()
        self.refuse, self.caches, self.placings, self.unplacings = 0, [], 0, 0

    def compile(self, content_dir, mods, out_dir, progress=None, force=False, cache_dir=None):
        self.caches.append(cache_dir)
        res = super().compile(content_dir, mods, out_dir, progress)
        with open(os.path.join(out_dir, 'record.json'), 'w') as f:
            json.dump(res['modules'], f)
        return res

    def place(self, out_dir, game_content_dir):
        self.placings += 1
        if self.refuse:
            self.refuse -= 1
            return {'ok': False, 'placed': [], 'removed': self.unplace(game_content_dir),
                    'problems': ['The Quest mods were compiled for other game content: compile them again.']}
        with open(os.path.join(out_dir, 'record.json')) as f:
            names = json.load(f)
        for n in names:
            shutil.copyfile(os.path.join(out_dir, n), os.path.join(game_content_dir, n))
        return {'ok': True, 'placed': names, 'removed': [], 'problems': []}

    def unplace(self, game_content_dir, rec=None):
        self.unplacings += 1
        gone = [f for f in os.listdir(game_content_dir) if f.startswith('mod_')]
        for f in gone:
            os.remove(os.path.join(game_content_dir, f))
        return gone


class ModmanTest(TF.FirstRunTest):
    def setUp(self):
        super().setUp()
        p = mock.patch.dict(os.environ, {'RETUBED_VENTURE_ROOT': os.path.join(self.tmp, 'no Venture here')})
        p.start()
        self.addCleanup(p.stop)
        os.environ.pop(M.SOURCE_ENV, None)
        self.zip = os.path.join(self.tmp, 'mirror', 'BepInEx_stand_in.zip')
        p = mock.patch.dict(M.PIN, TM.stand_in(self.zip))
        p.start()
        self.addCleanup(p.stop)
        self.imp = FakeImporter()
        p = mock.patch.object(MM, 'importer', lambda: self.imp)
        p.start()
        self.addCleanup(p.stop)
        self.mods = os.path.join(self.data, 'mods')
        self.bep = os.path.join(self.mods, 'BepInEx')
        self.game = os.path.join(self.data, 'game')
        self.files = os.path.join(self.tmp, 'downloads')

    run_cmd = TG.GuiTest.run_cmd
    play = TM.ModsTest.play
    today_cmd = TM.ModsTest.today

    def on(self):
        r = self.run_cmd('mods', 'on', '--source', self.zip)
        self.assertTrue(r['ok'], self.events)
        return r

    def put(self, name, blob):
        p = os.path.join(self.files, name)
        TH.put(p, blob)
        return p

    def zipped(self, name, files):
        p = os.path.join(self.files, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with zipfile.ZipFile(p, 'w') as z:
            for n, b in files.items():
                z.writestr(n, b)
        return p

    def rows(self):
        return {r['id']: r for r in MM.list_mods(self.data)}

    def install(self, *paths, ok=True):
        r = self.run_cmd('mods', 'install', *paths)
        self.assertEqual(r['ok'], ok, self.events)
        return r

    def everything(self):
        """every file under the scratch folder but the downloads: nothing may land outside the mods folder"""
        out = []
        for dp, _, fns in os.walk(self.tmp):
            out += [os.path.join(dp, f) for f in fns]
        return [f for f in out if not f.startswith(self.files) and not f.startswith(os.path.join(self.tmp, 'mirror'))]


# ------------------------------------------------------------------------------------------------- reading plugins
class ReadTest(ModmanTest):
    def test_the_plugin_attributes_are_read_from_the_metadata(self):
        i = MM.read_dll(self.put('Alpha.dll', F.alpha()))
        self.assertTrue(i['managed'])
        self.assertEqual([(p['guid'], p['name'], p['version']) for p in i['plugins']],
                         [('test.alpha', 'Alpha', '1.2.3'), ('test.beta', 'Beta', '0.9.0')])
        self.assertEqual(i['plugins'][0]['deps'], [['test.lib', None]])
        self.assertEqual(i['plugins'][0]['soft'], ['test.soft'])
        self.assertEqual(i['plugins'][1]['deps'], [['test.lib', '2.0']])
        self.assertEqual(i['plugins'][1]['incompatible'], ['test.gamma'])
        self.assertEqual((i['company'], i['description'], i['asm_version']), ('Alpha Author', 'Two plugins in one file.', '1.2.3.0'))
        g = MM.read_dll(self.put('Gamma.dll', F.gamma()))
        self.assertEqual((g['plugins'][0]['processes'], g['first_game']), (['h3vr.exe'], True))
        p = MM.read_dll(self.put('Patcher.dll', F.patcher()))
        self.assertEqual((p['plugins'], p['patcher']), ([], True))
        h = MM.read_dll(self.put('Helper.dll', F.helper()))
        self.assertEqual((h['plugins'], h['patcher'], h['asm_version']), ([], False, '3.4.0.0'))

    def test_files_that_are_not_assemblies_or_are_damaged_are_only_not_read(self):
        good = F.alpha()
        for name, blob in (('native.dll', b'MZ' + b'\0' * 300), ('empty.dll', b''), ('text.dll', b'hello'),
                           ('cut.dll', good[:700]), ('noise.dll', bytes((i * 37) % 256 for i in range(5000)))):
            i = MM.read_dll(self.put(name, blob))
            self.assertFalse(i['managed'], name)
            self.assertEqual(i['error'], 'not a .NET assembly', name)
        # every byte of the metadata broken in turn: never an exception, never a hang
        for at in range(0x200, len(good), 7):
            blob = bytearray(good)
            blob[at] ^= 0xFF
            MM.read_dll(self.put('flip.dll', bytes(blob)))

    def test_the_test_assemblies_read_as_the_compilers_output_does(self):
        """modman_fixtures.py's assemblies against the same C# compiled by Roslyn (when the developer tools are here)"""
        csc = glob.glob(os.path.join(ROOT, '_analysis', 'tools', 'roslyn', '**', 'bincore', 'csc.dll'), recursive=True)
        bep = os.path.join(ROOT, '_analysis', 'work', 'bepinex', 'unz', 'BepInEx', 'core', 'BepInEx.dll')
        fw = os.path.join(os.environ.get('WINDIR') or os.sep, 'Microsoft.NET', 'Framework64', 'v4.0.30319', 'mscorlib.dll')
        dotnet = shutil.which('dotnet')
        if not (csc and os.path.isfile(bep) and os.path.isfile(fw) and dotnet):
            self.skipTest('the compiler, BepInEx, or the .NET Framework references are not here')
        out = os.path.join(self.tmp, 'cs')
        os.makedirs(out)

        def compile_(name, source, *refs):
            src = os.path.join(out, name + '.cs')
            with open(src, 'w', encoding='utf-8') as f:
                f.write(source)
            dll = os.path.join(out, name + '.dll')
            r = subprocess.run([dotnet, csc[0], '-nologo', '-noconfig', '-nostdlib+', '-target:library', '-deterministic',
                                '-r:' + fw] + ['-r:' + x for x in refs] + ['-out:' + dll, src],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            return dll
        fist = compile_('Assembly-CSharp', F.FISTVR_SOURCE)
        made = {'Alpha': F.alpha(), 'Gamma': F.gamma(), 'Patcher': F.patcher(), 'Helper': F.helper()}
        for name, source in F.SOURCES.items():
            real = MM.read_dll(compile_(name, source, bep, fist))
            mine = MM.read_dll(self.put(name + '.dll', made[name]))
            self.assertEqual(mine, real, name)


# ------------------------------------------------------------------------------------------------- BepInEx mods
class BepInExTest(ModmanTest):
    def test_a_plugin_dll_is_installed_listed_with_its_own_version_and_turned_off_and_on(self):
        self.on()
        r = self.install(self.put('Lib.dll', F.lib('1.0.0')))
        self.assertEqual(r['installed'], ['bepinex:test.lib'])
        self.assertEqual(r['lines'], [T('installed', name='Lib v1.0.0')])
        self.assertTrue(os.path.isfile(os.path.join(self.bep, 'plugins', 'Lib', 'Lib.dll')))
        row = {x['id']: x for x in r['items']}['bepinex:test.lib']
        self.assertEqual((row['kind'], row['name'], row['version'], row['enabled'], row['type']),
                         ('bepinex', 'Lib', '1.0.0', True, 'plugin'))
        self.assertEqual((row['problems'], row['needs'], row['state']), ([], [], ''))
        self.assertEqual(row['files'], ['BepInEx/plugins/Lib/Lib.dll'])
        self.assertEqual(row['installed'], MM.today())
        self.assertEqual((r['mods']['count'], r['mods']['enabled'], r['mods']['bepinex']), (1, 1, 1))
        TH.put(os.path.join(self.bep, 'config', 'test.lib.cfg'), b'[General]\nx = 1\n')
        r = self.run_cmd('mods', 'disable', 'test.lib')
        self.assertTrue(r['ok'], self.events)
        self.assertEqual(r['lines'], [T('mod_off', name='Lib')])
        self.assertFalse(os.path.exists(os.path.join(self.bep, 'plugins', 'Lib')))
        self.assertTrue(os.path.isfile(os.path.join(self.bep, 'disabled', 'Lib', 'plugins', 'Lib', 'Lib.dll')))
        self.assertTrue(os.path.isfile(os.path.join(self.bep, 'config', 'test.lib.cfg')), 'its settings stay')
        self.assertFalse(self.rows()['bepinex:test.lib']['enabled'])
        self.assertEqual(self.run_cmd('status')['mods']['enabled'], 0)
        r = self.run_cmd('mods', 'enable', 'bepinex:test.lib')
        self.assertEqual(r['lines'], [T('mod_on', name='Lib')])
        self.assertTrue(os.path.isfile(os.path.join(self.bep, 'plugins', 'Lib', 'Lib.dll')))
        self.assertFalse(os.path.exists(os.path.join(self.bep, 'disabled', 'Lib')))
        r = self.run_cmd('mods', 'uninstall', 'test.lib')
        self.assertEqual((r['ok'], r['lines'], r['items']), (True, [T('uninstalled', names='Lib')], []))
        self.assertEqual(os.listdir(os.path.join(self.bep, 'plugins')), [])
        self.assertTrue(os.path.isfile(os.path.join(self.bep, 'config', 'test.lib.cfg')))
        self.assertFalse(self.run_cmd('mods', 'uninstall', 'test.lib')['ok'])

    def test_uninstall_keeps_the_settings_unless_keep_settings_is_unticked(self):
        cfg = os.path.join(self.bep, 'config')
        self.on()
        self.install(self.put('Lib.dll', F.lib()), self.put('Alpha.dll', F.alpha()))
        rows = self.rows()
        self.assertFalse(rows['bepinex:test.lib']['has_settings'] or rows['bepinex:test.alpha']['has_settings'],
                         'no settings file yet: no box')
        for name in ('test.lib.cfg', 'test.beta.cfg', 'other.cfg'):
            TH.put(os.path.join(cfg, name), b'[General]\nx = 1\n')
        bepinex_cfg = TH.rd(os.path.join(cfg, 'BepInEx.cfg'))
        rows = self.rows()
        self.assertTrue(rows['bepinex:test.lib']['has_settings'])
        self.assertTrue(rows['bepinex:test.alpha']['has_settings'], 'Beta, in the same file, has one')
        # checked (the default): as before
        r = self.run_cmd('mods', 'uninstall', 'test.lib')
        self.assertEqual((r['ok'], r['lines']), (True, [T('uninstalled', names='Lib')]))
        self.assertTrue(os.path.isfile(os.path.join(cfg, 'test.lib.cfg')))
        # unticked: the settings files of every plugin uninstalled, and nothing else
        r = self.run_cmd('mods', 'uninstall', 'test.alpha', '--drop-settings')
        self.assertEqual((r['ok'], r['lines']), (True, [T('uninstalled_settings_many', names='Alpha and Beta')]))
        self.assertEqual(sorted(os.listdir(cfg)), ['BepInEx.cfg', 'other.cfg', 'test.lib.cfg'])
        self.assertEqual(TH.rd(os.path.join(cfg, 'BepInEx.cfg')), bepinex_cfg)
        self.install(self.put('Lib.dll', F.lib()))
        r = self.run_cmd('mods', 'uninstall', 'test.lib', '--drop-settings')
        self.assertEqual(r['lines'], [T('uninstalled_settings', names='Lib')])
        self.assertEqual(sorted(os.listdir(cfg)), ['BepInEx.cfg', 'other.cfg'])
        # no settings file: not an error, and the line says only what happened
        self.install(self.put('Lib.dll', F.lib()))
        r = self.run_cmd('mods', 'uninstall', 'test.lib', '--drop-settings')
        self.assertEqual((r['ok'], r['lines']), (True, [T('uninstalled', names='Lib')]))
        # a plugin put in by hand: the same
        TH.put(os.path.join(self.bep, 'plugins', 'Hand.dll'), F.plugin('Hand', 'test.hand', '0.1'))
        TH.put(os.path.join(cfg, 'test.hand.cfg'), b'[General]\nx = 1\n')
        self.assertTrue(self.rows()['bepinex:test.hand']['has_settings'])
        r = self.run_cmd('mods', 'uninstall', 'test.hand', '--drop-settings')
        self.assertEqual((r['ok'], r['lines']), (True, [T('uninstalled_settings', names='Hand')]))
        self.assertFalse(os.path.exists(os.path.join(cfg, 'test.hand.cfg')))
        # a settings file that cannot be deleted: the mod is gone, and the line says the settings stayed
        self.install(self.put('Lib.dll', F.lib()))
        TH.put(os.path.join(cfg, 'test.lib.cfg'), b'[General]\nx = 1\n')
        real = os.remove

        def locked(p, *a, **k):
            if str(p).endswith('.cfg'):
                raise PermissionError(13, 'in use')
            return real(p, *a, **k)
        with mock.patch.object(MM.os, 'remove', locked):
            with self.assertRaises(MM.Refuse) as e:
                MM.uninstall(self.data, 'test.lib', True)
        self.assertEqual(str(e.exception), T('settings_not_removed', names='Lib'))
        self.assertNotIn('bepinex:test.lib', self.rows())
        self.assertTrue(os.path.isfile(os.path.join(cfg, 'test.lib.cfg')))

    def test_a_quest_mod_has_no_keep_settings(self):
        """its options and its place in the order always go with it (as before): the flag changes nothing"""
        self.install(h3mod(os.path.join(self.files, 'Mod_A.h3mod'), 'Mod_A'))
        self.assertFalse(self.rows()['quest:Mod_A']['has_settings'])
        r = self.run_cmd('mods', 'uninstall', 'Mod_A', '--drop-settings')
        self.assertEqual((r['ok'], r['lines']), (True, [T('uninstalled', names='Mod_A')]))
        self.assertNotIn('Mod_A', M.state(self.data)['quest']['mods'])

    def test_a_dll_with_two_plugins_lists_each_and_they_go_together(self):
        self.install(self.put('Alpha.dll', F.alpha()), self.put('Lib.dll', F.lib('2.0.0')))
        rows = self.rows()
        a, b = rows['bepinex:test.alpha'], rows['bepinex:test.beta']
        self.assertEqual((a['version'], b['version'], a['group'], a['shares'], b['shares']),
                         ('1.2.3', '0.9.0', 'Alpha', ['Beta'], ['Alpha']))
        self.assertEqual((a['author'], a['description']), ('Alpha Author', 'Two plugins in one file.'))
        r = self.run_cmd('mods', 'disable', 'test.beta')
        self.assertEqual(r['lines'], [T('shared_file_off', names='Beta and Alpha')])
        rows = self.rows()
        self.assertFalse(rows['bepinex:test.alpha']['enabled'] or rows['bepinex:test.beta']['enabled'])
        r = self.run_cmd('mods', 'uninstall', 'test.alpha')
        self.assertEqual(r['lines'], [T('uninstalled', names='Alpha and Beta')])
        self.assertEqual(list(self.rows()), ['bepinex:test.lib'])
        self.assertFalse(os.path.exists(os.path.join(self.bep, 'disabled', 'Alpha')))

    def test_dependencies_versions_conflicts_and_the_first_game(self):
        self.on()
        self.install(self.put('Alpha.dll', F.alpha()))
        rows = self.rows()
        self.assertEqual(rows['bepinex:test.alpha']['state'], T('state_missing_dep', dep='test.lib'))
        self.assertEqual(rows['bepinex:test.alpha']['problems'], [T('problem_missing_dep', dep='test.lib')])
        self.install(self.put('Lib.dll', F.lib('1.5.0')))
        rows = self.rows()
        self.assertEqual(rows['bepinex:test.alpha']['problems'], [], 'the soft dependency is not needed')
        self.assertEqual(rows['bepinex:test.beta']['state'], T('state_needs_version', name='Lib', version='2.0'))
        self.run_cmd('mods', 'disable', 'test.lib')
        self.assertEqual(self.rows()['bepinex:test.alpha']['state'], T('state_needs_off', name='Lib'))
        self.run_cmd('mods', 'enable', 'test.lib')
        self.install(self.put('Gamma.dll', F.gamma()))
        rows = self.rows()
        self.assertEqual(rows['bepinex:test.gamma']['state'], T('state_first_game'))
        self.assertEqual(rows['bepinex:test.beta']['problems'][-1], T('problem_conflict', name='Gamma'))
        # BepInProcess alone, without the first game's code
        self.install(self.put('Other.dll', F.plugin('Other', 'test.other', processes=['SomeGame.exe'])))
        self.assertEqual(self.rows()['bepinex:test.other']['state'], T('state_other_game'))
        self.install(self.put('Mine.dll', F.plugin('Mine', 'test.mine', processes=['RETUBED.exe'])))
        self.assertEqual(self.rows()['bepinex:test.mine']['problems'], [])

    def test_a_library_and_the_mods_that_need_it(self):
        """what a row needs and what it finds (requires), who uses a library (used_by), and who would stop loading
        without it (needed_by: the window asks before Uninstall or turning it off)"""
        self.on()
        self.install(self.put('Lib.dll', F.lib('0.1.0')),
                     self.put('Newer.dll', F.plugin('Newer', 'test.newer', deps=[('test.lib', '0.2.0')])),
                     self.put('Any.dll', F.plugin('Any', 'test.any', deps=['test.lib'])),
                     self.put('Soft.dll', F.plugin('Soft', 'test.softuser', deps=[('test.lib', F.SOFT), ('test.nowhere', F.SOFT)])))
        rows = self.rows()
        newer, lib = rows['bepinex:test.newer'], rows['bepinex:test.lib']
        self.assertEqual(newer['problems'], [T('problem_needs_version', name='Lib', version='0.2.0', have='0.1.0')])
        self.assertEqual(newer['state'], T('state_needs_version', name='Lib', version='0.2.0'))
        self.assertEqual(newer['requires'], [{'guid': 'test.lib', 'name': 'Lib', 'version': '0.2.0', 'soft': False,
                                              'state': 'old', 'have': '0.1.0'}])
        self.assertEqual((rows['bepinex:test.any']['problems'], rows['bepinex:test.any']['requires'][0]['state']), ([], 'ok'))
        soft = rows['bepinex:test.softuser']
        self.assertEqual(soft['problems'], [], 'soft dependencies are listed, never a problem')
        self.assertEqual([(d['guid'], d['soft'], d['state']) for d in soft['requires']],
                         [('test.lib', True, 'ok'), ('test.nowhere', True, 'missing')])
        # the library: used by the two with a hard dependency, and said so on its row
        self.assertEqual((lib['used_by'], lib['used_by_count'], lib['problems']), (['Any', 'Newer'], 2, []))
        self.assertEqual(lib['state'], T('state_used_by', count=2))
        self.assertEqual(lib['used_by_text'], T('used_by', names='Any' + T('list_two') + 'Newer'))
        self.assertEqual((lib['needed_by'], lib['needed_by_count']), (['Any', 'Newer'], 2))
        self.assertEqual((rows['bepinex:test.any']['used_by'], rows['bepinex:test.any']['state']), ([], ''))
        # a user turned off: still a user, no longer one that would stop loading
        self.run_cmd('mods', 'disable', 'test.any')
        lib = self.rows()['bepinex:test.lib']
        self.assertEqual((lib['used_by_count'], lib['needed_by']), (2, ['Newer']))
        self.assertEqual(self.rows()['bepinex:test.any']['problems'], [], 'a mod that is off needs nothing')
        self.run_cmd('mods', 'enable', 'test.any')
        # the library off, then gone
        self.run_cmd('mods', 'disable', 'test.lib')
        rows = self.rows()
        self.assertEqual(rows['bepinex:test.any']['problems'], [T('problem_needs_off', name='Lib')])
        self.assertEqual(rows['bepinex:test.any']['requires'][0]['state'], 'off')
        self.assertEqual(rows['bepinex:test.lib']['needed_by'], ['Any', 'Newer'], 'off, it is still asked about')
        self.run_cmd('mods', 'uninstall', 'test.lib')
        rows = self.rows()
        self.assertEqual(rows['bepinex:test.any']['problems'], [T('problem_missing_dep', dep='test.lib')])
        self.assertEqual(rows['bepinex:test.any']['state'], T('state_missing_dep', dep='test.lib'))
        # a newer one installed: every problem is gone
        self.install(self.put('Lib.dll', F.lib('0.2.0')))
        rows = self.rows()
        self.assertEqual([rows[k]['problems'] for k in ('bepinex:test.newer', 'bepinex:test.any', 'bepinex:test.lib')], [[], [], []])

    def test_a_dependency_that_will_not_load_and_loops(self):
        self.on()
        self.install(self.put('Top.dll', F.plugin('Top', 'test.top', deps=['test.mid'])),
                     self.put('Mid.dll', F.plugin('Mid', 'test.mid', deps=['test.gone'])))
        rows = self.rows()
        self.assertEqual(rows['bepinex:test.mid']['problems'], [T('problem_missing_dep', dep='test.gone')])
        self.assertEqual(rows['bepinex:test.top']['problems'], [T('problem_dep_fails', name='Mid')])
        self.assertEqual(rows['bepinex:test.top']['state'], T('state_dep_fails', name='Mid'))
        self.assertEqual(rows['bepinex:test.top']['requires'][0]['state'], 'fails')
        # a plugin it needs that BepInEx skips for another reason (an incompatible plugin that is on)
        self.install(self.put('Picky.dll', F.plugin('Picky', 'test.picky', incompatible=['test.top'])),
                     self.put('UsesPicky.dll', F.plugin('UsesPicky', 'test.usespicky', deps=['test.picky'])))
        self.assertEqual(self.rows()['bepinex:test.usespicky']['problems'], [T('problem_dep_fails', name='Picky')])
        # two that need each other, and one that needs itself: BepInEx starts no plugin then
        self.install(self.put('Ping.dll', F.plugin('Ping', 'test.ping', deps=['test.pong'])),
                     self.put('Pong.dll', F.plugin('Pong', 'test.pong', deps=[('test.ping', F.SOFT)])),
                     self.put('Self.dll', F.plugin('Self', 'test.self', deps=['test.self'])))
        rows = self.rows()
        self.assertEqual(rows['bepinex:test.ping']['problems'], [T('problem_dep_loop', name='Pong')])
        self.assertEqual(rows['bepinex:test.pong']['problems'], [T('problem_dep_loop', name='Ping')])
        self.assertEqual(rows['bepinex:test.self']['problems'], [T('problem_dep_self')])
        self.assertEqual(rows['bepinex:test.self']['state'], T('state_dep_loop', name='Self'))
        self.assertEqual(rows['bepinex:test.self']['used_by'], [], 'its own row is not a user of itself')
        # off, a loop is no loop
        self.run_cmd('mods', 'disable', 'test.pong')
        self.assertEqual(self.rows()['bepinex:test.ping']['problems'], [T('problem_needs_off', name='Pong')])

    def test_a_library_without_a_version_and_many_users(self):
        self.on()
        self.install(self.put('Lib.dll', F.lib('')), *[self.put(f'U{i}.dll', F.plugin(f'U{i}', f'test.u{i}', deps=['test.lib']))
                                                       for i in range(3)])
        lib = self.rows()['bepinex:test.lib']
        self.assertEqual(lib['used_by_text'], T('used_by', names='U0' + T('list_comma') + 'U1' + T('list_last') + 'U2'))
        self.install(self.put('U3.dll', F.plugin('U3', 'test.u3', deps=[('test.lib', '1.0')])))
        rows = self.rows()
        self.assertEqual((rows['bepinex:test.lib']['used_by_text'], rows['bepinex:test.lib']['state']),
                         (T('used_by_many', count=4), T('state_used_by', count=4)))
        self.assertEqual(rows['bepinex:test.u3']['problems'], [T('problem_needs_version_none', name='Lib', version='1.0')])
        self.assertEqual(MM.names_text(['A']), 'A')
        self.assertEqual(MM.names_text([]), '')

    def test_plugins_of_one_file_are_not_their_own_users(self):
        """two plugins in one DLL: one needing the other is no reason to ask before the file is turned off"""
        self.on()
        self.install(self.put('Pair.dll', F.assembly('Pair', plugins=[
            dict(cls='CoreP', guid='test.core', name='Core', version='1.0.0'),
            dict(cls='AddP', guid='test.add', name='Add', version='1.0.0', deps=['test.core'])])),
            self.put('Outer.dll', F.plugin('Outer', 'test.outer', deps=['test.add'])))
        rows = self.rows()
        self.assertEqual((rows['bepinex:test.core']['used_by'], rows['bepinex:test.core']['needed_by']), ([], ['Outer']),
                         'the file as a whole is needed by Outer')
        self.assertEqual(rows['bepinex:test.add']['used_by'], ['Outer'])
        self.assertEqual(rows['bepinex:test.outer']['problems'], [])

    def test_a_manifests_package_dependencies_are_listed(self):
        man = json.dumps({'name': 'Needy', 'version_number': '1.0.0', 'description': 'x',
                          'dependencies': ['BepInEx-BepInExPack-5.4.2100', 'Someone-Helper-1.0.0']}).encode()
        self.install(self.zipped('Someone-Needy-1.0.0.zip', {'manifest.json': man,
                                                             'Needy.dll': F.plugin('Needy', 'test.needy', deps=['test.helper'])}))
        row = self.rows()['bepinex:test.needy']
        self.assertEqual(row['packages'], ['Someone-Helper-1.0.0'])
        self.assertEqual(row['requires'][0]['state'], 'missing')

    def test_the_switch_and_bepinex_itself_are_what_a_row_needs(self):
        self.install(self.put('Lib.dll', F.lib()))
        row = self.rows()['bepinex:test.lib']
        self.assertEqual((row['needs'], row['state']), ([MM.NEED_OFF], ''), 'mods off: said by the switch, not the row')
        self.on()
        self.assertEqual(self.rows()['bepinex:test.lib']['needs'], [])
        os.remove(M.preloader(self.data))
        row = self.rows()['bepinex:test.lib']
        self.assertEqual((row['needs'], row['state'], row['note']),
                         ([MM.NEED_BEPINEX], T('state_needs_bepinex'), T('note_needs_bepinex')))

    def test_an_update_replaces_the_plugin_of_the_same_guid_and_keeps_it_off(self):
        self.install(self.put('Gamma.dll', F.gamma('2.0.0')))
        r = self.install(self.put('Gamma_new.dll', F.gamma('2.1.0', first_game=False)))
        self.assertEqual(r['lines'], [T('updated_from_to', name='Gamma', old='v2.0.0', new='v2.1.0')])
        rows = self.rows()
        self.assertEqual([(i, x['version']) for i, x in rows.items()], [('bepinex:test.gamma', '2.1.0')])
        self.assertEqual(sorted(os.listdir(os.path.join(self.bep, 'plugins'))), ['Gamma_new'])
        self.run_cmd('mods', 'disable', 'test.gamma')
        r = self.install(self.put('Gamma.dll', F.gamma('2.2.0', first_game=False)))
        self.assertEqual(r['lines'], [T('updated_from_to', name='Gamma', old='v2.1.0', new='v2.2.0') + T('stays_off')])
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        self.assertFalse(rows['bepinex:test.gamma']['enabled'])
        self.assertEqual(os.listdir(os.path.join(self.bep, 'plugins')), [])
        r = self.install(self.put('Gamma.dll', F.gamma('2.2.0', first_game=False)))
        self.assertEqual(r['lines'][0], T('reinstalled', name='Gamma v2.2.0') + T('stays_off'))

    def test_plugins_put_in_by_hand_are_listed_and_managed(self):
        plugins = os.path.join(self.bep, 'plugins')
        TH.put(os.path.join(plugins, 'Hand.dll'), F.plugin('Hand', 'test.hand', '0.1'))
        TH.put(os.path.join(plugins, 'Pack', 'Lib.dll'), F.lib())
        TH.put(os.path.join(plugins, 'Pack', 'Helper.dll'), F.helper())
        TH.put(os.path.join(plugins, 'Pack', 'manifest.json'), json.dumps(
            {'name': 'Lib_Pack', 'version_number': '9.9.9', 'description': 'From Thunderstore.'}).encode())
        TH.put(os.path.join(plugins, 'readme.txt'), b'not a mod')
        TH.put(os.path.join(plugins, 'Assets', 'thing.bundle'), b'not a mod either')
        TH.put(os.path.join(self.bep, 'patchers', 'Patcher.dll'), F.patcher())
        TH.put(os.path.join(plugins, 'Native.dll'), b'MZ native')
        rows = self.rows()
        self.assertEqual(sorted(rows), ['bepinex:Native', 'bepinex:Patcher', 'bepinex:test.hand', 'bepinex:test.lib'])
        self.assertEqual((rows['bepinex:test.lib']['name'], rows['bepinex:test.lib']['version'],
                          rows['bepinex:test.lib']['description']), ('Lib Pack', '1.0.0', 'From Thunderstore.'),
                         'the manifest names it; the plugin\'s own version wins')
        self.assertEqual((rows['bepinex:Patcher']['type'], rows['bepinex:Patcher']['description']),
                         ('patcher', 'A BepInEx preloader patcher.'))
        self.assertEqual(rows['bepinex:Native']['state'], 'not a BepInEx plugin')
        self.assertTrue(rows['bepinex:test.hand']['hand'])
        r = self.run_cmd('mods', 'disable', 'test.hand')
        self.assertTrue(r['ok'], self.events)
        self.assertTrue(os.path.isfile(os.path.join(self.bep, 'disabled', 'Hand', 'plugins', 'Hand.dll')))
        self.assertFalse(os.path.exists(os.path.join(plugins, 'Hand.dll')))
        self.assertEqual(M.state(self.data)['bepinex_mods']['Hand']['origin'], 'hand')
        self.run_cmd('mods', 'disable', 'Patcher')
        self.assertTrue(os.path.isfile(os.path.join(self.bep, 'disabled', 'Patcher', 'patchers', 'Patcher.dll')))
        self.run_cmd('mods', 'enable', 'test.hand')
        self.assertTrue(os.path.isfile(os.path.join(plugins, 'Hand.dll')))
        self.run_cmd('mods', 'disable', 'test.lib')
        self.assertTrue(os.path.isfile(os.path.join(self.bep, 'disabled', 'Pack', 'plugins', 'Pack', 'Helper.dll')))
        # the state lost: what is in disabled is still found, and can be turned on
        os.remove(os.path.join(self.mods, 'mods.json'))
        rows = self.rows()
        self.assertFalse(rows['bepinex:test.lib']['enabled'])
        self.assertTrue(self.run_cmd('mods', 'enable', 'test.lib')['ok'], self.events)
        self.assertTrue(os.path.isfile(os.path.join(plugins, 'Pack', 'Lib.dll')))
        self.assertTrue(self.run_cmd('mods', 'uninstall', 'test.hand')['ok'])
        self.assertFalse(os.path.exists(os.path.join(plugins, 'Hand.dll')))
        self.assertTrue(os.path.isfile(os.path.join(plugins, 'readme.txt')), 'what is not a mod is left alone')

    def test_turning_on_refuses_to_replace_a_file_in_the_way(self):
        self.install(self.put('Lib.dll', F.lib()))
        self.run_cmd('mods', 'disable', 'test.lib')
        TH.put(os.path.join(self.bep, 'plugins', 'Lib', 'other.txt'), b'in the way')
        r = self.run_cmd('mods', 'enable', 'test.lib')
        self.assertFalse(r['ok'])
        self.assertEqual(r['lines'], [T('in_the_way', name='Lib', folder=os.path.join(self.bep, 'plugins'))])

    def test_two_copies_of_one_plugin_are_both_listed_and_said(self):
        TH.put(os.path.join(self.bep, 'plugins', 'A', 'Lib.dll'), F.lib('1.0.0'))
        TH.put(os.path.join(self.bep, 'plugins', 'B', 'Lib.dll'), F.lib('1.1.0'))
        rows = MM.list_mods(self.data)
        self.assertEqual([r['id'] for r in rows], ['bepinex:test.lib', 'bepinex:test.lib#2'])
        self.assertTrue(all(r['state'] == 'installed twice' for r in rows))
        self.assertTrue(self.run_cmd('mods', 'disable', 'bepinex:test.lib#2')['ok'])
        self.assertEqual([r['state'] for r in MM.list_mods(self.data)], ['', ''])


# ------------------------------------------------------------------------------------------------- zips
class ZipTest(ModmanTest):
    def test_a_thunderstore_package(self):
        z = self.zipped('Someone-Lib_Pack-1.1.0.zip', {
            'manifest.json': json.dumps({'name': 'Lib_Pack', 'version_number': '1.1.0', 'description': 'A library.',
                                         'dependencies': ['BepInEx-BepInExPack-5.4.2100']}),
            'icon.png': b'\x89PNG', 'README.md': '# Lib', 'Lib.dll': F.lib('1.0.0')})
        r = self.install(z)
        self.assertEqual(r['lines'], [T('installed', name='Lib Pack v1.0.0')])
        pk = os.path.join(self.bep, 'plugins', 'Someone-Lib_Pack')
        self.assertEqual(sorted(os.listdir(pk)), ['Lib.dll', 'README.md', 'icon.png', 'manifest.json'])
        row = self.rows()['bepinex:test.lib']
        self.assertEqual((row['name'], row['version'], row['author'], row['description'], row['problems']),
                         ('Lib Pack', '1.0.0', 'Someone', 'A library.', []))
        # a package that needs another package that is not here
        z = self.zipped('Someone-Alpha-1.0.0.zip', {
            'manifest.json': json.dumps({'name': 'Alpha', 'version_number': '1.0.0', 'description': 'x',
                                         'dependencies': ['Other-Missing_Thing-1.0.0']}),
            'Alpha.dll': F.plugin('Solo', 'test.solo')})
        self.install(z)
        self.assertEqual(self.rows()['bepinex:test.solo']['state'], T('state_missing_package', name='Missing Thing'))
        # the same package downloaded again ("(1)"): an update of the same mod
        z2 = os.path.join(self.files, 'Someone-Lib_Pack-1.1.0 (1).zip')
        shutil.copyfile(os.path.join(self.files, 'Someone-Lib_Pack-1.1.0.zip'), z2)
        r = self.install(z2)
        self.assertEqual(r['lines'], [T('reinstalled', name='Lib Pack v1.0.0')])
        self.assertEqual(sorted(os.listdir(os.path.join(self.bep, 'plugins'))), ['Someone-Alpha', 'Someone-Lib_Pack'])

    def test_a_bepinex_folder_layout_is_merged(self):
        TH.put(os.path.join(self.bep, 'config', 'mine.cfg'), b'mine')
        TH.put(os.path.join(self.bep, 'config', 'BepInEx.cfg'), b'the player\'s')
        z = self.zipped('GammaPack.zip', {
            'GammaPack/BepInEx/plugins/Gamma/Gamma.dll': F.gamma('2.1.0', first_game=False),
            'GammaPack/BepInEx/plugins/Gamma/assets/thing.bundle': b'bundle',
            'GammaPack/BepInEx/patchers/Patcher.dll': F.patcher(),
            'GammaPack/BepInEx/config/test.gamma.cfg': b'defaults',
            'GammaPack/BepInEx/config/mine.cfg': b'theirs',
            'GammaPack/BepInEx/config/BepInEx.cfg': b'theirs',
            'GammaPack/README.txt': b'read me'})
        r = self.install(z)
        self.assertEqual(r['lines'], [T('installed', name='Gamma v2.1.0')])
        self.assertTrue(os.path.isfile(os.path.join(self.bep, 'plugins', 'GammaPack', 'Gamma', 'Gamma.dll')))
        self.assertTrue(os.path.isfile(os.path.join(self.bep, 'plugins', 'GammaPack', 'Gamma', 'assets', 'thing.bundle')))
        self.assertTrue(os.path.isfile(os.path.join(self.bep, 'plugins', 'GammaPack', 'README.txt')))
        self.assertTrue(os.path.isfile(os.path.join(self.bep, 'patchers', 'GammaPack', 'Patcher.dll')))
        self.assertEqual(TH.rd(os.path.join(self.bep, 'config', 'test.gamma.cfg')), b'defaults')
        self.assertEqual(TH.rd(os.path.join(self.bep, 'config', 'mine.cfg')), b'mine', 'never written over')
        self.assertEqual(TH.rd(os.path.join(self.bep, 'config', 'BepInEx.cfg')), b'the player\'s')
        self.assertEqual(M.state(self.data)['bepinex_mods']['GammaPack']['configs'], ['test.gamma.cfg'])
        # off: both the plugin and the patcher leave where BepInEx looks
        self.run_cmd('mods', 'disable', 'test.gamma')
        self.assertEqual(os.listdir(os.path.join(self.bep, 'plugins')) + os.listdir(os.path.join(self.bep, 'patchers')), [])
        self.assertTrue(os.path.isfile(os.path.join(self.bep, 'disabled', 'GammaPack', 'patchers', 'GammaPack', 'Patcher.dll')))
        self.assertTrue(os.path.isfile(os.path.join(self.bep, 'config', 'test.gamma.cfg')))
        self.run_cmd('mods', 'enable', 'test.gamma')
        self.assertTrue(os.path.isfile(os.path.join(self.bep, 'patchers', 'GammaPack', 'Patcher.dll')))

    def test_a_loose_zip_of_dlls_puts_a_patcher_with_the_patchers(self):
        r = self.install(self.zipped('stuff-v1.2.zip', {'Lib.dll': F.lib(), 'Patcher.dll': F.patcher(), 'Helper.dll': F.helper()}))
        self.assertEqual(r['lines'], [T('installed', name='Lib v1.0.0')])
        self.assertEqual(sorted(os.listdir(os.path.join(self.bep, 'plugins', 'stuff'))), ['Helper.dll', 'Lib.dll'])
        self.assertEqual(os.listdir(os.path.join(self.bep, 'patchers', 'stuff')), ['Patcher.dll'])

    def test_zips_that_must_not_be_installed(self):
        bad = {
            'BepInExPack.zip': {'BepInExPack/BepInEx/core/BepInEx.dll': b'MZ', 'BepInExPack/winhttp.dll': b'MZ',
                                'BepInExPack/BepInEx/plugins/Lib.dll': F.lib()},
            'proxy.zip': {'winhttp.dll': b'MZ', 'Lib.dll': F.lib()},
            'up.zip': {'../evil.dll': F.lib()},
            'abs.zip': {'/abs/evil.dll': F.lib()},
            'drive.zip': {'X:' + '/evil.dll': F.lib()},
            'stream.zip': {'Lib.dll:hidden': F.lib(), 'Lib.dll': F.lib()},
            'device.zip': {'plugins/CON.dll': F.lib()},
            'game.zip': {'RETUBED_Data/Managed/Assembly-CSharp.dll': F.lib()},
            'other.zip': {'BepInEx/monomod/x.dll': F.lib()},
            'nothing.zip': {'readme.txt': b'hello'},
            'release.zip': {'RETUBED-0.2.11/RETUBED.exe': b'MZ', 'RETUBED-0.2.11/app/release.json': b'{}',
                            'RETUBED-0.2.11/app/x.dll': b'MZ'},
            'twice.zip': {'a/Lib.dll': F.lib(), 'A/lib.dll': F.lib()},
        }
        why = {'BepInExPack.zip': ('refuse_zip_bepinex', {}), 'proxy.zip': ('refuse_zip_bepinex', {}),
               'up.zip': ('refuse_zip_bad_name', {'name': '../evil.dll'}),
               'abs.zip': ('refuse_zip_bad_name', {'name': '/abs/evil.dll'}),
               'drive.zip': ('refuse_zip_bad_name', {'name': 'X:' + '/evil.dll'}),
               'stream.zip': ('refuse_zip_bad_name', {'name': 'Lib.dll:hidden'}),
               'device.zip': ('refuse_zip_bad_name', {'name': 'plugins/CON.dll'}),
               'game.zip': ('refuse_zip_game_files', {'name': 'RETUBED_Data'}),
               'other.zip': ('refuse_zip_bepinex_folder', {'folder': 'monomod'}),
               'nothing.zip': ('refuse_zip_no_mod', {}), 'release.zip': ('refuse_zip_release', {}),
               'twice.zip': ('refuse_zip_twice', {'name': 'A/lib.dll'})}
        for name, files in bad.items():
            r = self.install(self.zipped(name, files), ok=False)
            self.assertEqual(r['lines'], [T(why[name][0], file=name, **why[name][1])], name)
        # a link, a password, too many files, too large
        p = os.path.join(self.files, 'link.zip')
        with zipfile.ZipFile(p, 'w') as z:
            info = zipfile.ZipInfo('Lib.dll')
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            z.writestr(info, '../../../outside.dll')
        self.assertEqual(self.install(p, ok=False)['lines'], [T('refuse_zip_link', file='link.zip', name='Lib.dll')])
        with mock.patch.object(MM, 'MAX_FILES', 3):
            r = self.install(self.zipped('many.zip', {f'{i}.dll': F.lib() for i in range(4)}), ok=False)
            self.assertEqual(r['lines'], [T('refuse_zip_too_many', file='many.zip', count=3)])
        with mock.patch.object(MM, 'MAX_TOTAL', 1000):
            r = self.install(self.zipped('big.zip', {'Lib.dll': F.lib(), 'Pad.bin': b'\0' * 2000}), ok=False)
            self.assertEqual(r['lines'], [T('refuse_zip_too_large', file='big.zip', gb=0)])
        for name, blob, want in (('readme.txt', b'x', 'refuse_not_a_mod'), ('Native.dll', b'MZ native', 'refuse_not_dotnet'),
                                 ('BepInEx.dll', F.lib(), 'refuse_bepinex_dll'), ('broken.zip', b'PK not really', 'refuse_zip_unreadable')):
            self.assertEqual(self.install(self.put(name, blob), ok=False)['lines'], [T(want, file=name)], name)
        gone = os.path.join(self.files, 'gone.dll')
        self.assertEqual(self.install(gone, ok=False)['lines'], [T('refuse_missing', path=gone)])
        self.assertEqual([r for r in MM.list_mods(self.data)], [])
        self.assertFalse([f for f in self.everything() if 'evil' in f or f.endswith('Assembly-CSharp.dll')])
        self.assertFalse(os.path.exists(os.path.join(self.mods, '.install')), 'the staging folder is cleaned up')
        self.assertFalse(os.path.exists(os.path.join(self.bep, 'core')))

    def test_several_files_at_once_say_each(self):
        r = self.install(self.put('Lib.dll', F.lib()), self.put('notes.txt', b'x'), self.put('Mine.dll', F.plugin('Mine', 'test.mine')),
                         ok=False)
        self.assertEqual(r['installed'], ['bepinex:test.lib', 'bepinex:test.mine'])
        self.assertEqual(len(r['lines']), 3)
        self.assertEqual(r['lines'][1], T('refuse_not_a_mod', file='notes.txt'))
        self.assertEqual(r['refused'], 1)
        prog = [e['text'] for e in self.events if e['e'] == 'progress']
        self.assertIn(T('progress_installing_n', file='Mine.dll', n=3, total=3) + '...', prog)

    def test_what_a_dropped_file_is(self):
        rel = self.zipped('RETUBED-0.2.12.zip', {'RETUBED-0.2.12/RETUBED.exe': b'MZ', 'RETUBED-0.2.12/app/release.json': b'{}'})
        rel2 = self.zipped('flat.zip', {'RETUBED.exe': b'MZ', 'app/release.json': b'{}'})
        mod = self.zipped('mod.zip', {'x/Lib.dll': F.lib()})
        quest = self.zipped('quest.zip', {'a.h3mod': b'PK'})
        other = self.zipped('other.zip', {'a.txt': b'x'})
        r = self.run_cmd('mods', 'kind', rel, rel2, mod, quest, other, self.put('x.h3mod', b'PK'),
                         self.put('footlong.preorder_meta.hdog', b'HDOG'), self.put('a.dll', b'MZ'), self.put('b.txt', b'x'),
                         self.put('bad.zip', b'PK no'), self.put('footlong.base.hdog', b'HDOG'))
        self.assertEqual([f['kind'] for f in r['files']],
                         ['release', 'release', 'bepinex', 'quest', 'other', 'quest', 'pack', 'bepinex', 'other', 'other', 'game'])
        self.assertEqual(r['files'][2]['text'], T('what_bepinex_zip', file='mod.zip'))
        self.assertFalse(os.path.exists(self.mods), 'looking makes nothing')


# ------------------------------------------------------------------------------------------------- Quest mods
class QuestTest(ModmanTest):
    def quest(self, *names, **kw):
        return [h3mod(os.path.join(self.files, n + '.h3mod'), n, **kw) for n in names]

    def test_quest_mods_are_installed_listed_updated_and_removed(self):
        a, b = self.quest('Mod_A', 'Mod_B')
        r = self.install(a, b)
        self.assertEqual(r['lines'], [T('installed', name='Mod_A v2'), T('installed', name='Mod_B v2')])
        self.assertEqual(r['installed'], ['quest:Mod_A', 'quest:Mod_B'])
        self.assertEqual(sorted(os.listdir(os.path.join(self.mods, 'quest'))), ['Mod_A.h3mod', 'Mod_B.h3mod'])
        row = self.rows()['quest:Mod_A']
        self.assertEqual((row['kind'], row['name'], row['version'], row['author'], row['enabled'], row['files']),
                         ('quest', 'Mod_A', '2', 'Modder', True, ['quest/Mod_A.h3mod']))
        self.assertEqual((row['needs'], row['state']), ([MM.NEED_OFF], ''))
        self.on()
        row = self.rows()['quest:Mod_A']
        self.assertEqual((row['needs'], row['state'], row['note']),
                         ([MM.NEED_BUILD], T('state_after_setup'), T('note_after_setup')))
        h3mod(a, 'Mod_A', name='Mod A', version=3)
        r = self.install(a)
        # renamed under the same id: said in full (the review's item 11)
        self.assertEqual(r['lines'], [T('replaced_other', old='Mod_A v2', new='Mod A v3', id='Mod_A')])
        h3mod(a, 'Mod_A', name='Mod A', version=4)
        self.assertEqual(self.install(a)['lines'], [T('updated_from_to', name='Mod A', old='v3', new='v4')])
        self.assertEqual([x['id'] for x in r['items']], ['quest:Mod_A', 'quest:Mod_B'], 'in place, in its order')
        r = self.run_cmd('mods', 'disable', 'quest:Mod_B')
        self.assertEqual(r['lines'], [T('mod_off', name='Mod_B')])
        self.assertFalse(self.rows()['quest:Mod_B']['enabled'])
        r = self.run_cmd('mods', 'uninstall', 'Mod_B')
        self.assertEqual(r['lines'], [T('uninstalled', names='Mod_B')])
        self.assertEqual(os.listdir(os.path.join(self.mods, 'quest')), ['Mod_A.h3mod'])
        self.assertEqual(M.state(self.data)['quest']['order'], ['Mod_A'])

    def test_what_is_refused(self):
        side = h3mod(os.path.join(self.files, 'Old.h3mod'), 'Old', sideloader=True)
        self.assertEqual(self.install(side, ok=False)['lines'], [T('refuse_sideloader', file='Old.h3mod')])
        self.assertEqual(self.install(self.put('junk.h3mod', b'nope'), ok=False)['lines'],
                         [T('refuse_not_quest', file='junk.h3mod', why='It is not an .h3mod file.')])
        self.assertEqual(self.install(self.put('footlong.preorder_meta.hdog', b'HDOG\0'), ok=False)['lines'],
                         [T('refuse_pack', file='footlong.preorder_meta.hdog')])
        self.assertEqual(self.install(self.put('footlong.base.2.hdog', b'HDOG\0'), ok=False)['lines'],
                         [T('refuse_game_part', file='footlong.base.2.hdog')])
        with mock.patch.object(MM, 'importer', lambda: None):
            r = self.install(*self.quest('Mod_A'), ok=False)
            self.assertEqual(r['lines'], [T('refuse_quest_unavailable', file='Mod_A.h3mod')])
        self.assertEqual(MM.list_mods(self.data), [])

    def test_without_the_importer_quest_mods_are_listed_as_not_available(self):
        self.install(*self.quest('Mod_A'), self.put('Lib.dll', F.lib()))
        with mock.patch.object(MM, 'importer', lambda: None):
            r = self.run_cmd('mods', 'list')
            rows = {x['id']: x for x in r['items']}
            self.assertEqual((rows['quest:Mod_A']['state'], rows['quest:Mod_A']['problems']),
                             (T('state_quest_unavailable'), [T('problem_quest_unavailable')]))
            self.assertEqual(rows['bepinex:test.lib']['problems'], [])
            self.assertFalse(r['mods']['quest_available'])
            self.assertTrue(self.run_cmd('mods', 'disable', 'test.lib')['ok'], 'everything else works')

    def test_a_mod_for_another_game_version_says_so(self):
        TM.fake_game(self.game)
        a, = self.quest('Mod_Old', fits=False)
        self.install(a)
        row = self.rows()['quest:Mod_Old']
        self.assertEqual((row['state'], row['problems']),
                         ('made for another game version', ['Made for another game version (20261203O).']))

    def test_prepare_compiles_only_what_changed_and_places_the_modules(self):
        TM.fake_game(self.game)
        content = os.path.join(self.game, 'Content')
        a, b, c = self.quest('Mod_A', 'Mod_B', 'Mod_C')
        self.install(a, b, c)
        self.assertFalse(self.run_cmd('status')['mods']['pending'], 'mods off: nothing to prepare')
        self.on()
        r = self.run_cmd('status')
        self.assertTrue(r['mods']['pending'])
        self.assertEqual(self.rows()['quest:Mod_A']['state'], T('state_prepare'))
        r = self.run_cmd('mods', 'prepare')
        self.assertTrue(r['ok'], self.events)
        self.assertEqual((r['modules'], r['compiled']), (3, True))
        q = os.path.join(self.mods, 'quest')
        self.assertEqual(self.imp.compiles, [[os.path.join(q, n + '.h3mod') for n in ('Mod_A', 'Mod_B', 'Mod_C')]])
        self.assertEqual(sorted(os.listdir(content)), ['footlong.base.hdog', 'mod_Mod_A.hdog', 'mod_Mod_B.hdog', 'mod_Mod_C.hdog'])
        self.assertFalse(r['mods']['pending'])
        self.assertEqual([x['state'] for x in r['items']], ['', '', ''])
        self.assertTrue(any(e['e'] == 'progress' and 'Compiling' in e['text'] for e in self.events))
        # nothing changed: nothing compiled or copied again
        r = self.run_cmd('mods', 'prepare')
        self.assertEqual((r['compiled'], len(self.imp.compiles)), (False, 1))
        # one off: the others compiled again, its module taken out of the game
        self.run_cmd('mods', 'disable', 'Mod_B')
        self.assertTrue(self.run_cmd('status')['mods']['pending'])
        MM.prepare(self.data)
        self.assertEqual(self.imp.compiles[-1], [os.path.join(q, 'Mod_A.h3mod'), os.path.join(q, 'Mod_C.h3mod')])
        self.assertEqual(sorted(os.listdir(content)), ['footlong.base.hdog', 'mod_Mod_A.hdog', 'mod_Mod_C.hdog'])
        # the game rebuilt (its folder made again, the same build): placed again from what was compiled
        shutil.rmtree(self.game)
        TM.fake_game(self.game)
        self.assertFalse(self.run_cmd('status')['mods']['pending'], 'placing is quick: not pending')
        MM.prepare(self.data)
        self.assertEqual(len(self.imp.compiles), 2)
        self.assertEqual(sorted(os.listdir(content)), ['footlong.base.hdog', 'mod_Mod_A.hdog', 'mod_Mod_C.hdog'])
        # another game build: compiled again
        TH.put(os.path.join(self.game, 'rl_build_stamp.json'), b'{"release_id": "next"}')
        self.assertTrue(self.run_cmd('status')['mods']['pending'])
        MM.prepare(self.data)
        self.assertEqual(len(self.imp.compiles), 3)
        # mods off: the modules leave the game at once; the compiled ones stay for later
        self.run_cmd('mods', 'off')
        self.assertEqual(os.listdir(content), ['footlong.base.hdog'])
        self.assertTrue(os.path.isfile(os.path.join(q, 'compiled', 'mod_Mod_A.hdog')))
        self.on()
        MM.prepare(self.data)
        self.assertEqual(len(self.imp.compiles), 3, 'on again: nothing to compile')
        self.assertEqual(len(os.listdir(content)), 3)
        # all off: none left in the game
        for m in ('Mod_A', 'Mod_C'):
            self.run_cmd('mods', 'disable', m)
        MM.prepare(self.data)
        self.assertEqual(os.listdir(content), ['footlong.base.hdog'])

    def test_a_mod_that_does_not_compile_and_a_module_name_of_the_game(self):
        TM.fake_game(self.game)
        content = os.path.join(self.game, 'Content')
        a, = self.quest('Mod_A')
        bad, = self.quest('Mod_Bad', broken=True)
        self.install(a, bad)
        self.on()
        TH.put(os.path.join(content, 'mod_Mod_A.hdog'), b'HDOG\0 the game\'s own')
        r = self.run_cmd('mods', 'prepare')
        self.assertFalse(r['ok'])
        self.assertEqual(r['lines'], [T('prepare_module_clash', module='mod_Mod_A.hdog'),
                                      T('prepare_mod_failed', name='Mod_Bad', why='It could not be compiled.')])
        self.assertEqual(TH.rd(os.path.join(content, 'mod_Mod_A.hdog')), b'HDOG\0 the game\'s own', 'never written over')
        rows = {x['id']: x for x in r['items']}
        self.assertEqual((rows['quest:Mod_Bad']['state'], rows['quest:Mod_Bad']['problems']),
                         ('it could not be compiled', ['It could not be compiled.']))
        self.run_cmd('mods', 'off')
        self.assertTrue(os.path.isfile(os.path.join(content, 'mod_Mod_A.hdog')), 'not ours: not removed either')

    def test_an_importer_with_place_and_a_cache_is_used_so(self):
        self.imp = PlacingImporter()
        TM.fake_game(self.game)
        content = os.path.join(self.game, 'Content')
        self.install(*self.quest('Mod_A', 'Mod_B'))
        self.on()
        r = self.run_cmd('mods', 'prepare')
        self.assertTrue(r['ok'], self.events)
        self.assertEqual(self.imp.caches, [os.path.join(self.mods, 'quest', 'cache')], 'its cache is kept apart')
        self.assertEqual(sorted(os.listdir(content)), ['footlong.base.hdog', 'mod_Mod_A.hdog', 'mod_Mod_B.hdog'])
        self.assertEqual(self.imp.placings, 1)
        # place() refuses what was compiled (other content than the key shows): compiled again once, then placed
        self.imp.refuse = 1
        got = MM.prepare(self.data)
        self.assertTrue(got['ok'], got)
        self.assertEqual((len(self.imp.compiles), self.imp.placings), (2, 3))
        self.assertEqual(len(os.listdir(content)), 3)
        # refused again right after a compile: said, and nothing placed
        self.imp.refuse = 2
        got = MM.prepare(self.data)
        self.assertFalse(got['ok'])
        self.assertEqual(got['quest']['problems'], ['The Quest mods were compiled for other game content: compile them again.'])
        self.assertEqual(os.listdir(content), ['footlong.base.hdog'])
        # mods off: its unplace() takes them out
        MM.prepare(self.data)
        self.assertEqual(len(os.listdir(content)), 3)
        self.run_cmd('mods', 'off')
        self.assertEqual(os.listdir(content), ['footlong.base.hdog'])
        self.assertGreaterEqual(self.imp.unplacings, 1)

    def test_an_importer_that_fails_never_stops_a_start(self):
        TM.fake_game(self.game)
        self.install(*self.quest('Mod_A'))
        self.on()

        def boom(*a, **k):
            raise RuntimeError('broken importer')
        self.imp.compile = boom
        got = MM.prepare(self.data)
        self.assertFalse(got['ok'])
        self.assertIn('RuntimeError: broken importer', got['quest']['problems'][0])
        self.assertEqual(got['args'][:2], ['--doorstop-enabled', 'true'], 'BepInEx still starts')

    def test_a_zip_of_quest_mods(self):
        z = os.path.join(self.files, 'pack.zip')
        os.makedirs(self.files, exist_ok=True)
        with zipfile.ZipFile(z, 'w') as zz:
            for n in ('Mod_A', 'Mod_B'):
                zz.write(h3mod(os.path.join(self.tmp, 'q', n + '.h3mod'), n), f'pack/{n}.h3mod')
            zz.writestr('pack/README.txt', 'read me')
        r = self.install(z)
        self.assertEqual(r['installed'], ['quest:Mod_A', 'quest:Mod_B'])

    def test_a_prebuilt_module(self):
        r = self.install(self.put('Extra_Module.hdog', b'HDOG\0 prebuilt'))
        self.assertEqual(r['lines'], [T('installed', name='Extra_Module')])
        row = self.rows()['quest:Extra_Module']
        self.assertEqual((row['type'], row['version'], row['files']), ('hdog', None, ['quest/Extra_Module.hdog']))


# ------------------------------------------------------------------------------------------------- the start, the zip
class OrderOptionsTest(ModmanTest):
    """Quest mods: the load order, the options, and what the compile says (warnings, conflicts)"""
    LOOT = [{'id': 'loot', 'name': 'Loot drops', 'description': 'Adds it to loot tables.'},
            {'id': 'patrols', 'name': 'Patrols carry it'},
            {'id': 'broken', 'name': 'Broken one', 'available': False, 'reason': 'It changes nothing.'}]

    def quest(self, *names, **kw):
        return [h3mod(os.path.join(self.files, n + '.h3mod'), n, **kw) for n in names]

    def order(self):
        return [r['id'] for r in MM.list_mods(self.data) if r['kind'] == 'quest']

    def test_the_order_moves_and_is_the_compile_order(self):
        TM.fake_game(self.game)
        self.install(*self.quest('Mod_A', 'Mod_B', 'Mod_C'), self.put('Lib.dll', F.lib()))
        self.on()
        MM.prepare(self.data)
        rows = self.rows()
        self.assertEqual([(rows[i]['position'], rows[i]['can_up'], rows[i]['can_down']) for i in self.order()],
                         [(0, False, True), (1, True, True), (2, True, False)])
        self.assertEqual((rows['bepinex:test.lib']['can_up'], rows['bepinex:test.lib']['can_down']), (False, False))
        r = self.run_cmd('mods', 'move', 'Mod_C', 'up')
        self.assertEqual((r['ok'], r['lines']), (True, [T('moved_up', name='Mod_C')]))
        self.assertEqual(self.order(), ['quest:Mod_A', 'quest:Mod_C', 'quest:Mod_B'])
        self.assertTrue(r['mods']['pending'], 'a new order compiles again')
        self.assertEqual(self.rows()['quest:Mod_B']['state'], T('state_prepare'))
        self.assertEqual(self.run_cmd('mods', 'move', 'Mod_A', 'up')['lines'], [T('at_top', name='Mod_A')])
        self.assertEqual(self.run_cmd('mods', 'move', 'Mod_B', 'down')['lines'], [T('at_bottom', name='Mod_B')])
        r = self.run_cmd('mods', 'move', 'test.lib', 'up')
        self.assertEqual((r['ok'], r['lines']), (False, [T('no_order')]))
        self.assertFalse(self.run_cmd('mods', 'move', 'Mod_A', 'sideways')['ok'])
        # an off mod keeps its place; the compile gets the enabled ones in the list's order
        self.run_cmd('mods', 'disable', 'Mod_C')
        self.run_cmd('mods', 'move', 'Mod_B', 'up')
        self.assertEqual(self.order(), ['quest:Mod_A', 'quest:Mod_B', 'quest:Mod_C'])
        self.run_cmd('mods', 'enable', 'Mod_C')
        self.run_cmd('mods', 'move', 'Mod_A', 'down')
        MM.prepare(self.data)
        q = os.path.join(self.mods, 'quest')
        self.assertEqual(self.imp.compiles[-1], [os.path.join(q, n + '.h3mod') for n in ('Mod_B', 'Mod_A', 'Mod_C')])
        # kept in the state: a new RETUBED reads it as it was
        self.assertEqual(M.state(self.data)['quest']['order'], ['Mod_B', 'Mod_A', 'Mod_C'])

    def test_options_are_kept_per_mod_and_compiled(self):
        TM.fake_game(self.game)
        a, = self.quest('Mod_Saber', options=self.LOOT, unfit_options=['patrols'])
        b, = self.quest('Mod_Plain')
        self.install(a, b)
        self.on()
        row = self.rows()['quest:Mod_Saber']
        self.assertEqual([(o['id'], o['name'], o['on'], o['available'], o['why']) for o in row['options']],
                         [('loot', 'Loot drops', False, True, ''), ('patrols', 'Patrols carry it', False, True,
                          'That item is not in this game build.'), ('broken', 'Broken one', False, False, 'It changes nothing.')],
                         'every option starts off, as on the Quest')
        self.assertEqual(row['options'][0]['description'], 'Adds it to loot tables.')
        self.assertEqual(self.rows()['quest:Mod_Plain']['options'], [])
        MM.prepare(self.data)
        self.assertEqual(self.imp.chosen[-1][os.path.join(self.mods, 'quest', 'Mod_Saber.h3mod')], [])
        r = self.run_cmd('mods', 'option', 'Mod_Saber', 'loot', 'on')
        self.assertEqual((r['ok'], r['lines']), (True, [T('option_on', option='Loot drops', name='Mod_Saber')]))
        self.assertTrue(r['mods']['pending'], 'an option compiles again')
        MM.prepare(self.data)
        self.assertEqual(self.imp.chosen[-1][os.path.join(self.mods, 'quest', 'Mod_Saber.h3mod')], ['loot'])
        # kept while the mod is off; ticking an option of a mod that is off turns it on, as on the Quest
        self.run_cmd('mods', 'disable', 'Mod_Saber')
        self.run_cmd('mods', 'enable', 'Mod_Saber')
        self.assertTrue(self.rows()['quest:Mod_Saber']['options'][0]['on'])
        self.run_cmd('mods', 'disable', 'Mod_Saber')
        r = self.run_cmd('mods', 'option', 'Mod_Saber', 'Patrols carry it', 'on')
        self.assertEqual(r['lines'], [T('option_on_mod_on', option='Patrols carry it', name='Mod_Saber')])
        self.assertTrue(self.rows()['quest:Mod_Saber']['enabled'])
        self.assertEqual(self.run_cmd('mods', 'option', 'Mod_Saber', 'loot', 'off')['lines'],
                         [T('option_off', option='Loot drops', name='Mod_Saber')])
        self.assertEqual(M.state(self.data)['quest']['mods']['Mod_Saber']['options'], ['patrols'])
        # refused: an option that cannot be used, one the mod does not have, a BepInEx plugin
        r = self.run_cmd('mods', 'option', 'Mod_Saber', 'broken', 'on')
        self.assertEqual((r['ok'], r['lines']), (False, [T('option_unavailable', option='Broken one', name='Mod_Saber',
                                                           why='It changes nothing.')]))
        self.assertEqual(self.run_cmd('mods', 'option', 'Mod_Saber', 'nope', 'on')['lines'],
                         [T('option_unknown', option='nope', name='Mod_Saber')])
        self.install(self.put('Lib.dll', F.lib()))
        self.assertEqual(self.run_cmd('mods', 'option', 'test.lib', 'x', 'on')['lines'], [T('no_options')])
        self.assertFalse(self.run_cmd('mods', 'option', 'Mod_Saber', 'loot')['ok'])
        # an update keeps the options that are still there and says which are gone
        h3mod(a, 'Mod_Saber', version=3, options=[{'id': 'loot', 'name': 'Loot drops'}])
        self.run_cmd('mods', 'option', 'Mod_Saber', 'loot', 'on')
        r = self.install(a)
        self.assertEqual(r['lines'], [T('updated_from_to', name='Mod_Saber', old='v2', new='v3')
                                      + T('options_dropped', names='Patrols carry it')])
        self.assertEqual([(o['id'], o['on']) for o in self.rows()['quest:Mod_Saber']['options']], [('loot', True)])
        # uninstalled: its options go with it; installed again it starts as on the Quest
        self.run_cmd('mods', 'uninstall', 'Mod_Saber')
        self.assertNotIn('Mod_Saber', M.state(self.data)['quest']['mods'])
        self.install(a)
        self.assertEqual([(o['id'], o['on']) for o in self.rows()['quest:Mod_Saber']['options']], [('loot', False)])

    def test_options_of_a_mod_installed_before_options_are_read_once(self):
        a, = self.quest('Mod_Old', options=self.LOOT[:1])
        self.install(a)
        st = M.state(self.data)
        for k in ('option_defs', 'options'):
            del st['quest']['mods']['Mod_Old'][k]
        M.save_state(self.data, quest=st['quest'])
        self.assertEqual([o['id'] for o in self.rows()['quest:Mod_Old']['options']], ['loot'])
        self.assertEqual(M.state(self.data)['quest']['mods']['Mod_Old']['options'], [])

    def test_warnings_and_conflicts_show_on_the_mods_and_never_stop_them(self):
        TM.fake_game(self.game)
        self.install(*self.quest('Mod_TestA', sets='_massGrams', warn='The recipe names an icon its bundle does not have.'),
                     *self.quest('Mod_TestB', sets='_massGrams'), *self.quest('Mod_Shy', shared=True))
        self.on()
        r = self.run_cmd('mods', 'prepare')
        self.assertTrue(r['ok'], self.events)
        rows = {x['id']: x for x in r['items']}
        a, b, shy = rows['quest:Mod_TestA'], rows['quest:Mod_TestB'], rows['quest:Mod_Shy']
        said = 'Mod_TestB and Mod_TestA both set _massGrams: Mod_TestB wins.'
        self.assertEqual((a['state'], a['conflicts']), (T('state_overridden', name='Mod_TestB'), [said]))
        self.assertEqual(a['warnings'], [T('warning', text='The recipe names an icon its bundle does not have.')])
        self.assertEqual((b['state'], b['conflicts'], b['warnings']), ('', [said], []), 'the winner says it too, quietly')
        self.assertEqual((shy['state'], shy['conflicts']), ('', []), 'shared things are normal: not shown')
        # the other order: the other one wins
        self.run_cmd('mods', 'move', 'Mod_TestA', 'down')
        MM.prepare(self.data)
        rows = self.rows()
        self.assertEqual(rows['quest:Mod_TestB']['state'], T('state_overridden', name='Mod_TestA'))
        self.assertEqual(rows['quest:Mod_TestA']['state'], T('state_warning'))
        # what the compile says is only shown while it is what was compiled
        self.run_cmd('mods', 'move', 'Mod_TestA', 'up')
        rows = self.rows()
        self.assertEqual((rows['quest:Mod_TestA']['conflicts'], rows['quest:Mod_TestA']['state']), ([], T('state_prepare')))

    def test_the_real_importer_takes_the_options_and_the_order(self):
        """the adapter against recomp/h3mod.py itself, as far as it goes without game content"""
        sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..')))
        try:
            import h3mod
        except Exception:  # noqa: BLE001
            self.skipTest('recomp/h3mod.py is not here')
        p = os.path.join(self.files, 'Opt.h3mod')
        os.makedirs(self.files, exist_ok=True)
        with zipfile.ZipFile(p, 'w') as z:
            z.writestr('mod.json', json.dumps({'format': 2, 'id': 'Mod_Opt', 'name': 'Opt', 'version': 4, 'core': {},
                                               'options': [{'id': 'loot', 'name': 'Loot', 'default': True, 'core': {}}]}))
        opts = MM.adapt_options(h3mod.inspect(p))
        self.assertEqual([(o['id'], o['name'], o['default'], o['available']) for o in opts], [('loot', 'Loot', False, True)])
        spec = getattr(h3mod, '_mod_spec', None)          # how compile() reads one item of its list
        if spec:
            self.assertEqual(spec(MM.compile_item(p, ['loot'])), (p, ['loot']))


class StartTest(ModmanTest):
    def test_the_game_start_places_quest_mods_and_names_bepinex(self):
        TM.fake_game(self.game)
        self.install(*[h3mod(os.path.join(self.files, n + '.h3mod'), n) for n in ('Mod_A',)], self.put('Lib.dll', F.lib()))
        cmd, handed = self.play()
        self.assertEqual(handed, [], 'mods off: as before')
        self.assertEqual(os.listdir(os.path.join(self.game, 'Content')), ['footlong.base.hdog'])
        self.on()
        cmd, handed = self.play()
        self.assertEqual(handed[:3], ['--', '--doorstop-enabled', 'true'])
        self.assertTrue(os.path.isfile(os.path.join(self.game, 'Content', 'mod_Mod_A.hdog')))
        log = sorted(glob.glob(os.path.join(self.data, 'logs', 'play_*.log')))[-1]
        self.assertIn('Quest mods: compiled into 1 module file(s)', TH.rd(log).decode())

    def test_the_logs_zip_lists_the_mods(self):
        out = os.path.join(self.tmp, 'sent', 'logs.zip')
        self.on()
        self.install(h3mod(os.path.join(self.files, 'Mod_A.h3mod'), 'Mod_A'), self.put('Alpha.dll', F.alpha()))
        self.run_cmd('mods', 'disable', 'Mod_A')
        with mock.patch.object(H, 'locallow_dir', lambda: os.path.join(self.tmp, 'LocalLow')):
            self.assertTrue(self.run_cmd('logs', '--out', out)['ok'], self.events)
        with zipfile.ZipFile(out) as z:
            about = z.read('about.txt').decode()
        self.assertIn('Mods installed: 3 (2 on; 2 BepInEx, 1 Quest; Quest mods available in this version)', about)
        self.assertIn('    [on] BepInEx: Alpha v1.2.3 (bepinex:test.alpha) - ' + T('problem_missing_dep', dep='test.lib'), about)
        self.assertIn('    [off] Quest: Mod_A v2 (quest:Mod_A)', about)
        self.assertIn('Plugin files in mods\\BepInEx\\plugins: 1', about)

    def test_ids_are_found_by_their_short_form_and_unknown_ones_are_said(self):
        self.install(self.put('Lib.dll', F.lib()), h3mod(os.path.join(self.files, 'Lib.h3mod'), 'test.lib'))
        r = self.run_cmd('mods', 'disable', 'test.lib')
        self.assertFalse(r['ok'])
        self.assertEqual(r['lines'], [T('id_ambiguous', id='test.lib', choices='bepinex:test.lib or quest:test.lib')])
        self.assertTrue(self.run_cmd('mods', 'disable', 'quest:test.lib')['ok'])
        self.assertEqual(self.run_cmd('mods', 'enable', 'nope')['lines'], [T('id_unknown', id='nope')])
        self.assertFalse(self.run_cmd('mods', 'enable')['ok'])


if __name__ == '__main__':
    unittest.main()
