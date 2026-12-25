"""Every place that pins the supported game build, checked against each other - and, given the files of a build,
against those files.

    python check_pins.py                          do all the pins in the repository agree?
    python check_pins.py --apk <apk> --data <footlong.base.hdog> [--build vNNNNNN]
                                                  what each pin has to become for these files

The build is pinned in more than one file because each part reads its own (the converter, the content conversion,
the headset tool, the release builder, the launcher manifest, the derived tables, the per-build patch tables). A game
update means changing all of them together; this lists them and says which ones are out of step. Exit 1 when any is.
Standard library only; reads files, changes nothing.
"""
import argparse
import glob
import hashlib
import json
import os
import re
import sys
import zipfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
RECOMP = os.path.normpath(os.path.join(HERE, '..'))
ROOT = os.path.normpath(os.path.join(RECOMP, '..'))
DATA_UNITY3D = 'assets/bin/Data/data.unity3d'


# Places that name the supported build without being read by a tool: they go stale silently on a move. Each is listed
# here once; _analysis/tools/newbuild/move_pins.py moves them by the same list.
DOCS = ['recomp/docs/README.md', 'recomp/docs/INSTALL.md', 'recomp/docs/REQUIREMENTS.md', 'recomp/docs/TROUBLESHOOTING.md',
        'recomp/docs/MODDING.md', 'recomp/docs/ARCHITECTURE.md', 'recomp/docs/RECOMPLAUNCHER.md',
        'recomp/docs/github/ISSUE_TEMPLATE/bug_report.yml']
EXPORT_LISTS = ['recomp/export/allowlist.txt', 'recomp/export/scan_exceptions.tsv']   # per-build file names
SCANNER = 'recomp/export/scan_public.py'                                               # the recovered tree it compares with
MENU_PROBES = ['port/unity_test_kit/Assets/PortTest/Game/BootflowProbe.cs']           # the menu version a probe expects
GITIGNORE = '.gitignore'
LEGACY = 'v200551'     # the numbering the patches are written in: its tables stay
# the tables the converter's derive stage writes (port/patches/_lib.py DERIVED): never kept per build in the tree
DERIVED = {'050_string_literals', '064_string_literal_loads', '074_hand_poses', '134_sirenix_assembly_attributes',
           '184_markdig_assembly_attributes', '185_highlight_resources', '284_humanizer_literals'}


def gitignore_lines(build):
    """the .gitignore lines that keep a build's input folder and its decompile (all but the source) out of git"""
    return [f'/{build}/', f'!/_analysis/{build}/', f'/_analysis/{build}/*', f'!/_analysis/{build}/rewind_out/',
            f'/_analysis/{build}/rewind_out/*', f'!/_analysis/{build}/rewind_out/src/']


def menu_version(apk):
    """the version the game's own menu shows: PlayerSettings.bundleVersion in globalgamemanagers (data.unity3d)"""
    sys.path.insert(0, os.path.join(RECOMP, 'derive'))
    import unityfs  # noqa: E402  (recomp/derive, standard library only)
    with zipfile.ZipFile(apk) as z:
        files = unityfs.read_bundle(z.read(DATA_UNITY3D))
    for path, data in files.items():
        if os.path.basename(path) == 'globalgamemanagers':
            found = re.findall(rb'(?<![0-9])20[0-9]{6}[A-Z](?![A-Za-z0-9])', data)
            if found:
                return found[0].decode('ascii')
    return None


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding='utf-8') as f:
        return f.read()


def hash_file(path):
    sha, crc, size = hashlib.sha256(), 0, 0
    with open(path, 'rb') as f:
        while True:
            b = f.read(8 << 20)
            if not b:
                break
            sha.update(b)
            crc = zlib.crc32(b, crc)
            size += len(b)
    return sha.hexdigest(), f'{crc & 0xffffffff:08x}', size


def version_name(apk):
    """the versionName of the APK's manifest (binary XML: the strings are UTF-16 or UTF-8), e.g. 20261204F"""
    with zipfile.ZipFile(apk) as z:
        m = z.read('AndroidManifest.xml')
    for text in (m.decode('utf-16-le', 'ignore'), m.decode('utf-8', 'ignore')):
        found = re.findall(r'(?<![0-9])20[0-9]{6}[A-Z](?![A-Za-z0-9])', text)
        if found:
            return found[0]
    return None


