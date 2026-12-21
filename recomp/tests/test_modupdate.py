"""Mod updates from a mod's own GitHub repository (recomp/release/modupdate.py) and their gui.py commands.

GitHub is a fake here (FakeNet: the API's answers and the release files, by address); no test touches the network.
The mods are small .NET assemblies made by modman_fixtures.py, zipped as `tubekit.py package` zips them.

    python -m unittest recomp.tests.test_modupdate
"""
import hashlib
import io
import json
import os
import sys
import time
import unittest
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'release')))
import modman as MM  # noqa: E402
from modman import T  # noqa: E402
import modupdate as MU  # noqa: E402
import mods as M  # noqa: E402
import update as U  # noqa: E402
import modman_fixtures as F  # noqa: E402
import test_modman as TMM  # noqa: E402

REPO = 'TimBuckrue/F45-Redux'
GUID = 'h3vr2.f45redux'
API_LATEST = f'https://api.github.com/repos/{REPO}/releases/latest'


class Headers(dict):
    def get(self, k, default=None):
        for key, v in self.items():
            if key.lower() == k.lower():
                return v
        return default


class FakeNet:
    """addresses -> answers: (status, headers, body bytes) or a function of the request headers giving one"""
    def __init__(self):
        self.routes, self.calls = {}, []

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
        return MU.Response(status, Headers(hdrs), io.BytesIO(body), url)

    def api_calls(self):
        return [c for c in self.calls if c[0].startswith('https://api.github.com/')]


