"""The mod browser (recomp/release/modbrowse.py) and its gui.py commands: the list of mods, read and installed.

The network is a fake here (FakeNet: the list and the release files, by address); no test touches the network. The
mods are small .NET assemblies made by modman_fixtures.py, and Quest mods for the stand-in importer of test_modman.py.
The list's entries are built here, after the examples of the RETUBED-Mods repository.

    python -m unittest recomp.tests.test_modbrowse
"""
import hashlib
import io
import json
import os
import sys
import unittest
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'release')))
import gui as G  # noqa: E402
import modbrowse as MB  # noqa: E402
import modman as MM  # noqa: E402
from modman import T  # noqa: E402
import modupdate as MU  # noqa: E402
import modman_fixtures as F  # noqa: E402
import test_modman as TMM  # noqa: E402

LIB, MOD, QUEST = 'example.author.examplelib', 'example.author.examplemod', 'Mod_ExampleQuest'
AT = '@'                                            # user info in an address (kept apart: it is no e-mail address)
HERE_VERSION, BUILD = '0.2.20', 'v200584'          # this RETUBED and the game build of the tests (test_first_run.py)


class Headers(dict):
    def get(self, k, default=None):
        for key, v in self.items():
            if key.lower() == k.lower():
                return v
        return default


class FakeNet:
    """addresses -> answers: (status, headers, body bytes) or a function of the request headers giving one"""
    def __init__(self):
        self.routes, self.calls, self.reads = {}, [], []

    def open(self, url, headers, timeout=20):
        if not url.lower().startswith('https://'):
            raise MU.Blocked(url)
        self.calls.append((url, dict(headers)))
        got = self.routes.get(url)
        if got is None:
            raise OSError('no route to ' + url)
        if callable(got):
            got = got(headers)
        status, hdrs, body = got
        net = self

        class Body(io.BytesIO):
            def read(self, n=-1):
                b = super().read(n)
                net.reads.append((url, len(b)))
                return b
        return MU.Response(status, Headers(hdrs), Body(body), url)

    def urls(self):
        return [c[0] for c in self.calls]


def rd(path):
    with open(path, 'rb') as f:
        return f.read()