def pins():
    """[(what, where, value)] of every pin found in the repository"""
    rows = []
    sup = json.loads(read('recomp', 'supported.json'))
    g = sup['game']
    build = g['build']
    rows += [('build', 'recomp/supported.json game.build', build),
             ('apk sha256', 'recomp/supported.json game.apk_sha256', g['apk_sha256'].lower()),
             ('apk size', 'recomp/supported.json game.apk_size', g['apk_size']),
             ('rewind runs', 'recomp/supported.json rewind.groups', len(sup['rewind']['groups'])),
             ('recovered assemblies', 'recomp/supported.json rewind.groups', sum(len(x) for x in sup['rewind']['groups']))]
    cc = read('recomp', 'player', 'convert_content.py')
    for key, what in (('apk', 'apk sha256'), ('data.unity3d', 'data.unity3d sha256'), ('footlong.base.hdog', 'content sha256')):
        m = re.search(r"'" + re.escape(key) + r"':\s*'([0-9a-fA-F]{64})'", cc)
        rows.append((what, f"recomp/player/convert_content.py SUPPORTED['{key}']", m.group(1).lower() if m else None))
    rp = json.loads(read('recomp', 'release', 'release_pins.json'))['game']
    rows += [('apk crc32', 'recomp/release/release_pins.json game.apk_crc32', rp.get('apk_crc32')),
             ('content size', 'recomp/release/release_pins.json game.content_size', rp.get('content_size'))]
    rl = read('recomp', 'release', 'recomplauncher.json')
    shas = re.findall(r'"sha256":\s*"([0-9a-f]{64})"', rl)
    rows.append(('apk sha256', 'recomp/release/recomplauncher.json inputs (first sha256)', shas[0] if shas else None))
    rows.append(('content sha256', 'recomp/release/recomplauncher.json inputs (second sha256)', shas[1] if len(shas) > 1 else None))
    m = re.search(r'"dumps":\s*\[\{[^}]*"size":\s*(\d+),\s*"crc32":\s*"([0-9a-f]{8})"', rl)
    rows.append(('apk size', 'recomp/release/recomplauncher.json dumps[0].size', int(m.group(1)) if m else None))
    rows.append(('apk crc32', 'recomp/release/recomplauncher.json dumps[0].crc32', m.group(2) if m else None))
    for b in sorted(set(re.findall(r'\bv[0-9]{6}\b', rl))):
        rows.append(('build', 'recomp/release/recomplauncher.json (text)', b))
    for rel in ('recomp/release/rl_build.py', 'recomp/release/build_release.py', 'recomp/player/convert_content.py',
                'port/patches/150_tsm_runstart_tables.py', 'port/patches/151_tsm_state_tables.py'):
        try:
            text = read(*rel.split('/'))
        except OSError:
            continue
        for b in sorted(set(re.findall(r'\bv[0-9]{6}\b', text)) - {'v200551'}):   # v200551: the numbering the patches are written in
            rows.append(('build', rel + ' (written in the code)', b))
    m = re.search(r"DEFAULT_BUILD\s*=\s*'([^']+)'", read('recomp', 'derive', 'tables.py'))
    rows.append(('build', 'recomp/derive/tables.py DEFAULT_BUILD', m.group(1) if m else None))
    try:
        rows.append(('build', 'port/GAME_VERSION', read('port', 'GAME_VERSION').strip()))
    except OSError:
        pass
    rows.append(('version name', 'recomp/supported.json game.version_name', g.get('version_name')))
    for rel in DOCS:
        try:
            text = read(*rel.split('/'))
        except OSError:
            continue
        for b in sorted(set(re.findall(r'\bv[0-9]{6}\b', text)) - {LEGACY}):
            rows.append(('build', rel + ' (the supported build in the text)', b))
        for v in sorted(set(re.findall(r'(?<![0-9])(20[0-9]{6}[A-Z]) \(build v[0-9]{6}\)', text))):
            rows.append(('version name', rel + ' (version name)', v))
        for v in sorted(set(re.findall(r'menu shows this version as (20[0-9]{6}[A-Z])', text))):
            rows.append(('menu version', rel + " (the game's menu)", v))
    for rel in EXPORT_LISTS:
        try:
            text = read(*rel.split('/'))
        except OSError:
            continue
        for b in sorted(set(re.findall(r'\.(v[0-9]{6})\.', text)) - {LEGACY}):
            rows.append(('build', rel + ' (per-build file names)', b))
    try:
        m = re.search(r"DEFAULT_GAME_SRC\s*=.*'_analysis',\s*'(v[0-9]{6})'", read(*SCANNER.split('/')))
        rows.append(('build', SCANNER + ' DEFAULT_GAME_SRC (the recovered tree it compares with)', m.group(1) if m else None))
    except OSError:
        pass
    rl_text = read('recomp', 'release', 'recomplauncher.json')
    for v in sorted(set(re.findall(r'build v[0-9]{6} \((20[0-9]{6}[A-Z])\)', rl_text))):
        rows.append(('menu version', 'recomp/release/recomplauncher.json (label)', v))
    m = re.search(r"the game's menu shows (20[0-9]{6}[A-Z])", read('recomp', 'player', 'convert_content.py'))
    if m:
        rows.append(('menu version', 'recomp/player/convert_content.py (comment)', m.group(1)))
    m = re.search(r"versionName (20[0-9]{6}[A-Z])", read('recomp', 'player', 'convert_content.py'))
    if m:
        rows.append(('version name', 'recomp/player/convert_content.py (comment)', m.group(1)))
    m = re.search(r"This APK is not build v[0-9]{6} \((20[0-9]{6}[A-Z])\)", read('recomp', 'release', 'rl_build.py'))
    if m:
        rows.append(('version name', 'recomp/release/rl_build.py (message)', m.group(1)))
    for rel in MENU_PROBES:
        try:
            m = re.search(r'QuestVersion\s*=\s*"(20[0-9]{6}[A-Z])"', read(*rel.split('/')))
        except OSError:
            continue
        rows.append(('menu version', rel + ' QuestVersion', m.group(1) if m else None))
    m = re.search(r'^REWIND_GROUPS\s*=\s*(\d+)', read('recomp', 'release', 'rl_build.py'), re.M)
    rows.append(('rewind runs', 'recomp/release/rl_build.py REWIND_GROUPS (progress only)', int(m.group(1)) if m else None))
    return build, rows


