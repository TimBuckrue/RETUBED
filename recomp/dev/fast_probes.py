"""Developer tool: the fast round for a change in the kit's probes (port/unity_test_kit/Assets/PortTest/Game) only.

    python recomp/dev/fast_probes.py swap  <game folder> (--roslyn DIR | --tools tools.json) [--allow-release]
    python recomp/dev/fast_probes.py swap-dll <game folder> <built DLL> [--allow-release]
    python recomp/dev/fast_probes.py restore-dll <game folder> <assembly name, e.g. Footlong> [--allow-release]
    python recomp/dev/fast_probes.py check (--game <game folder> | --dlls <dir> --player <Managed dir>)
                                           (--roslyn DIR | --tools tools.json) [--vendor DIR]

swap   compiles PortTest.Game.dll alone against the game folder's own assemblies (its <Product>_Data/Managed: the game
       DLLs the converter built, the player's engine DLLs, the vendor DLLs), with the pinned compiler, by the converter's
       own compile settings (recomp/player/build_kit_game.py, which uses recomplib.compile), and puts it in place of the
       folder's PortTest.Game.dll: the old one is kept as PortTest.Game.dll.prev, RuntimeInitializeOnLoads.json is
       regenerated for it (assemble.py's rewrite_riol: a new probe class must be registered there or its Install never
       runs), and the file's SHA-256 in recomp_assembly.json is updated. Seconds instead of a converter rebuild.
       Refuses while a program runs from that folder (or a test copy of it: <folder>_selftest*), and refuses a folder a
       release installed (it has rl_build_stamp.json) unless --allow-release.
check  compiles PortTest.Game.dll against a set of game assemblies and writes nothing in any game folder: run it on the
       converter's compile output (<work>/compile, with --player the empty player's Managed folder) as soon as a new
       build's repairs compile, so a renamed or removed member a probe uses shows up before any game run.

swap-dll    puts a game DLL built elsewhere (a recovered assembly with a new repair, compiled from the converter's
            <work>/compile/<name>.rsp and post-processed by its IlppHost the way the ilpp stage does) in place of the
            folder's DLL of the same name: the converter's original is kept once as <name>.dll.orig (a second swap
            keeps that first original), RuntimeInitializeOnLoads.json is regenerated for the assembly, and its SHA-256
            in recomp_assembly.json is updated. Same refusals as swap.
restore-dll puts <name>.dll.orig back (and regenerates the same entries).

--tools: the tools.json recomp/bootstrap.py writes (its "roslyn" entry); --roslyn: the compiler folder directly.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PLAYER_DIR = os.path.normpath(os.path.join(HERE, '..', 'player'))
sys.path.insert(0, PLAYER_DIR)
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..')))
import build_kit_game  # noqa: E402
import assemble  # noqa: E402

NAME = 'PortTest.Game'


def roslyn_of(a):
    if a.roslyn:
        return a.roslyn
    if a.tools:
        t = json.load(open(a.tools, encoding='utf-8'))
        if t.get('roslyn'):
            return t['roslyn']
    sys.exit('give --roslyn DIR or --tools tools.json (recomp/bootstrap.py writes it)')


def data_dir(game):
    cfg = os.path.join(game, 'recomp_player.json')
    if not os.path.isfile(cfg):
        sys.exit(f'{game}: no recomp_player.json (not an assembled game folder)')
    exe = json.load(open(cfg, encoding='utf-8'))['exe']
    d = os.path.join(game, exe[:-4] + '_Data')
    if not os.path.isdir(os.path.join(d, 'Managed')):
        sys.exit(f'{game}: no {os.path.basename(d)}/Managed')
    return d


def running_from(folder):
    """paths of programs running from folder or its test copies (folder_selftest*), by Windows' process list"""
    roots = [os.path.normcase(os.path.abspath(folder))]
    parent = os.path.dirname(roots[0])
    base = os.path.basename(roots[0])
    if os.path.isdir(parent):
        roots += [os.path.normcase(os.path.join(parent, d)) for d in os.listdir(parent) if d.lower().startswith(base.lower() + '_selftest')]
    try:
        r = subprocess.run(['powershell', '-NoProfile', '-Command',
                            'Get-CimInstance Win32_Process | ForEach-Object { $_.ExecutablePath }'],
                           capture_output=True, text=True, timeout=60)
        paths = [p.strip() for p in r.stdout.splitlines() if p.strip()]
    except Exception as e:
        sys.exit(f'cannot read the process list ({e.__class__.__name__}): not swapping blind')
    return [p for p in paths if any(os.path.normcase(p).startswith(rt + os.sep) for rt in roots)]


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def swap(a):
    game = os.path.abspath(a.folder)
    data = data_dir(game)
    if os.path.isfile(os.path.join(game, 'rl_build_stamp.json')) and not a.allow_release:
        sys.exit(f'{game}: a release installed this game (rl_build_stamp.json): not swapping (--allow-release to do it anyway)')
    busy = running_from(game)
    if busy:
        sys.exit('a program runs from this folder or its test copies: ' + ', '.join(busy))
    managed = os.path.join(data, 'Managed')
    target = os.path.join(managed, NAME + '.dll')
    if not os.path.isfile(target):
        sys.exit(f'{managed}: no {NAME}.dll to replace')
    tmp = tempfile.mkdtemp(prefix='fast_probes_')
    try:
        built = build_kit_game.build(managed, managed, tmp, roslyn_of(a), quiet=True)
        shutil.copy2(target, target + '.prev')
        os.replace(built, target)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    sa = json.load(open(os.path.join(data, 'ScriptingAssemblies.json'), encoding='utf-8'))
    entries = assemble.rewrite_riol(os.path.join(data, 'RuntimeInitializeOnLoads.json'), sa, managed, [NAME + '.dll'])
    n = sum(1 for e in entries if e['assemblyName'] == NAME)
    rec = os.path.join(game, 'recomp_assembly.json')
    if os.path.isfile(rec):
        r = json.load(open(rec, encoding='utf-8'))
        key = os.path.relpath(target, game).replace(os.sep, '/')
        if isinstance(r.get('files'), dict) and key in r['files']:
            set_record(r['files'], key, target)
            json.dump(r, open(rec, 'w', encoding='utf-8'), indent=1)
    print(f'{NAME}.dll swapped into {managed} ({os.path.getsize(target):,} bytes; the old one is {NAME}.dll.prev); '
          f'{n} RuntimeInitializeOnLoad entries of {NAME}')