def mod_zip(path, guid, version, name, deps=()):
    """a BepInEx mod's zip: manifest.json and its plugin"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('manifest.json', json.dumps({'name': name, 'version_number': version, 'description': name + '.',
                                                'dependencies': []}))
        z.writestr(name + '.dll', F.plugin(name, guid, version=version, deps=list(deps)))
    return path


class ModBrowseTest(TMM.ModmanTest):
    def setUp(self):
        super().setUp()
        self.net = FakeNet()
        p = mock.patch.object(MB, 'NET', self.net)
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(G, 'release_here', lambda: {'version': HERE_VERSION})
        p.start()
        self.addCleanup(p.stop)
        os.environ.pop(MB.INDEX_ENV, None)
        self.on()
        self.blobs = {}
        self.lib_v1 = self.version('ExampleLib.dll', F.plugin('ExampleLib', LIB, version='1.0.0'), '1.0.0', 'example-lib')
        self.mod_v1 = self.version('ExampleAuthor-Example_Mod-1.0.0.zip',
                                   self.zipped_mod(MOD, '1.0.0', 'Example_Mod', deps=[LIB]), '1.0.0', 'example-mod')
        self.mod_v11 = self.version('ExampleAuthor-Example_Mod-1.1.0.zip',
                                    self.zipped_mod(MOD, '1.1.0', 'Example_Mod', deps=[LIB]), '1.1.0', 'example-mod',
                                    deps=[{'id': LIB, 'min_version': '1.0.0'}])
        qp = TMM.h3mod(os.path.join(self.tmp, 'gh', 'ExampleQuest.h3mod'), QUEST, name='Example Quest Mod', version=3)
        self.quest_v3 = self.version('ExampleQuest.h3mod', rd(qp), '3', 'example-quest-mod')
        self.mods = [
            self.entry(LIB, 'bepinex', 'Example Library', [self.lib_v1], tags=['library'],
                       description='Shared code that Example Mod needs.'),
            self.entry(MOD, 'bepinex', 'Example Mod', [self.mod_v11, self.mod_v1], tags=['tools'],
                       description='Adds a button to the Hub that writes a line to the log.'),
            self.entry(QUEST, 'h3mod', 'Example Quest Mod', [self.quest_v3], tags=['weapons'],
                       description='Adds a blue copy of the starter pistol to the VendO.'),
        ]
        self.publish()

    # ---- the stand-in network
    def zipped_mod(self, guid, version, name, deps=()):
        return rd(mod_zip(os.path.join(self.tmp, 'gh', f'{name}-{version}.zip'), guid, version, name, deps))

    def version(self, file, blob, ver, repo, deps=(), retubed_min='0.2.14', builds=(BUILD,), redirect=True, **over):
        url = f'https://github.com/example/{repo}/releases/download/v{ver}/{file}'
        v = {'version': ver, 'url': url, 'file': file, 'size': len(blob), 'sha256': hashlib.sha256(blob).hexdigest(),
             'game_builds': list(builds), 'retubed_min': retubed_min, 'dependencies': list(deps)}
        v.update(over)
        self.serve_file(url, blob, redirect)
        return v

    def serve_file(self, url, blob, redirect=True):
        if redirect:
            cdn = 'https://release-assets.githubusercontent.com/x/' + url.rsplit('/', 1)[1]
            self.net.routes[url] = (302, {'Location': cdn}, b'')
            self.net.routes[cdn] = (200, {}, blob)
        else:
            self.net.routes[url] = (200, {}, blob)

    def entry(self, mid, kind, name, versions, **over):
        e = {'id': mid, 'kind': kind, 'name': name, 'author': 'example.author', 'description': name + '.',
             'home': f'https://github.com/example/{mid}', 'license': 'MIT',
             'picture': 'https://raw.githubusercontent.com/example/x/main/picture.png', 'tags': [], 'provides': [],
             'versions': versions}
        e.update(over)
        return e

    def publish(self, doc=None, raw=None, status=200):
        body = raw if raw is not None else json.dumps(doc if doc is not None else {'format': 1, 'mods': self.mods}).encode()
        etag = '"' + hashlib.sha256(body).hexdigest()[:12] + '"'

        def answer(headers):
            if headers.get('If-None-Match') == etag:
                return 304, {'ETag': etag}, b''
            return status, {'ETag': etag}, body
        self.net.routes[MB.INDEX_URL] = answer

    def look(self, fetch_now=True, here=HERE_VERSION, running=False):
        return MB.view(self.data, fetch_now=fetch_now, here=here, build=BUILD, running=running)

    def items(self, **kw):
        return {i['id']: i for i in self.look(**kw)['items']}

    def put_in(self, mid, here=HERE_VERSION, running=False):
        return MB.install(self.data, mid, here=here, build=BUILD, running=running)

    def ids(self):
        return {r['id']: r for r in MM.list_mods(self.data)}

    def leftovers(self):
        d = MB.downloads_dir(self.data)
        return [os.path.join(dp, f) for dp, _, fns in os.walk(d) for f in fns] if os.path.isdir(d) else []


class ListTest(ModBrowseTest):
    def test_the_list_as_the_window_gets_it(self):
        v = self.look()
        self.assertEqual((v['state'], v['line'], v['left_out']), ('ok', '', 0))
        self.assertEqual([i['name'] for i in v['items']], ['Example Library', 'Example Mod', 'Example Quest Mod'])
        it = {i['id']: i for i in v['items']}[MOD]
        self.assertEqual((it['version'], it['action'], it['state'], it['problem'], it['installed']),
                         ('1.1.0', 'install', '', False, None))
        self.assertEqual((it['kind'], it['license'], it['tags'], it['home']),
                         ('bepinex', 'MIT', ['tools'], f'https://github.com/example/{MOD}'))
        self.assertEqual(it['needs'], ['Example Library 1.0.0'])
        self.assertEqual((it['tested'], it['untested']), (T('browse_tested', build=BUILD), False))
        self.assertNotIn('picture', it)                       # pictures are not shown in this version
        json.dumps(v)

    def test_nothing_is_read_unless_the_list_is_opened(self):
        self.run_cmd('status')
        self.run_cmd('mods', 'list')
        self.assertEqual(self.net.calls, [])
        v = self.look(fetch_now=False)                         # no copy yet: nothing to show, nothing asked
        self.assertEqual((v['state'], self.net.calls), ('offline', []))

    def test_the_request_and_the_etag(self):
        self.look()
        url, headers = self.net.calls[0]
        self.assertEqual(url, MB.INDEX_URL)
        self.assertEqual(headers, {'User-Agent': MB.AGENT, 'Accept': 'application/json'})
        self.look()
        self.assertIn('If-None-Match', self.net.calls[1][1])
        self.assertEqual(len(self.items()), 3)                 # 304: the copy kept is the list
        cache = json.loads(rd(MB.cache_path(self.data)))
        self.assertEqual(cache['url'], MB.INDEX_URL)

    def test_another_address_for_tests(self):
        with mock.patch.dict(os.environ, {MB.INDEX_ENV: 'https://example.org/list.json'}):
            self.net.routes['https://example.org/list.json'] = self.net.routes[MB.INDEX_URL]
            self.assertEqual(len(self.items()), 3)
            self.assertEqual(self.net.calls[-1][0], 'https://example.org/list.json')
        with mock.patch.dict(os.environ, {MB.INDEX_ENV: 'http://example.org/list.json'}):
            self.assertEqual(self.look()['state'], 'offline')     # https only

    def test_offline_and_not_found(self):
        del self.net.routes[MB.INDEX_URL]
        v = self.look()
        self.assertEqual((v['state'], v['line'], v['items']), ('offline', T('browse_offline'), []))
        self.publish(status=404)
        self.assertEqual(self.look()['state'], 'offline')

    def test_a_redirect_of_the_list_only_to_its_own_hosts(self):
        self.net.routes[MB.INDEX_URL] = (302, {'Location': 'https://evil.example/index.json'}, b'')
        self.net.routes['https://evil.example/index.json'] = (200, {}, json.dumps({'format': 1, 'mods': self.mods}).encode())
        self.assertEqual(self.look()['state'], 'offline')
        self.assertNotIn('https://evil.example/index.json', self.net.urls())

    def test_a_damaged_or_huge_list(self):
        for raw in (b'{"format": 1, "mods": [', b'[1, 2]', b'"text"', b'\xff\xfe', b'[' * 100000 + b']' * 100000,
                    json.dumps({'format': 1, 'mods': 'x'}).encode(), json.dumps({'format': '1', 'mods': []}).encode(),
                    json.dumps({'format': True, 'mods': []}).encode(), json.dumps({'mods': []}).encode()):
            self.publish(raw=raw)
            v = self.look()
            self.assertEqual((v['state'], v['line'], v['items']), ('damaged', T('browse_damaged'), []), raw[:40])
        self.publish(raw=b'{"format": 1, "mods": [], "x": "' + b'a' * MB.MAX_INDEX + b'"}')
        self.assertEqual(self.look()['state'], 'damaged')
        self.assertLessEqual(max(n for u, n in self.net.reads if u == MB.INDEX_URL), MB.MAX_INDEX + 1)

    def test_a_format_this_version_does_not_know(self):
        self.publish({'format': 2, 'mods': self.mods})
        v = self.look()
        self.assertEqual((v['state'], v['line'], v['items']), ('format', T('browse_format'), []))
        r = self.put_in(MOD)
        self.assertEqual((r['ok'], r['lines']), (False, [T('browse_format')]))

    def test_an_empty_list(self):
        self.publish({'format': 1, 'mods': []})
        v = self.look()
        self.assertEqual((v['state'], v['line'], v['items']), ('empty', '', []))

    def test_unknown_fields_are_ignored(self):
        doc = {'format': 1, 'mods': [dict(self.mods[0], stars=5, versions=[dict(self.lib_v1, mirror='x')])],
               'generated': 'today'}
        self.publish(doc)
        self.assertEqual(list(self.items()), [LIB])

    def test_an_id_listed_twice_is_left_out(self):
        twin = dict(self.mods[0], name='Impostor')
        self.publish({'format': 1, 'mods': self.mods + [twin, dict(self.mods[2], id=QUEST.upper())]})
        v = self.look()
        self.assertEqual([i['id'] for i in v['items']], [MOD])
        self.assertEqual(v['left_out'], 4)
        self.assertEqual(self.put_in(LIB)['lines'], [T('browse_unknown', id=LIB)])

    def test_bad_entries_are_left_out_and_the_rest_shows(self):
        bad = []
        for k, val in (('id', '../evil'), ('id', 'a b'), ('id', '-x'), ('id', 'x' * 101), ('id', 5), ('kind', 'exe'),
                       ('name', ''), ('name', '\x00\x01'), ('name', 7), ('author', None), ('description', ['x']),
                       ('license', ''), ('versions', []), ('versions', 'x'), ('versions', [{}])):
            e = dict(self.mods[0], id='bad%d' % len(bad))
            e[k] = val
            bad.append(e)
        bad.append('not an entry')
        bad.append(None)
        self.publish({'format': 1, 'mods': bad + self.mods})
        v = self.look()
        self.assertEqual(sorted(i['id'] for i in v['items']), sorted([LIB, MOD, QUEST]))
        self.assertEqual(v['left_out'], len(bad))

    def test_bad_versions_are_left_out(self):
        lib = self.lib_v1
        bad = [
            dict(lib, version='1.0.0-beta'), dict(lib, version='v1'), dict(lib, version='1.2.3.4.5'), dict(lib, version=1),
            dict(lib, url='https://evil.example/example/example-lib/releases/download/v1.0.0/ExampleLib.dll'),
            dict(lib, url='http://github.com/example/example-lib/releases/download/v1.0.0/ExampleLib.dll'),
            dict(lib, url='https://github.com/example/example-lib/raw/main/ExampleLib.dll'),
            dict(lib, url=lib['url'] + '?x=1'), dict(lib, url=lib['url'] + '#x'),
            dict(lib, url='https://user' + AT + 'github.com/example/example-lib/releases/download/v1.0.0/ExampleLib.dll'),
            dict(lib, url='https://github.com:8443/example/example-lib/releases/download/v1.0.0/ExampleLib.dll'),
            dict(lib, url=lib['url'].replace('ExampleLib.dll', 'Other.dll')),
            dict(lib, file='Other.dll'), dict(lib, size=True), dict(lib, size=0), dict(lib, size=-1),
            dict(lib, size=MB.MAX_FILE + 1), dict(lib, size='8704'), dict(lib, sha256='A' * 64), dict(lib, sha256='0' * 63),
            dict(lib, game_builds=[]), dict(lib, game_builds=['200584']), dict(lib, game_builds='v200584'),
            dict(lib, retubed_min='0.2'), dict(lib, retubed_min=None), dict(lib, dependencies='x'),
            dict(lib, dependencies=[{'id': '../x'}]), dict(lib, dependencies=[{'id': 'a', 'min_version': 'new'}]),
            dict(lib, dependencies=[5]), dict(lib, dependencies=[{'id': 'a'}] * 31),
        ]
        for n, v in enumerate(bad):
            self.publish({'format': 1, 'mods': [dict(self.mods[0], versions=[v])]})
            self.assertEqual(self.look()['items'], [], n)
        # one good version among bad ones is enough
        self.publish({'format': 1, 'mods': [dict(self.mods[0], versions=bad + [lib])]})
        self.assertEqual(self.items()[LIB]['version'], '1.0.0')

    def test_file_names_that_are_not_plain_names(self):
        blob = F.plugin('ExampleLib', LIB)
        for name in ('../ExampleLib.dll', '..\\ExampleLib.dll', 'sub/ExampleLib.dll', 'sub\\ExampleLib.dll',
                     'C:ExampleLib.dll', 'C:' + '\\x\\ExampleLib.dll', 'ExampleLib.dll:stream', 'CON.dll', 'nul.zip',
                     'ExampleLib.exe', 'ExampleLib.dll.', 'ExampleLib.dll ', 'ExampleLib.h3mod', '', '.dll\n',
                     'footlong.base.hdog', 'footlong.preorder_meta.hdog', 'a' * 121 + '.dll', 'Ex\u202eLib.dll', None):
            v = self.version('x.dll', blob, '1.0.0', 'example-lib')
            v['file'] = name
            if isinstance(name, str):
                v['url'] = v['url'].rsplit('/', 1)[0] + '/' + name.replace('\\', '%5C').replace('\n', '%0A')
            self.publish({'format': 1, 'mods': [dict(self.mods[0], versions=[v])]})
            self.assertEqual(self.look()['items'], [], repr(name))
        # a Quest mod's file is a Quest mod's (or a zip), a BepInEx mod's a .dll or a .zip
        self.publish({'format': 1, 'mods': [dict(self.mods[2], kind='bepinex')]})
        self.assertEqual(self.look()['items'], [])

    def test_texts_are_plain_and_short(self):
        e = dict(self.mods[0], name='**Bold**\u202e \x07Lib', author='<b>me</b>\r\nyou',
                 description='[Click here](https://evil.example) `now`\x1b[31m ' + 'x' * 400,
                 license='MIT\u200b', home='https://evil.example/x')
        self.publish({'format': 1, 'mods': [e]})
        it = self.items()[LIB]
        self.assertEqual(it['name'], 'Bold Lib')
        self.assertEqual(it['author'], '<b>me</b> you')        # shown as these characters, never as markup
        self.assertTrue(it['description'].startswith('Click here now [31m x'), it['description'])
        self.assertLessEqual(len(it['description']), 200)
        self.assertEqual(it['license'], 'MIT')
        self.assertIsNone(it['home'])                           # a home page off GitHub gets no link
        for t in (it['name'], it['author'], it['description'], it['license']):
            self.assertTrue(t.isprintable(), repr(t))

    def test_home_pages_only_on_github(self):
        for home, ok in (('https://github.com/example/x', True), ('http://github.com/example/x', False),
                         ('https://github.com.evil.example/x', False), ('https://gist.github.com/x', False),
                         ('https://x' + AT + 'github.com/a', False), ('https://github.com/a b', False),
                         ('javascript:alert(1)', False), ('https://github.com/' + 'a' * 600, False), (5, False)):
            self.publish({'format': 1, 'mods': [dict(self.mods[0], home=home)]})
            self.assertEqual(self.items()[LIB]['home'], home if ok else None, home)

    def test_tags_and_provides_are_filtered(self):
        self.publish({'format': 1, 'mods': [dict(self.mods[0], tags=['library', 'evil', 'tools', 'tools', 'audio', 'items'],
                                                 provides=['ok.guid', '../x'])]})
        self.assertEqual(self.items()[LIB]['tags'], ['library', 'tools', 'audio'])

    def test_a_version_for_a_newer_retubed(self):
        new = dict(self.mod_v11, version='2.0.0', retubed_min='0.3.0')
        self.publish({'format': 1, 'mods': [self.mods[0], dict(self.mods[1], versions=[new, self.mod_v11])]})
        it = self.items()[MOD]
        self.assertEqual((it['version'], it['action'], it['problem']), ('1.1.0', 'install', False))   # the newest it can use
        self.publish({'format': 1, 'mods': [self.mods[0], dict(self.mods[1], versions=[new, dict(new, version='1.9.0', retubed_min='9.0.0')])]})
        it = self.items()[MOD]
        self.assertEqual((it['action'], it['problem'], it['why']), (None, True, T('browse_needs_retubed', version='0.3.0')))
        self.assertEqual(it['state'], 'needs RETUBED 0.3.0 or newer')
        self.assertEqual(self.put_in(MOD)['lines'], [T('browse_needs_retubed', version='0.3.0')])
        self.assertEqual(self.ids().keys() & {'bepinex:' + MOD}, set())
        # this RETUBED's version unknown (a source tree): nothing is held back
        self.assertEqual(self.items(here=None)[MOD]['version'], '2.0.0')

    def test_another_game_build_is_said_and_does_not_block(self):
        self.publish({'format': 1, 'mods': [dict(self.mods[0], versions=[dict(self.lib_v1, game_builds=['v200599', 'v200596'])])]})
        it = self.items()[LIB]
        self.assertEqual((it['action'], it['untested'], it['tested']),
                         ('install', True, T('browse_untested', build='v200599', here=BUILD)))

    def test_the_game_running_is_said(self):
        v = self.look(running=True)
        self.assertEqual((v['state'], v['line'], v['running']), ('ok', T('browse_running'), True))


class InstallTest(ModBrowseTest):
    def test_a_mod_and_what_it_needs(self):
        self.look()
        before = len(self.net.calls)
        r = self.put_in(MOD)
        self.assertTrue(r['ok'], r)
        self.assertEqual(r['ids'], ['bepinex:' + LIB, 'bepinex:' + MOD])
        self.assertEqual(len(r['lines']), 2)
        self.assertEqual(r['lines'][0], T('installed', name='ExampleLib v1.0.0'))
        rows = self.ids()
        self.assertEqual((rows['bepinex:' + MOD]['version'], rows['bepinex:' + LIB]['version']), ('1.1.0', '1.0.0'))
        # the copy the window showed was installed from: the list was not read again
        self.assertNotIn(MB.INDEX_URL, self.net.urls()[before:])
        self.assertEqual(self.leftovers(), [])
        its = self.items()
        self.assertEqual((its[MOD]['state'], its[MOD]['action'], its[MOD]['installed']),
                         (T('browse_state_installed'), None, '1.1.0'))
        self.assertEqual(self.put_in(MOD)['lines'], [T('browse_have', name='Example Mod')])

    def test_a_need_that_is_installed_already_is_not_installed_again(self):
        self.install(self.put('ExampleLib.dll', F.plugin('ExampleLib', LIB, version='1.2.0')))
        self.look()
        r = self.put_in(MOD)
        self.assertEqual(r['ids'], ['bepinex:' + MOD], r)
        self.assertEqual(self.ids()['bepinex:' + LIB]['version'], '1.2.0')

    def test_a_need_installed_but_too_old_is_updated_first(self):
        self.install(self.put('ExampleLib.dll', F.plugin('ExampleLib', LIB, version='0.9.0')))
        self.look()
        r = self.put_in(MOD)
        self.assertTrue(r['ok'], r)
        self.assertEqual(r['ids'], ['bepinex:' + LIB, 'bepinex:' + MOD])
        self.assertEqual(self.ids()['bepinex:' + LIB]['version'], '1.0.0')

    def test_a_need_by_a_guid_another_mod_provides(self):
        self.mods[0]['provides'] = ['example.author.libcore']
        self.mods[1]['versions'] = [dict(self.mod_v11, dependencies=[{'id': 'example.author.libcore', 'min_version': None}])]
        self.publish()
        it = self.items()[MOD]
        self.assertEqual((it['action'], it['needs']), ('install', ['Example Library']))
        self.assertEqual(self.put_in(MOD)['ids'], ['bepinex:' + LIB, 'bepinex:' + MOD])

    def test_a_quest_mod(self):
        self.look()
        r = self.put_in(QUEST)
        self.assertTrue(r['ok'], r)
        self.assertEqual(r['ids'], ['quest:' + QUEST])
        self.assertEqual(self.items()[QUEST]['state'], T('browse_state_installed'))

    def test_an_update_over_an_older_version(self):
        self.install(self.put('ExampleLib.dll', F.plugin('ExampleLib', LIB, version='1.0.0')))
        self.install(self.put('ExampleAuthor-Example_Mod-1.0.0.zip', self.zipped_mod(MOD, '1.0.0', 'Example_Mod', deps=[LIB])))
        it = self.items()[MOD]
        self.assertEqual((it['installed'], it['action'], it['state']), ('1.0.0', 'update', T('state_update', version='1.1.0')))
        r = self.put_in(MOD)
        self.assertTrue(r['ok'], r)
        self.assertEqual(r['lines'], [T('updated_from_to', name='Example Mod', old='v1.0.0', new='v1.1.0')])
        mods = [x for x in self.ids().values() if x.get('guid') == MOD]
        self.assertEqual([m['version'] for m in mods], ['1.1.0'])          # replaced, not beside it

    def test_a_newer_installed_version_is_left_alone(self):
        self.install(self.put('ExampleLib.dll', F.plugin('ExampleLib', LIB, version='3.0.0')))
        it = self.items()[LIB]
        self.assertEqual((it['installed'], it['action'], it['state']), ('3.0.0', None, T('browse_state_installed')))

    def test_a_wrong_hash(self):
        self.mods[0]['versions'] = [dict(self.lib_v1, sha256='0' * 64)]
        self.publish()
        self.look()
        r = self.put_in(MOD)
        self.assertEqual((r['ok'], r['lines'], r['code']), (False, [T('browse_damaged_file', name='Example Library')], 'damaged'))
        self.assertNotIn('bepinex:' + MOD, self.ids())             # nothing changed: the mod waits for what it needs
        self.assertNotIn('bepinex:' + LIB, self.ids())
        self.assertEqual(self.leftovers(), [])

    def test_a_wrong_size_and_a_body_larger_than_the_pin(self):
        blob = F.plugin('ExampleLib', LIB, version='1.0.0')
        for size in (len(blob) - 1, len(blob) + 1):
            self.mods[0]['versions'] = [dict(self.lib_v1, size=size)]
            self.publish()
            self.look()
            r = self.put_in(LIB)
            self.assertEqual((r['ok'], r['code']), (False, 'damaged'), size)
            self.assertEqual(self.leftovers(), [])
        # never more than the pin and one byte is read from the file
        self.net.reads.clear()
        self.serve_file(self.lib_v1['url'], blob + b'\0' * (5 << 20))
        self.mods[0]['versions'] = [self.lib_v1]
        self.publish()
        self.look()
        self.assertEqual(self.put_in(LIB)['code'], 'damaged')
        cdn = 'https://release-assets.githubusercontent.com/x/ExampleLib.dll'
        self.assertLessEqual(sum(n for u, n in self.net.reads if u == cdn), len(blob) + 1)
        self.assertNotIn('bepinex:' + LIB, self.ids())

    def test_a_redirect_to_another_host(self):
        self.net.routes[self.lib_v1['url']] = (302, {'Location': 'https://evil.example/ExampleLib.dll'}, b'')
        self.net.routes['https://evil.example/ExampleLib.dll'] = (200, {}, F.plugin('ExampleLib', LIB))
        self.look()
        r = self.put_in(MOD)
        self.assertEqual((r['ok'], r['lines']), (False, [T('browse_bad_address', name='Example Library')]))
        self.assertNotIn('https://evil.example/ExampleLib.dll', self.net.urls())
        for loc in ('http://github.com/x', '//evil.example/x', 'https://github.com' + AT + 'evil.example/x', ''):
            self.net.routes[self.lib_v1['url']] = (302, {'Location': loc}, b'')
            self.assertEqual(self.put_in(MOD)['code'], 'address', loc)
        self.assertEqual(self.ids().keys() & {'bepinex:' + LIB, 'bepinex:' + MOD}, set())

    def test_too_many_redirects(self):
        self.net.routes[self.lib_v1['url']] = (302, {'Location': self.lib_v1['url']}, b'')
        self.look()
        self.assertEqual(self.put_in(LIB)['code'], 'address')

    def test_a_download_that_does_not_work(self):
        del self.net.routes['https://release-assets.githubusercontent.com/x/ExampleLib.dll']
        self.look()
        r = self.put_in(MOD)
        self.assertEqual((r['ok'], r['lines']), (False, [T('browse_no_download', name='Example Library')]))
        self.net.routes[self.lib_v1['url']] = (404, {}, b'')
        self.assertEqual(self.put_in(MOD)['code'], 'offline')
        self.assertEqual(self.leftovers(), [])

    def test_a_need_that_is_not_in_the_list(self):
        self.publish({'format': 1, 'mods': self.mods[1:]})
        it = self.items()[MOD]
        self.assertEqual((it['problem'], it['action'], it['why'], it['state']),
                         (True, None, T('browse_dep_missing', id=LIB), 'needs ' + LIB))
        self.assertEqual(self.put_in(MOD)['lines'], [T('browse_dep_missing', id=LIB)])
        self.assertEqual(self.net.urls().count(self.mod_v11['url']), 0)        # nothing was downloaded

    def test_a_need_that_cannot_be_used(self):
        self.mods[0]['versions'] = [dict(self.lib_v1, retubed_min='0.9.0')]
        self.publish()
        it = self.items()[MOD]
        self.assertEqual(it['why'], T('browse_dep_blocked', name='Example Library'))
        self.assertEqual(self.items()[LIB]['why'], T('browse_needs_retubed', version='0.9.0'))
        self.assertEqual(self.put_in(MOD)['ok'], False)
        self.assertEqual(self.net.urls().count(self.mod_v11['url']), 0)

    def test_a_need_newer_than_the_list_has(self):
        self.mods[1]['versions'] = [dict(self.mod_v11, dependencies=[{'id': LIB, 'min_version': '2.0'}])]
        self.publish()
        self.assertEqual(self.items()[MOD]['why'], T('browse_dep_old', name='Example Library', version='2.0'))

    def test_a_loop_of_needs(self):
        self.mods[0]['versions'] = [dict(self.lib_v1, dependencies=[{'id': MOD, 'min_version': None}])]
        self.publish()
        its = self.items()
        self.assertEqual(its[MOD]['why'], T('problem_dep_loop', name='Example Library'))
        self.assertEqual(its[LIB]['why'], T('problem_dep_loop', name='Example Mod'))
        self.assertFalse(self.put_in(MOD)['ok'])
        self.assertEqual(self.ids().keys() & {'bepinex:' + LIB, 'bepinex:' + MOD}, set())
        # itself, and a loop further down
        self.mods[0]['versions'] = [dict(self.lib_v1, dependencies=[{'id': LIB, 'min_version': None}])]
        self.publish()
        its = self.items()
        self.assertEqual((its[LIB]['why'], its[MOD]['why']),
                         (T('problem_dep_self'), T('browse_dep_blocked', name='Example Library')))

    def test_nothing_while_the_game_runs(self):
        self.look()
        r = self.put_in(MOD, running=True)
        self.assertEqual((r['ok'], r['lines']), (False, [T('browse_running')]))
        self.assertNotIn('bepinex:' + MOD, self.ids())

    def test_the_install_checks_still_apply(self):
        # a file the list pins correctly, which the Mods page's own install refuses: BepInEx itself in a zip
        bad = io.BytesIO()
        with zipfile.ZipFile(bad, 'w') as z:
            z.writestr('BepInEx/core/BepInEx.dll', b'MZ')
            z.writestr('BepInEx/plugins/x.dll', F.plugin('X', 'x.y'))
        v = self.version('Bad-Mod-1.0.0.zip', bad.getvalue(), '1.0.0', 'bad')
        self.publish({'format': 1, 'mods': [self.entry('x.y', 'bepinex', 'Bad', [v])]})
        self.look()
        r = self.put_in('x.y')
        self.assertEqual((r['ok'], r['lines']), (False, [T('refuse_zip_bepinex', file='Bad-Mod-1.0.0.zip')]))
        self.assertEqual(self.leftovers(), [])

    def test_the_whole_list_through_files(self):
        """the stand-in the window's tests use: RETUBED_MOD_INDEX_FAKE, the network as files (modupdate.FileNet)"""
        folder = os.path.join(self.tmp, 'standin')
        os.makedirs(folder)
        routes = {}
        for url, got in self.net.routes.items():
            if callable(got):
                got = got({})
            status, hdrs, body = got
            name = None
            if body:
                name = hashlib.sha256(url.encode()).hexdigest()[:16]
                with open(os.path.join(folder, name), 'wb') as f:
                    f.write(body)
            routes[url] = [status, hdrs, name]
        with open(os.path.join(folder, 'routes.json'), 'w') as f:
            json.dump(routes, f)
        with mock.patch.dict(os.environ, {MB.FAKE_ENV: os.path.join(folder, 'routes.json')}):
            net = MB._net()
        self.assertIsInstance(net, MU.FileNet)
        with mock.patch.object(MB, 'NET', net):
            self.assertEqual(len(self.items()), 3)
            self.assertTrue(self.put_in(MOD)['ok'])