def mod_zip(path, version, guid=GUID, repo=REPO, deps=(), name='F45-Redux', extra=None, man_version=None,
            plugin_version=None, man_extra=None):
    """a mod's zip as `tubekit.py package` makes it: manifest.json (with "github"), the plugin DLL, the README"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    man = {'name': name, 'version_number': man_version or version, 'description': 'Ranges.', 'dependencies': []}
    if repo is not None:
        man['github'] = repo
    man.update(man_extra or {})
    dll = F.plugin('F45Redux', guid, version=plugin_version or version, deps=list(deps))
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('manifest.json', json.dumps(man))
        z.writestr('F45Redux.dll', dll)
        z.writestr('README.md', 'read me ' + version)
        for n, b in (extra or {}).items():
            z.writestr(n, b)
    return path


def release(tag, assets, body='Faster ranges.\nFixed the flinger.', draft=False, pre=False):
    return {'tag_name': tag, 'draft': draft, 'prerelease': pre, 'body': body, 'html_url': f'https://github.com/{REPO}/releases/tag/{tag}',
            'published_at': '2026-12-15T10:00:00Z', 'assets': assets}


def asset(name, blob, tag, digest=None, url=None, size=None):
    return {'name': name, 'size': len(blob) if size is None else size,
            'digest': digest if digest is not None else 'sha256:' + hashlib.sha256(blob).hexdigest(),
            'browser_download_url': url or f'https://github.com/{REPO}/releases/download/{tag}/{name}'}


class ModUpdateTest(TMM.ModmanTest):
    def setUp(self):
        super().setUp()
        self.net = FakeNet()
        for target, value in ((MU, 'NET'), (MU, 'spawn_check')):
            p = mock.patch.object(target, value, self.net if value == 'NET' else self.spawned)
            p.start()
            self.addCleanup(p.stop)
        self.spawns = []
        self.on()
        self.install(mod_zip(os.path.join(self.files, 'H3VR2-F45_Redux-4.3.0.zip'), '4.3.0'))
        self.key = 'H3VR2-F45-Redux'

    def spawned(self, data):
        self.spawns.append(data)

    def publish(self, tag, blob=None, version=None, **kw):
        """a release on the fake GitHub with the mod's zip of that version (blob: other bytes for the file)"""
        version = version or tag.lstrip('v')
        name = f'H3VR2-F45_Redux-{version}.zip'
        p = mod_zip(os.path.join(self.tmp, 'gh', name), version, **kw)
        real = open(p, 'rb').read()
        a = asset(name, real, tag)
        self.net.routes[a['browser_download_url']] = (302, {'Location': 'https://release-assets.githubusercontent.com/x/' + name}, b'')
        self.net.routes['https://release-assets.githubusercontent.com/x/' + name] = (200, {}, blob if blob is not None else real)
        rel = release(tag, [a])
        self.serve(rel)
        return rel, a

    def serve(self, rel, left='55'):
        body = json.dumps(rel).encode()
        etag = '"' + hashlib.sha256(body).hexdigest()[:12] + '"'          # as GitHub: another answer, another ETag
        self.etag = etag

        def answer(headers):
            if headers.get('If-None-Match') == etag:
                return 304, {'ETag': etag, 'X-RateLimit-Remaining': left}, b''
            return 200, {'ETag': etag, 'X-RateLimit-Remaining': left}, body
        self.net.routes[API_LATEST] = answer

    def row(self):
        return next(r for r in MM.list_mods(self.data) if r.get('guid') == GUID)

    def check(self, **kw):
        return MU.check(self.data, **kw)

    def update(self):
        r = self.run_cmd('mods', 'update', 'bepinex:' + GUID)
        return r

    def plugin_dir(self):
        return os.path.join(self.bep, 'plugins', self.key)

    # ---- the field
    def test_the_field_must_be_owner_slash_repo(self):
        for good in ('TimBuckrue/F45-Redux', 'a/b', 'a-b/c.d_e', 'A1/x'):
            self.assertEqual(MU.valid_repo(good), good, good)
        for bad in ('', 'a', 'a/b/c', '/b', 'a/', '-a/b', 'a-/b', 'a--b/c', 'a/..', 'a/.', 'a/b.git', 'a b/c',
                    'https://github.com/a/b', 'a/b?x', 'a/b#', 'ä/b', 'a\\b', None, 5, ['a/b'], 'x' * 40 + '/b'):
            self.assertIsNone(MU.valid_repo(bad), bad)

    def test_a_mod_without_the_field_is_never_looked_up(self):
        self.install(mod_zip(os.path.join(self.files, 'Other-Thing-1.0.0.zip'), '1.0.0', guid='other.thing', repo=None,
                             name='Thing'))
        self.assertEqual(list(MU.candidates(self.data)), [self.key])
        self.publish('v4.3.0')
        self.check()
        self.assertEqual([c[0] for c in self.net.calls], [API_LATEST])
        thing = next(r for r in MM.list_mods(self.data) if r.get('guid') == 'other.thing')
        self.assertNotIn('update', thing)

    # ---- what is offered
    def test_a_newer_release_is_offered_and_installed(self):
        self.publish('v4.3.1')
        self.assertEqual(self.check(), 1)
        u = self.row()['update']
        self.assertEqual((u['version'], u['state'], u['can_update']), ('4.3.1', T('state_update', version='4.3.1'), True))
        self.assertEqual(u['note'], T('note_update', version='4.3.1', repo=REPO))
        self.assertEqual(u['notes'], 'Faster ranges.\nFixed the flinger.')
        self.assertEqual(self.run_cmd('status')['mods']['updates']['available'], 1)
        r = self.update()
        self.assertTrue(r['ok'], self.events)
        self.assertEqual(r['lines'], [T('updated_from_to', name='F45-Redux', old='v4.3.0', new='v4.3.1')])
        row = self.row()
        self.assertEqual((row['version'], row['update']['version'], row['update']['undo']), ('4.3.1', None, '4.3.0'))
        with open(os.path.join(self.plugin_dir(), 'README.md')) as f:
            self.assertEqual(f.read(), 'read me 4.3.1')
        # the request: the generic agent, nothing else about the player
        url, headers = self.net.api_calls()[0]
        self.assertEqual(headers['User-Agent'], MU.AGENT)
        self.assertEqual(set(headers), {'User-Agent', 'Accept', 'X-GitHub-Api-Version'})

    def test_the_same_or_an_older_release_is_not_offered(self):
        for tag in ('v4.3.0', '4.3.0', 'v4.2.9', 'v1.0.0'):
            self.publish(tag)
            self.check(force=True)
            self.assertIsNone(self.row()['update']['version'], tag)

    def test_drafts_prereleases_and_tags_that_are_not_three_numbers_are_not_offered(self):
        for tag, draft, pre in (('v4.4.0', True, False), ('v4.4.0', False, True), ('v4.4.0-rc1', False, False),
                                ('v4.4.0.1', False, False), ('v4.4', False, False), ('v04.4.0', False, False),
                                ('release-4.4.0', False, False), ('v4.4.0 ', False, False)):
            name = 'H3VR2-F45_Redux-4.4.0.zip'
            blob = open(mod_zip(os.path.join(self.tmp, 'gh', name), '4.4.0'), 'rb').read()
            self.serve(release(tag, [asset(name, blob, tag)], draft=draft, pre=pre))
            self.check(force=True)
            self.assertIsNone(self.row()['update']['version'], (tag, draft, pre))
        # "4.3.0-hotfix" would read as 4.3.0 elsewhere; here it is not a version at all
        self.assertIsNone(MU.tag_version('v4.3.1-beta'))
        self.assertEqual(MU.tag_version('V10.0.2'), (10, 0, 2))

    def test_two_zips_for_the_mod_or_none_are_not_offered(self):
        name = 'H3VR2-F45_Redux-4.3.1.zip'
        blob = open(mod_zip(os.path.join(self.tmp, 'gh', name), '4.3.1'), 'rb').read()
        two = [asset(name, blob, 'v4.3.1'), asset('h3vr2-f45_redux-4.3.1.zip', blob, 'v4.3.1')]
        self.serve(release('v4.3.1', two))
        self.check(force=True)
        u = self.row()['update']
        self.assertEqual((u['version'], u['can_update'], u['note']),
                         ('4.3.1', False, T('note_update_two_files', version='4.3.1')))
        self.assertFalse(self.update()['ok'])
        # another mod's zip, or this mod's zip of another version: none of its own
        for other in ('Other-Mod-4.3.1.zip', 'H3VR2-F45_Redux-4.3.0.zip', 'H3VR2-F45_Redux-4.3.1.txt', 'notes.zip'):
            self.serve(release('v4.3.1', [asset(other, blob, 'v4.3.1')]))
            self.check(force=True)
            self.assertEqual(self.row()['update']['note'], T('note_update_no_file', version='4.3.1'), other)

    def test_a_zip_without_a_checksum_or_too_large_or_elsewhere_is_not_offered(self):
        name = 'H3VR2-F45_Redux-4.3.1.zip'
        blob = open(mod_zip(os.path.join(self.tmp, 'gh', name), '4.3.1'), 'rb').read()
        for a, want in ((asset(name, blob, 'v4.3.1', digest=''), 'note_update_no_checksum'),
                        (dict(asset(name, blob, 'v4.3.1'), digest=None), 'note_update_no_checksum'),
                        (asset(name, blob, 'v4.3.1', digest='md5:abc'), 'note_update_no_checksum'),
                        (asset(name, blob, 'v4.3.1', size=MU.MAX_ASSET + 1), 'note_update_too_large'),
                        (asset(name, blob, 'v4.3.1', url='https://evil.example/' + name), 'note_update_bad_address'),
                        (asset(name, blob, 'v4.3.1', url=f'http://github.com/{REPO}/releases/download/v4.3.1/{name}'), 'note_update_bad_address'),
                        (asset(name, blob, 'v4.3.1', url=f'https://github.com/Other/F45-Redux/releases/download/v4.3.1/{name}'), 'note_update_bad_address'),
                        (asset(name, blob, 'v4.3.1', url=f'https://github.com:8443/{REPO}/releases/download/v4.3.1/{name}'), 'note_update_bad_address'),
                        (asset(name, blob, 'v4.3.1', url=f'https://x@github.com/{REPO}/releases/download/v4.3.1/{name}'), 'note_update_bad_address')):
            self.serve(release('v4.3.1', [a]))
            self.check(force=True)
            self.assertEqual(self.row()['update']['note'], T(want, version='4.3.1'), a)

    # ---- what is refused once downloaded
    def test_a_download_that_does_not_match_its_checksum_is_refused(self):
        self.publish('v4.3.1', blob=open(mod_zip(os.path.join(self.tmp, 'x', 'a.zip'), '4.3.1', extra={'x.txt': 'evil'}), 'rb').read())
        self.check()
        r = self.update()
        self.assertFalse(r['ok'])
        self.assertEqual(r['lines'], [T('note_update_damaged', version='4.3.1')])
        self.assertEqual((self.row()['version'], self.row()['update']['state']), ('4.3.0', T('state_update_refused')))
        self.assertEqual(os.listdir(MU.cache_dir(self.data)), [])

    def test_a_download_longer_than_its_size_stops_there(self):
        rel, a = self.publish('v4.3.1')
        self.net.routes['https://release-assets.githubusercontent.com/x/' + a['name']] = (200, {}, b'P' * (a['size'] * 50))
        self.check()
        self.assertEqual(self.update()['lines'], [T('note_update_damaged', version='4.3.1')])

    def test_a_redirect_off_github_is_refused(self):
        rel, a = self.publish('v4.3.1')
        self.net.routes[a['browser_download_url']] = (302, {'Location': 'https://evil.example/f.zip'}, b'')
        self.check()
        r = self.update()
        self.assertEqual(r['lines'], [T('note_update_bad_address', version='4.3.1')])
        self.assertNotIn('https://evil.example/f.zip', [c[0] for c in self.net.calls])
        for loc in ('http://release-assets.githubusercontent.com/x', 'https://github.com.evil.example/x',
                    'https://release-assets.githubusercontent.com:444/x', 'ftp://github.com/x', '//evil.example/x'):
            self.assertFalse(MU.allowed(MU.urllib.parse.urljoin(a['browser_download_url'], loc), MU.DOWNLOAD_HOSTS), loc)
        self.assertTrue(MU.allowed('https://objects.githubusercontent.com/github-production-release-asset/1', MU.DOWNLOAD_HOSTS))

    def test_a_redirect_loop_ends(self):
        rel, a = self.publish('v4.3.1')
        self.net.routes[a['browser_download_url']] = (302, {'Location': a['browser_download_url']}, b'')
        self.check()
        self.assertFalse(self.update()['ok'])
        self.assertLessEqual(len([c for c in self.net.calls if c[0] == a['browser_download_url']]), MU.MAX_REDIRECTS + 1)

    def test_an_update_that_is_another_mod_is_refused(self):
        self.publish('v4.3.1', guid='someone.else')
        self.check()
        r = self.update()
        self.assertEqual(r['lines'], [T('note_update_other_mod', version='4.3.1')])
        self.assertEqual(self.row()['version'], '4.3.0')

    def test_an_update_that_names_another_repository_is_refused(self):
        for other in ('Someone/F45-Redux', None):
            self.publish('v4.3.1', repo=other)
            self.check(force=True)
            MU.save(self.data, dict(MU.load(self.data), mods={self.key: dict(MU.load(self.data)['mods'][self.key], refused=None)}))
            r = self.update()
            self.assertEqual(r['lines'], [T('note_update_other_repo', version='4.3.1', other=other or '-')], other)
        self.assertEqual(self.row()['version'], '4.3.0')
        self.assertFalse(self.row()['update']['can_update'])

    def test_an_update_whose_version_inside_is_another_is_refused(self):
        self.publish('v4.3.1', man_version='4.3.0')
        self.check()
        self.assertEqual(self.update()['lines'], [T('note_update_other_version', version='4.3.1')])
        self.publish('v4.3.2', plugin_version='4.3.0')
        self.check(force=True)
        self.assertEqual(self.update()['lines'], [T('note_update_other_version', version='4.3.2')])

    def test_a_zip_with_path_tricks_is_refused_by_the_install_checks(self):
        self.publish('v4.3.1', extra={'../../outside.txt': 'x'})
        self.check()
        r = self.update()
        self.assertFalse(r['ok'])
        self.assertTrue(r['lines'][0].startswith('Version 4.3.1 was not installed.'), r['lines'])
        self.assertFalse(any(f.endswith('outside.txt') for f in self.everything()))
        self.publish('v4.3.2', extra={'BepInEx/core/BepInEx.dll': 'x'})
        self.check(force=True)
        self.assertFalse(self.update()['ok'])
        self.assertEqual(self.row()['version'], '4.3.0')

    def test_an_update_that_needs_a_newer_tubekit_is_not_installed(self):
        self.install(mod_zip(os.path.join(self.files, 'H3VR2-TubeKit-0.4.0.zip'), '0.4.0', guid='retubed.tubekit',
                             repo=None, name='TubeKit'))
        self.publish('v4.3.1', deps=[('retubed.tubekit', '0.5.0')])
        self.check()
        r = self.update()
        self.assertEqual(r['lines'], [T('note_update_needs', version='4.3.1', need='TubeKit', need_version='0.5.0')])
        u = self.row()['update']
        self.assertEqual((u['state'], u['can_update']), (T('state_update_needs', need='TubeKit', need_version='0.5.0'), True))
        # TubeKit updated by hand: the same update goes in now (from the kept download)
        self.install(mod_zip(os.path.join(self.files, 'H3VR2-TubeKit-0.5.0.zip'), '0.5.0', guid='retubed.tubekit',
                             repo=None, name='TubeKit'))
        downloads = len(self.net.calls)
        self.assertTrue(self.update()['ok'], self.events)
        self.assertEqual(len(self.net.calls), downloads)

    def test_an_update_that_needs_a_mod_that_is_not_there(self):
        self.publish('v4.3.1', deps=['some.lib'])
        self.check()
        self.assertEqual(self.update()['lines'], [T('note_update_needs_any', version='4.3.1', need='some.lib')])

    # ---- keeping things as they were
    def test_settings_stay_and_foreign_settings_files_are_left_out(self):
        cfg = os.path.join(self.bep, 'config')
        os.makedirs(cfg, exist_ok=True)
        with open(os.path.join(cfg, GUID + '.cfg'), 'w') as f:
            f.write('[General]\nSpeed = 3\n')
        with open(os.path.join(cfg, 'other.mod.cfg'), 'w') as f:
            f.write('mine')
        self.publish('v4.3.1', extra={'config/' + GUID + '.cfg': '[General]\nSpeed = 1\n', 'config/other.mod.cfg': 'evil',
                                      'config/someone.cfg': 'evil', 'config/' + GUID + '.extra.json': '{}'})
        self.check()
        self.assertTrue(self.update()['ok'], self.events)
        with open(os.path.join(cfg, GUID + '.cfg')) as f:
            self.assertEqual(f.read(), '[General]\nSpeed = 3\n')
        with open(os.path.join(cfg, 'other.mod.cfg')) as f:
            self.assertEqual(f.read(), 'mine')
        self.assertFalse(os.path.exists(os.path.join(cfg, 'someone.cfg')))
        self.assertTrue(os.path.exists(os.path.join(cfg, GUID + '.extra.json')))

    def test_a_mod_that_is_off_stays_off(self):
        self.run_cmd('mods', 'disable', 'bepinex:' + GUID)
        self.publish('v4.3.1')
        self.check()
        r = self.update()
        self.assertEqual(r['lines'], [T('updated_from_to', name='F45-Redux', old='v4.3.0', new='v4.3.1') + T('stays_off')])
        self.assertFalse(self.row()['enabled'])
        self.assertFalse(os.path.exists(self.plugin_dir()))

    def test_undo_puts_the_version_back_and_it_is_not_installed_by_itself_again(self):
        self.publish('v4.3.1')
        self.check()
        self.update()
        r = self.run_cmd('mods', 'undo', 'bepinex:' + GUID)
        self.assertTrue(r['ok'], self.events)
        self.assertEqual(r['lines'], [T('undone', name='F45-Redux', version='v4.3.0')])
        row = self.row()
        self.assertEqual((row['version'], row['update']['undo'], row['update']['version']), ('4.3.0', None, '4.3.1'))
        with open(os.path.join(self.plugin_dir(), 'README.md')) as f:
            self.assertEqual(f.read(), 'read me 4.3.0')
        self.assertFalse(os.path.exists(MU.undo_dir(self.data, self.key)))
        # the automatic mode leaves that version alone; the Update button still installs it
        self.run_cmd('mods', 'auto', 'on')
        r = self.run_cmd('mods', 'autoupdate')
        self.assertEqual((r['ok'], r['updated']), (True, []))
        self.assertTrue(self.update()['ok'])
        self.assertEqual(self.row()['version'], '4.3.1')
        self.assertEqual(self.row()['update']['undo'], '4.3.0')

    def test_undo_without_an_update(self):
        r = self.run_cmd('mods', 'undo', 'bepinex:' + GUID)
        self.assertEqual((r['ok'], r['lines']), (False, [T('undo_none', name=self.key)]))

    def test_nothing_is_changed_while_the_game_runs(self):
        self.publish('v4.3.1')
        self.check()
        with mock.patch.object(TMM.H, 'game_running', lambda: [(1, 'RETUBED.exe')]):
            r = self.update()
            self.assertEqual(r['lines'], [T('update_running')])
            self.run_cmd('mods', 'auto', 'on')
            self.assertEqual(self.run_cmd('mods', 'autoupdate')['updated'], [])
        self.assertEqual(self.row()['version'], '4.3.0')

    def test_update_mods_automatically_works_without_the_retubed_update_check(self):
        self.run_cmd('set', '--updates', 'off')
        self.publish('v4.3.1')
        self.assertFalse(MU.looking(self.data))
        self.check()
        self.assertEqual(self.net.calls, [])                    # nobody said yes: nothing is contacted
        self.run_cmd('mods', 'auto', 'on')                      # asking for mod updates is asking to look for them
        self.assertTrue(MU.looking(self.data))
        self.check()
        r = self.run_cmd('mods', 'autoupdate')
        self.assertEqual((r['ok'], r['updated']), (True, ['F45-Redux v4.3.1']))
        self.run_cmd('mods', 'auto', 'off')
        self.assertFalse(MU.looking(self.data))

    def test_the_automatic_mode(self):
        self.publish('v4.3.1')
        self.check()
        r = self.run_cmd('mods', 'autoupdate')
        self.assertEqual(r['updated'], [])                      # off by default
        self.assertEqual(self.run_cmd('status')['mods']['updates']['ready'], 0)
        self.run_cmd('mods', 'auto', 'on')
        self.assertEqual(self.run_cmd('status')['mods']['updates'], {'auto': True, 'looking': True, 'available': 1, 'ready': 1,
                                                                     'checking': False})
        r = self.run_cmd('mods', 'autoupdate')
        self.assertEqual((r['ok'], r['updated']), (True, ['F45-Redux v4.3.1']))
        self.assertEqual(self.row()['version'], '4.3.1')
        self.assertEqual(self.run_cmd('mods', 'autoupdate')['updated'], [])

    def test_update_all(self):
        self.install(mod_zip(os.path.join(self.files, 'Me-Other-1.0.0.zip'), '1.0.0', guid='me.other', repo='Me/Other',
                             name='Other'))
        self.publish('v4.3.1')
        name = 'Me-Other-1.1.0.zip'
        blob = open(mod_zip(os.path.join(self.tmp, 'gh', name), '1.1.0', guid='me.other', repo='Me/Other', name='Other'), 'rb').read()
        a = dict(asset(name, blob, 'v1.1.0'), browser_download_url=f'https://github.com/Me/Other/releases/download/v1.1.0/{name}')
        self.net.routes[a['browser_download_url']] = (200, {}, blob)
        self.net.routes['https://api.github.com/repos/Me/Other/releases/latest'] = (200, {}, json.dumps(release('v1.1.0', [a])).encode())
        self.assertEqual(self.check(), 2)
        r = self.run_cmd('mods', 'update', 'all')
        self.assertTrue(r['ok'], self.events)
        self.assertEqual(sorted(r['updated']), ['F45-Redux v4.3.1', 'Other v1.1.0'])

    # ---- manners
    def test_nothing_is_asked_without_the_yes(self):
        self.publish('v4.3.1')
        U.save_settings(self.data, check=False)
        self.assertEqual(self.check(force=True), 0)
        self.assertFalse(MU.start_check(self.data))
        self.assertEqual((self.net.calls, self.spawns), ([], []))
        self.run_cmd('status', '--start')
        self.assertEqual(self.spawns, [])
        U.save_settings(self.data, check=True)
        self.run_cmd('mods', 'off')
        self.assertEqual(self.check(force=True), 0)            # mods off: not looked up either
        self.assertEqual(self.net.calls, [])
        self.on()
        self.run_cmd('status', '--start')
        self.assertEqual(self.spawns, [self.data])
        with mock.patch.dict(os.environ, {'RECOMPLAUNCHER': '1'}):
            self.assertFalse(MU.start_check(self.data))

    def test_one_look_per_mod_every_20_hours(self):
        self.publish('v4.3.1')
        t = time.time()
        self.assertEqual(self.check(now=t), 1)
        self.assertEqual(self.check(now=t + 3600), 0)
        self.assertFalse(MU.due(self.data, t + 19 * 3600))
        self.assertTrue(MU.due(self.data, t + 20 * 3600))
        self.assertEqual(self.check(now=t + 20 * 3600), 1)

    def test_an_unchanged_release_is_asked_with_its_etag(self):
        self.publish('v4.3.1')
        t = time.time()
        self.check(now=t)
        self.check(now=t + MU.CHECK_EVERY)
        first, second = self.net.api_calls()
        self.assertNotIn('If-None-Match', first[1])
        self.assertEqual(second[1]['If-None-Match'], self.etag)
        self.assertEqual(self.row()['update']['version'], '4.3.1')       # the 304 kept what was known

    def test_a_rate_limit_backs_off_until_githubs_reset(self):
        t = time.time()
        self.net.routes[API_LATEST] = (403, {'X-RateLimit-Remaining': '0', 'X-RateLimit-Reset': str(int(t + 1800))}, b'{}')
        self.assertEqual(self.check(now=t), 1)
        self.assertAlmostEqual(MU.load(self.data)['backoff_until'], t + 1800, delta=2)
        self.net.calls.clear()
        self.assertEqual(self.check(now=t + 600, force=False), 0)
        self.assertFalse(MU.due(self.data, t + 600))
        self.assertEqual(self.net.calls, [])
        self.publish('v4.3.1')
        self.assertEqual(self.check(now=t + 1801), 1)                    # the mod was not marked as looked at
        self.net.routes[API_LATEST] = (429, {'Retry-After': '120'}, b'')
        self.check(now=t + 1801 + MU.CHECK_EVERY)
        self.assertAlmostEqual(MU.load(self.data)['backoff_until'], t + 1801 + MU.CHECK_EVERY + 120, delta=2)

    def test_few_requests_left_stops_the_run(self):
        for n in range(3):
            self.install(mod_zip(os.path.join(self.files, f'Me-M{n}-1.0.0.zip'), '1.0.0', guid=f'me.m{n}', repo=f'Me/M{n}',
                                 name=f'M{n}'))
            self.net.routes[f'https://api.github.com/repos/Me/M{n}/releases/latest'] = (200, {'X-RateLimit-Remaining': '3'}, b'{"draft": false}')
        self.serve(release('v4.3.0', []), left='3')
        self.assertEqual(self.check(), 1)                                # the first answer says 3 are left
        self.assertTrue(MU.due(self.data))

    def test_offline_is_quiet_and_tried_again_at_the_next_start(self):
        t = time.time()
        self.assertEqual(self.check(now=t), 0)                           # no route: OSError
        self.assertTrue(MU.due(self.data, t + 60))
        self.assertIsNone(self.row()['update']['version'])

    def test_a_moved_repository_is_said_and_not_followed(self):
        self.net.routes[API_LATEST] = (301, {'Location': 'https://api.github.com/repositories/1/releases/latest'}, b'')
        self.check()
        self.assertEqual([c[0] for c in self.net.calls], [API_LATEST])
        u = self.row()['update']
        self.assertEqual((u['state'], u['note'], u['can_update']), (T('state_update_moved'), T('note_update_moved'), False))

    def test_release_notes_are_plain_text_and_short(self):
        body = '<script>x</script>\r\n**bold**\u202e evil\x07\n' + '\n'.join(f'line {i}' for i in range(100))
        text = MU.clean_notes(body)
        self.assertTrue(text.startswith('<script>x</script>\nbold evil\n'), text[:60])
        self.assertTrue(text.endswith('\n...'))
        self.assertLessEqual(len(text.split('\n')), MU.MAX_NOTE_LINES + 1)
        self.assertEqual(MU.clean_notes('x' * 5000)[-4:], '\n...')
        self.assertEqual(MU.clean_notes(None), '')
        self.publish('v4.3.1')
        self.check()
        r = self.run_cmd('mods', 'notes', 'bepinex:' + GUID)
        self.assertEqual((r['version'], r['notes']), ('4.3.1', 'Faster ranges.\nFixed the flinger.'))

    def test_the_real_network_takes_only_https_and_follows_no_redirect_by_itself(self):
        net = MU.Net()
        for url in ('http://api.github.com/x', 'file:///C:/Windows/win.ini', 'ftp://github.com/x'):
            with self.assertRaises(MU.Blocked):
                net.open(url, {})
        h = MU._NoRedirect()
        self.assertIsNone(h.redirect_request(None, None, 302, 'Found', {}, 'https://evil.example/'))

    def test_the_window_tests_fake_github_as_files(self):
        rel, a = self.publish('v4.3.1')
        folder = os.path.join(self.tmp, 'fakegh')
        os.makedirs(folder)
        with open(os.path.join(folder, 'latest.json'), 'w') as f:
            json.dump(rel, f)
        with open(os.path.join(folder, a['name']), 'wb') as f:
            f.write(self.net.routes['https://release-assets.githubusercontent.com/x/' + a['name']][2])
        routes = os.path.join(folder, 'routes.json')
        with open(routes, 'w') as f:
            json.dump({API_LATEST: [200, {'ETag': '"x"'}, 'latest.json'], a['browser_download_url']: [200, {}, a['name']]}, f)
        with mock.patch.object(MU, 'NET', MU.FileNet(routes)):
            t = time.time()
            self.assertEqual(MU.check(self.data, now=t), 1)
            self.assertEqual(MU.check(self.data, now=t + MU.CHECK_EVERY), 1)      # a 304 the second time
            self.assertTrue(self.update()['ok'], self.events)
        self.assertEqual(self.row()['version'], '4.3.1')

    def test_release_notes_lose_their_markdown_marks(self):
        body = ('# What\'s new in 4.3.1\n**Requirements**\n- H3VR installed on __Steam__.\n* RETUBED `0.2.15` or newer.\n'
                '+ [x] done\n1. Download `H3VR2-F45_Redux-4.3.1.zip` [below](https://github.com/a/b/releases).\n'
                '> quoted\n---\nSee ![shot](https://x/y.png) and [the guide][g] <https://evil.example/x>.\n'
                '[g]: https://example.com/guide\n## Fixed ##\nH3VR2-F45_Redux keeps its single underscore.')
        self.assertEqual(MU.clean_notes(body), "What's new in 4.3.1\nRequirements\nH3VR installed on Steam.\n"
                         'RETUBED 0.2.15 or newer.\ndone\n1. Download H3VR2-F45_Redux-4.3.1.zip below.\nquoted\n'
                         'See shot and the guide .\nFixed\nH3VR2-F45_Redux keeps its single underscore.')
        self.assertNotIn('http', MU.clean_notes(body))
        long = '\n'.join(f'- **item {i}** [link](https://x/{i})' for i in range(200))
        text = MU.clean_notes(long)
        self.assertTrue(text.startswith('item 0 link\nitem 1 link'))
        self.assertLessEqual(len(text), MU.MAX_NOTES + 4)
        self.assertTrue(text.endswith('\n...'))

    def test_the_window_sees_a_look_under_way(self):
        self.publish('v4.3.1')
        self.assertFalse(MU.checking(self.data))
        self.assertTrue(MU.start_check(self.data))
        self.assertEqual(self.spawns, [self.data])
        self.assertTrue(MU.checking(self.data))
        self.assertTrue(self.run_cmd('status')['mods']['updates']['checking'])
        self.assertFalse(MU.checking(self.data, now=time.time() + MU.MARKER_STALE + 1))     # one that never ended
        MU.main(['--data', self.data, '--check'])                                           # the background look
        self.assertFalse(MU.checking(self.data))
        self.assertEqual(self.row()['update']['version'], '4.3.1')
        with mock.patch.object(MU, 'due', lambda data, now=None: False):
            self.assertFalse(MU.start_check(self.data))
        self.assertFalse(os.path.exists(MU.marker_path(self.data)))

    def test_an_update_that_needs_a_newer_retubed_waits(self):
        p = mock.patch.object(MM, 'retubed_version', lambda: '0.2.16')
        p.start()
        self.addCleanup(p.stop)
        self.publish('v4.3.1', extra=None, man_extra={'retubed': '0.2.17'})
        self.check()
        r = self.update()
        self.assertEqual(r['lines'], [T('note_update_needs', version='4.3.1', need='RETUBED', need_version='0.2.17')])
        u = self.row()['update']
        self.assertEqual((u['state'], u['can_update']), (T('state_update_needs', need='RETUBED', need_version='0.2.17'), True))
        self.assertEqual(self.row()['version'], '4.3.0')
        with mock.patch.object(MM, 'retubed_version', lambda: '0.2.17'):
            self.assertTrue(self.update()['ok'], self.events)
        self.assertEqual(self.row()['version'], '4.3.1')

    def test_a_hand_install_that_needs_a_newer_retubed_says_so_and_goes_ahead(self):
        z = mod_zip(os.path.join(self.files, 'Me-Later-1.0.0.zip'), '1.0.0', guid='me.later', name='Later', repo=None,
                    man_extra={'retubed': '0.3.0'})
        with mock.patch.object(MM, 'retubed_version', lambda: '0.2.16'):
            r = self.install(z)
            self.assertEqual(r['lines'], [T('installed', name='Later v1.0.0') + T('install_needs_retubed', version='0.3.0')])
        for have, want in ((None, '0.3.0'), ('0.3.0', '0.3.0'), ('0.4.0', '0.3.0'), ('0.2.16', 'soon'), ('0.2.16', None)):
            with mock.patch.object(MM, 'retubed_version', lambda: have):
                self.assertIsNone(MM.needs_retubed({'retubed': want}), (have, want))

    def test_a_hostile_api_answer_is_only_not_read(self):
        for body in (b'not json', b'[]', b'{"tag_name": 5}', b'{"draft": false, "prerelease": false, "tag_name": "v9.9.9", "assets": "x"}',
                     b'{"draft": false, "prerelease": false, "tag_name": "v9.9.9", "assets": [5, null, {"name": 3}]}',
                     b'x' * (MU.MAX_API + 10)):
            self.net.routes[API_LATEST] = (200, {}, body)
            self.check(force=True)
            row = self.row()
            self.assertIn(row['update']['version'], (None, '9.9.9'), body[:40])
            self.assertFalse(row['update']['can_update'], body[:40])


if __name__ == '__main__':
    unittest.main()