def per_build_files(build):
    """the tables kept per build: [(path pattern, present for this build)]. A table that exists only for v200551 (the
    build the patches are numbered in) is not one: recomp/derive makes it for the build at hand."""
    found = {}
    for folder in ('port/patches', 'recomp/derive', 'port/unity_test_kit'):
        for p in glob.glob(os.path.join(ROOT, *folder.split('/'), '*.v[0-9][0-9][0-9][0-9][0-9][0-9].*')):
            name = os.path.basename(p)
            if name.split('.')[0] in DERIVED:
                continue      # made by the derive stage from the player's files: a copy in the tree is a stray
            pattern = folder + '/' + re.sub(r'\.v[0-9]{6}\.', '.<build>.', name)
            found.setdefault(pattern, set()).add(re.search(r'\.(v[0-9]{6})\.', name).group(1))
    return sorted((pattern, build in builds) for pattern, builds in found.items() if builds != {'v200551'})


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--apk')
    ap.add_argument('--data', help='footlong.base.hdog')
    ap.add_argument('--build', help='the build these files are (default: v + the APK\'s versionCode is not read; give it)')
    a = ap.parse_args()
    build, rows = pins()
    want = {}
    if a.apk:
        sha, crc, size = hash_file(a.apk)
        want.update({'apk sha256': sha, 'apk crc32': crc, 'apk size': size})
        with zipfile.ZipFile(a.apk) as z:
            want['data.unity3d sha256'] = hashlib.sha256(z.read(DATA_UNITY3D)).hexdigest()
        want['version name'] = version_name(a.apk)
        want['menu version'] = menu_version(a.apk)
        print(f'APK: versionName {want["version name"]}, menu version {want["menu version"]}, {size} bytes, SHA-256 {sha}')
    if a.data:
        sha, _, size = hash_file(a.data)
        want.update({'content sha256': sha, 'content size': size})
        print(f'content file: {size} bytes, SHA-256 {sha}')
    if a.build:
        want['build'] = a.build
    target = a.build or build
    bad = 0
    by_what = {}
    for what, where, value in rows:
        by_what.setdefault(what, []).append((where, value))
    for what in sorted(by_what):
        values = {v for _, v in by_what[what]}
        need = want.get(what)
        agree = len(values) == 1 and (need is None or values == {need})
        print(f'\n{what}' + (f'  -> has to be {need}' if need is not None else '') + ('' if agree else '   <-- OUT OF STEP'))
        for where, v in by_what[what]:
            mark = '' if (need is None and len(values) == 1) or v == need else '   <-- change'
            print(f'    {str(v):66s} {where}{mark}')
        bad += 0 if agree else 1
    print(f'\ntables kept per build (for {target}):')
    for pattern, present in per_build_files(target):
        print(f'    {"present" if present else "MISSING"}  {pattern}')
        bad += 0 if present else 1
    print(f'\n{GITIGNORE} lines for {target}\'s folders (the input files and the decompile stay out of git):')
    try:
        gi = set(ln.strip() for ln in read(GITIGNORE).splitlines())
    except OSError:
        gi = set()
    for ln in gitignore_lines(target):
        print(f'    {"present" if ln in gi else "MISSING"}  {ln}')
        bad += 0 if ln in gi else 1
    print('\n' + ('all pins agree' if not bad else f'{bad} pin(s) out of step'))
    print('Not pins, but written for one build and to be read again for another: the update\'s name in the docs (README, '
          'CHANGELOG), recomp/assemblies.json (the assembly list and references), recomp/tests (hashes of the derived '
          'tables), the effects and landing baselines (recomp/dev/baselines).')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