def guarded_managed(a):
    game = os.path.abspath(a.folder)
    data = data_dir(game)
    if os.path.isfile(os.path.join(game, 'rl_build_stamp.json')) and not a.allow_release:
        sys.exit(f'{game}: a release installed this game (rl_build_stamp.json): not swapping (--allow-release to do it anyway)')
    busy = running_from(game)
    if busy:
        sys.exit('a program runs from this folder or its test copies: ' + ', '.join(busy))
    return game, data, os.path.join(data, 'Managed')


def after_dll_change(game, data, managed, fn):
    """RuntimeInitializeOnLoads.json entries of fn regenerated, its SHA-256 in recomp_assembly.json updated"""
    target = os.path.join(managed, fn)
    sa = json.load(open(os.path.join(data, 'ScriptingAssemblies.json'), encoding='utf-8'))
    entries = assemble.rewrite_riol(os.path.join(data, 'RuntimeInitializeOnLoads.json'), sa, managed, [fn])
    n = sum(1 for e in entries if e['assemblyName'] == fn[:-4])
    rec = os.path.join(game, 'recomp_assembly.json')
    if os.path.isfile(rec):
        r = json.load(open(rec, encoding='utf-8'))
        key = os.path.relpath(target, game).replace(os.sep, '/')
        if isinstance(r.get('files'), dict) and key in r['files']:
            set_record(r['files'], key, target)
            json.dump(r, open(rec, 'w', encoding='utf-8'), indent=1)
    return n


def set_record(files, key, target):
    """recomp_assembly.json keeps {"size", "sha256"} per file (assemble.py); a bare hash is kept as one"""
    if isinstance(files[key], dict):
        files[key] = dict(files[key], size=os.path.getsize(target), sha256=sha256(target))
    else:
        files[key] = sha256(target)


def swap_dll(a):
    built = os.path.abspath(a.dll)
    fn = os.path.basename(built)
    if not (os.path.isfile(built) and fn.lower().endswith('.dll')):
        sys.exit(f'{built}: not a DLL')
    if fn == NAME + '.dll':
        sys.exit(f'{fn}: use swap, which builds it against the folder')
    game, data, managed = guarded_managed(a)
    target = os.path.join(managed, fn)
    if not os.path.isfile(target):
        sys.exit(f'{managed}: no {fn} to replace')
    orig = target + '.orig'
    if not os.path.isfile(orig):
        shutil.copy2(target, orig)
    shutil.copy2(built, target + '.new')
    os.replace(target + '.new', target)
    n = after_dll_change(game, data, managed, fn)
    print(f'{fn} swapped into {managed} ({os.path.getsize(target):,} bytes, SHA-256 {sha256(target)}); the original is '
          f'{fn}.orig; {n} RuntimeInitializeOnLoad entries of {fn[:-4]}')


def restore_dll(a):
    fn = a.name if a.name.lower().endswith('.dll') else a.name + '.dll'
    game, data, managed = guarded_managed(a)
    target = os.path.join(managed, fn)
    orig = target + '.orig'
    if not os.path.isfile(orig):
        sys.exit(f'{managed}: no {fn}.orig to put back')
    os.replace(orig, target)
    n = after_dll_change(game, data, managed, fn)
    print(f'{fn} restored in {managed} (SHA-256 {sha256(target)}); {n} RuntimeInitializeOnLoad entries of {fn[:-4]}')


def check(a):
    if a.game:
        managed = os.path.join(data_dir(os.path.abspath(a.game)), 'Managed')
        dlls, player = managed, managed
    else:
        if not (a.dlls and a.player):
            sys.exit('check needs --game, or --dlls and --player')
        dlls, player = a.dlls, a.player
    tmp = tempfile.mkdtemp(prefix='fast_probes_check_')
    try:
        build_kit_game.build(player, dlls, tmp, roslyn_of(a), vendor=a.vendor)
        print('the probes compile against these assemblies')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('swap'); s.add_argument('folder'); s.add_argument('--allow-release', action='store_true')
    d = sub.add_parser('swap-dll'); d.add_argument('folder'); d.add_argument('dll'); d.add_argument('--allow-release', action='store_true')
    r = sub.add_parser('restore-dll'); r.add_argument('folder'); r.add_argument('name'); r.add_argument('--allow-release', action='store_true')
    c = sub.add_parser('check'); c.add_argument('--game'); c.add_argument('--dlls'); c.add_argument('--player'); c.add_argument('--vendor')
    for p in (s, c):
        p.add_argument('--roslyn'); p.add_argument('--tools')
    a = ap.parse_args()
    {'swap': swap, 'swap-dll': swap_dll, 'restore-dll': restore_dll, 'check': check}[a.cmd](a)


if __name__ == '__main__':
    main()