class GuiTest(ModBrowseTest):
    def test_the_commands(self):
        r = self.run_cmd('mods', 'browse')
        self.assertTrue(r['ok'], self.events)
        self.assertEqual(r['browse']['state'], 'ok')
        self.assertEqual(len(r['browse']['items']), 3)
        self.assertIn('count', r['mods'])
        r = self.run_cmd('mods', 'browse', 'install', MOD)
        self.assertTrue(r['ok'], self.events)
        self.assertEqual(r['installed'], ['bepinex:' + LIB, 'bepinex:' + MOD])
        self.assertIn('bepinex:' + MOD, [i['id'] for i in r['items']])
        self.assertEqual({i['id']: i['state'] for i in r['browse']['items']}[MOD], T('browse_state_installed'))
        self.assertTrue(any(e['e'] == 'progress' for e in self.events))
        r = self.run_cmd('mods', 'browse', 'install', 'no.such.mod')
        self.assertEqual((r['ok'], r['lines']), (False, [T('browse_unknown', id='no.such.mod')]))
        r = self.run_cmd('mods', 'browse', 'remove', MOD)
        self.assertFalse(r['ok'])

    def test_a_newer_retubed_is_needed(self):
        self.mods[0]['versions'] = [dict(self.lib_v1, retubed_min='0.2.21')]
        self.publish()
        r = self.run_cmd('mods', 'browse')
        self.assertEqual({i['id']: i['why'] for i in r['browse']['items']}[LIB], T('browse_needs_retubed', version='0.2.21'))

    def test_while_the_game_runs(self):
        with mock.patch.object(TMM.H, 'game_running', lambda: [(1, 'RETUBED.exe')]):
            r = self.run_cmd('mods', 'browse')
            self.assertEqual((r['browse']['running'], r['browse']['line']), (True, T('browse_running')))
            r = self.run_cmd('mods', 'browse', 'install', MOD)
            self.assertEqual((r['ok'], r['lines']), (False, [T('browse_running')]))

    def test_offline(self):
        self.net.routes.clear()
        r = self.run_cmd('mods', 'browse')
        self.assertEqual((r['ok'], r['browse']['state'], r['browse']['line']), (True, 'offline', T('browse_offline')))
        r = self.run_cmd('mods', 'browse', 'install', MOD)
        self.assertEqual((r['ok'], r['lines']), (False, [T('browse_offline')]))


if __name__ == '__main__':
    unittest.main()
