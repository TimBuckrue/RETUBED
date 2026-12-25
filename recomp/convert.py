"""RETUBED converter: the player's own APK (+ the content container from the headset) -> a playable PC folder.
No Unity editor. Python standard library only for the code half; .NET runtime + a Roslyn csc.dll for compiling; the
content half is wp-player's recomp/player/convert_content.py (UnityPy) and assemble.py.

usage:
  python recomp/bootstrap.py --cache <tools>  ...                 (once: the pinned tools, see bootstrap.py)
  python recomp/convert.py <apk> --data <footlong.base.hdog> --work <dir> --out <dir> --tools <tools>/tools.json
                           --empty-player <RETUBED player folder> [options]
  Without --data / --empty-player the content and assemble stages are skipped and <out> gets the DLL set.

stages (in order; each is resumable and recorded with hashes in <work>/manifest.json; summary in <work>/summary.json):
  verify    SHA-256 of the APK against recomp/supported.json (the one supported build); any other APK is refused
  unpack    libil2cpp.so + global-metadata.dat out of the APK            -> <work>/unpack/
  recover   Rewind (pinned version, checked by hash) per assembly group  -> <work>/recover/{src,assemblies,stubs}/
  sanitize  _analysis/compile_gate/sanitize.py on the recovered tree     -> <work>/sanitize/src/
  patch     every port/patches/NNN_*.py in number order, on a copy      -> <work>/patch/project/Assets/Recovered/
  compile   Roslyn csc per assembly from recomp/assemblies.json (+ the kit's PortTest.Game) -> <work>/compile/
  ilpp      Unity's IL post-processors (Entities, Collections; Burst's only with --ilpp-burst fallback), run by
            recomp/tools/ilpp/IlppHost; checks that no Burst direct-call stub is left    -> <work>/ilpp/
  stubs     the 4 signature stubs from the APK made inert (QuietStubs); the final DLL set -> <work>/dlls/
  content   recomp/player/convert_content.py (bundles, resources, loading scene) -> <work>/content/
  textures  recomp/player/mipgroups.py: the world textures join the group the in-game Texture Quality row moves, in
            <work>/content/ (rewritten files linked into <out>/Content at once); never fails the build
  assemble  recomp/player/assemble.py: empty player + DLLs + content     -> <out>/ (playable)

options:
  --stages a,b        run only these stages (the ones before them must be done already)
  --force a,b         re-run these stages even when they are up to date (and everything after them)
  --tools FILE        tools.json from bootstrap.py: default --rewind, --roslyn, --netstandard, --unity-packages
  --rewind DIR        unpacked Rewind-main-Portable.zip (holds current/rewind.exe)            [recover]
  --threads N         Rewind worker threads (default: Rewind's own, one per CPU)               [recover]
  --min-free-gb G     kill Rewind / the content conversion if free memory drops below G GB (default 1.5; on a PC with
                      less than 16 GB, by default: Windows pages, and they are killed only when less than 1 GB is left
                      with the page file; see procmon.watch_rule)
  --empty-player DIR  the prebuilt empty player; its <X>_Data/Managed is the default --player   [compile, assemble]
  --player DIR        the player's Managed folder: reference assemblies                        [patch, compile]
  --roslyn DIR        an unpacked Microsoft.Net.Compilers.Toolset package, or a folder with csc.dll [patch, compile]
  --netstandard DIR   (repeatable) the .NET Standard 2.1 reference set: netstandard.dll and the facade shims
  --unity-packages DIR  folder with com.unity.entities, com.unity.collections, com.unity.nuget.mono-cecil (as
                      bootstrap.py lays it out): Entities source generators, the post-processors' source, Cecil
  --gen-entities DIR  com.unity.entities' Unity.Entities/SourceGenerators (default: from --unity-packages)
  --gen-unity DIR     Unity's Tools/BuildPipeline/Unity.SourceGenerators folder (optional; editor install only)
  --ilpp-codegen DIR  prebuilt Unity.Entities.CodeGen.dll / Unity.Collections.CodeGen.dll (+ Unity.Burst.CodeGen.dll);
                      default: built from --unity-packages' source
  --ilpp-probe DIR    (repeatable) folders with what the post-processors load (Mono.Cecil, Unity.Cecil.Awesome);
                      default: from --unity-packages
  --ilpp-burst off|fallback  off (default): Burst's post-processor is not run (its stubs recurse in a player without
                      the game's Burst code); fallback: run it with UNITY_BURST_ENABLE_MANAGED_FALLBACKS_IN_PLAYER_BUILDS=1
  --cecil DIR         folder with Mono.Cecil.dll for QuietStubs (default: from --unity-packages / --ilpp-probe)
  --data FILE         footlong.base.hdog, the content container the game downloads to the headset     [content]
  --content-jobs N    content conversion workers (4 fits a 16 GB machine)                              [content]
  --vendor DIR        vendor DLLs (FMOD, atmoky, haptics) if the empty player lacks them               [assemble]
  --settings-from-apk assemble.py --game-settings-from-apk (for a player built with RECOMP_GAME_SETTINGS=apk)
  --content-mode link|copy|reference   how assemble.py places the content (default link)
  --no-xr-layer       assemble without RETUBED's OpenXR layer for the Vulkan start (recomp/player/xr_layer). By default
                      it is built when MSVC and the Windows SDK are found, and left out with one line when not [assemble]
  --ugate shim|real|file:<ugate.py>  compiler-guided patches: shim = editor-free (default); real = the project's
                      _analysis/compile_gate/ugate.py (needs unity/PortT3); file: a modified copy of it run in its place
  --keep-going        run every patch even if one fails (reports the failures; the stage still fails)
  --port-root DIR     where port/patches and _analysis/compile_gate live (default: the folder above recomp/)
"""
import argparse
import glob
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import concurrent.futures
import subprocess
import sys
import time
import zipfile
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from recomplib import compile as C  # noqa: E402
from recomplib import procmon, dotnet  # noqa: E402
from recomplib import codegen as CG  # noqa: E402
from recomplib.effects import PatchEffects  # noqa: E402
from recomplib.landing import RepairLanding  # noqa: E402
from recomplib.manifest import Manifest, file_sha256, tree_digest, text_digest  # noqa: E402

STAGES = ['verify', 'unpack', 'recover', 'sanitize', 'derive', 'patch', 'compile', 'ilpp', 'stubs', 'content', 'textures',
          'assemble']
SUPPORTED = json.load(open(os.path.join(HERE, 'supported.json'), encoding='utf-8'))


def log(msg):
    print(time.strftime('%H:%M:%S'), msg, flush=True)


def empty_dir(d):
    if os.path.isdir(d):
        shutil.rmtree(d)
    os.makedirs(d)


class Ctx:
    def __init__(self, a):
        self.a = a
        self.apk = os.path.abspath(a.apk)
        self.work = os.path.abspath(a.work)
        self.out = os.path.abspath(a.out)
        self.root = os.path.abspath(a.port_root or os.path.join(HERE, '..'))
        self.patches = os.path.join(self.root, 'port', 'patches')
        self.sanitize_py = os.path.join(self.root, '_analysis', 'compile_gate', 'sanitize.py')
        os.makedirs(self.work, exist_ok=True)
        self.m = Manifest(self.work)

    def p(self, *parts):
        return os.path.join(self.work, *parts)

    @property
    def low_memory(self):
        """a PC with less than 16 GB (procmon.low_memory): the heavy steps one at a time, with the fewest workers"""
        if getattr(self, '_low', None) is None:
            self._low = procmon.low_memory()
        return self._low

    @property
    def watch(self):
        """the watchdog's rule for Rewind and the content conversion (procmon.watch_rule; --min-free-gb keeps the
        free-memory rule)"""
        if getattr(self, '_watch', None) is None:
            self._watch = procmon.watch_rule(getattr(self.a, 'min_free_gb', None))
        return self._watch

    def need(self, opt, what):
        v = getattr(self.a, opt)
        if not v:
            raise SystemExit(f'--{opt.replace("_", "-")} is needed for {what}')
        return os.path.abspath(v)

    def csc(self):
        csc = dotnet.find_csc(self.need('roslyn', 'compiling'))
        dotnet.check_csc(csc)
        return csc

    def player_info(self):
        """recomp_empty_player.json written by the empty player's build (variant: vendor include/strip, settings)."""
        if not self.a.empty_player:
            return None
        f = os.path.join(self.a.empty_player, 'recomp_empty_player.json')
        if not os.path.isfile(f):
            return None
        with open(f, encoding='utf-8') as fh:
            return json.load(fh)

    def core_dirs(self):
        return [os.path.abspath(d) for d in self.a.netstandard]

    def generators(self):
        ent = self.a.gen_entities or (os.path.join(self.a.unity_packages, 'com.unity.entities', 'Unity.Entities',
                                                   'SourceGenerators') if self.a.unity_packages else None)
        return {'entities': os.path.abspath(ent) if ent else None,
                'unity': os.path.abspath(self.a.gen_unity) if self.a.gen_unity else None}


# ---------------------------------------------------------------------------------------------------------------- stages
# each stage: fingerprint(ctx) -> str (its inputs), run(ctx) -> record dict with an 'output' digest; outputs(ctx) -> digest
# of what is on disk now (to notice a deleted or edited output)

def verify_fp(c):
    st = os.stat(c.apk)
    return text_digest('verify', c.apk, st.st_size, st.st_mtime_ns, SUPPORTED['game']['apk_sha256'])


def verify_run(c):
    g = SUPPORTED['game']
    h = file_sha256(c.apk)
    if h != g['apk_sha256'] and os.environ.get('RECOMP_ALLOW_UNKNOWN_BUILD') == '1':
        log(f'verify: UNSUPPORTED BUILD (SHA-256 {h}; expected {g["apk_sha256"]}): the check was bypassed by the player. '
            'The repairs are made for the supported build; later stages may fail.')
        return {'apk_sha256': h, 'build': 'unsupported', 'output': h}
    if h != g['apk_sha256']:
        raise SystemExit(f'this APK is not the supported build {g["build"]}:\n  SHA-256 {h}\n  expected {g["apk_sha256"]}\n'
                         'Only that exact build can be converted (the repairs are made for its code).')
    return {'apk_sha256': h, 'build': g['build'], 'output': h}


def verify_out(c):
    return c.m.stage('verify')['output']   # the APK hash is the output; the fingerprint covers changes to the file


def unpack_fp(c):
    return text_digest('unpack', c.m.stage('verify')['output'], json.dumps(SUPPORTED['game']['unpack'], sort_keys=True))


def unpack_run(c):
    d = c.p('unpack'); empty_dir(d)
    files = {}
    with zipfile.ZipFile(c.apk) as z:
        for name, member in SUPPORTED['game']['unpack'].items():
            with z.open(member) as src, open(os.path.join(d, name), 'wb') as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
            files[name] = file_sha256(os.path.join(d, name))
    return {'files': files, 'output': tree_digest(d)[0]}


def unpack_out(c):
    return tree_digest(c.p('unpack'))[0]


def rewind_exe(c):
    r = SUPPORTED['rewind']
    exe = os.path.join(c.need('rewind', 'the recover stage'), *r['exe'].split('/'))
    if not os.path.isfile(exe):
        raise SystemExit(f'no {r["exe"]} under --rewind (unpack {r["release_asset"]} there)')
    h = file_sha256(exe)
    if h != r['exe_sha256']:
        raise SystemExit(f'{exe} is not Rewind {r["version"]} (SHA-256 {h}, expected {r["exe_sha256"]})')
    # rewind.exe is only the .NET launcher: the decompiler is the DLLs beside it, so the whole folder is pinned
    d, n, _ = tree_digest(os.path.dirname(exe))
    if d != r['folder_digest']:
        raise SystemExit(f'{os.path.dirname(exe)} ({n} files) differs from the Rewind {r["version"]} release '
                         f'(folder digest {d}, expected {r["folder_digest"]}); unpack {r["release_asset"]} afresh')
    return exe


def normalize_paths(folder, run_dir):
    """Rewind's source is the same on every run and machine except one thing: where ILSpy could not decompile a method
    it writes a comment naming the rebuilt DLL by its absolute path (the -o folder). Replace that folder with a fixed
    token so the recovered tree does not depend on where it was made (and holds no local path). Returns the count."""
    needles = {run_dir, run_dir.replace('/', '\\'), run_dir.replace('\\', '/')}
    n = 0
    for dp, _, fns in os.walk(folder):
        for fn in fns:
            if not fn.endswith('.cs'):
                continue
            p = os.path.join(dp, fn)
            with open(p, encoding='utf-8', errors='surrogateescape', newline='') as f:
                s = f.read()
            t = s
            for nd in needles:
                t = t.replace(nd, '<rewind-out>')
            if t != s:
                n += sum(s.count(nd) for nd in needles)
                with open(p, 'w', encoding='utf-8', errors='surrogateescape', newline='') as f:
                    f.write(t)
    return n


def recover_fp(c):
    r = SUPPORTED['rewind']
    return text_digest('recover', 'normalise-1', 'invariant-culture', c.m.stage('verify')['output'], r['exe_sha256'],
                       r['folder_digest'], json.dumps(r['args']),
                       json.dumps(r['groups']), json.dumps(r['stubs']))


# supported.json names ONE group since 0.2.1: one Rewind run over all the game's assemblies writes the same bytes as
# a run per group did (measured on v200596: 2901 source files and 27 DLLs identical), in 79 s and 4.9 GB where ten
# runs took 588 s one after the other on a PC with 7 GB free. Several groups still work (and run side by side).
RECOVER_GB_PER_RUN = 6.0     # a Rewind run peaks at 4.9 GB private (measured, v200596); the rest is headroom
RECOVER_GB_RESERVE = 4.0     # left for the rest of the machine (and the content conversion running beside it)


def recover_jobs(c, n_groups, free_bytes):
    """How many Rewind runs go at once: --recover-jobs, or as many as free memory and the processor allow. Each run
    is its own process writing its own folder, so the recovered tree is the same whatever this number is."""
    if c.a.recover_jobs:
        return max(1, min(n_groups, c.a.recover_jobs))
    if getattr(c, 'low_memory', False):
        return 1        # under 16 GB: one at a time, Windows pages what does not fit
    by_mem = int((free_bytes / 2**30 - RECOVER_GB_RESERVE) // RECOVER_GB_PER_RUN) if free_bytes else 1
    by_cpu = max(1, (os.cpu_count() or 2) - 2)   # most of a run is one thread reading the game binary
    return max(1, min(n_groups, by_mem, by_cpu))


def recover_once(c):
    r = SUPPORTED['rewind']
    exe = rewind_exe(c)
    runs, src, asm_dir, stubs = c.p('recover', 'runs'), c.p('recover', 'src'), c.p('recover', 'assemblies'), c.p('recover', 'stubs')
    os.makedirs(runs, exist_ok=True)
    for d in (src, asm_dir, stubs):
        empty_dir(d)
    groups = r['groups']
    total, mem = procmon.machine_memory()
    jobs = recover_jobs(c, len(groups), mem)
    log(f'recover: machine {procmon.gb(total)} GB, {procmon.gb(mem)} GB free; {len(groups)} Rewind runs, {jobs} at a time'
        + ('; under 16 GB: the page file carries what does not fit' if c.low_memory else ''))
    watch = c.watch
    # invariant culture: the output must not depend on the user's locale (tested: same bytes as the en-US runs
    # the tracked tree came from)
    env = dict(os.environ, DOTNET_SYSTEM_GLOBALIZATION_INVARIANT='1')
    threads = c.a.threads or (max(2, (os.cpu_count() or 4) // jobs) if jobs > 1 else None)

    def rewind(i, alone=False):
        group = groups[i]
        out = os.path.join(runs, f'g{i:02d}')
        if os.path.isdir(out):
            shutil.rmtree(out)
        cmd = [exe, 'decompile', c.apk, '-o', out] + r['args']
        for a in group:
            cmd += ['--assembly', a]
        t = c.a.threads if alone else threads
        if t:
            cmd += ['--threads', str(t)]
        log(f'recover: Rewind {", ".join(group)}')
        res = procmon.run(cmd, cwd=os.path.dirname(exe), log=out + '.log', env=env, **watch)
        log(f'recover:   {res["wall_s"]} s, peak {procmon.gb(res["peak_private"])} GB'
            + ('  STOPPED (low memory)' if res['killed'] else '') + f'  [{", ".join(group)}]')
        if res['min_free'] is not None:
            log(f'recover:   least free memory {procmon.gb(res["min_free"])} GB'
                + (f', with the page file {procmon.gb(res["min_commit"])} GB' if res.get('min_commit') is not None else ''))
        return res

    if jobs > 1:
        with concurrent.futures.ThreadPoolExecutor(jobs) as ex:
            results = list(ex.map(rewind, range(len(groups))))
        # a run stopped by the low-memory guard while others ran beside it gets a second go on its own
        for i, res in enumerate(results):
            if res['killed']:
                log('recover: running that one again on its own')
                results[i] = rewind(i, alone=True)
    else:
        results = []
        for i in range(len(groups)):
            results.append(rewind(i, alone=True))
            if results[-1]['killed'] or results[-1]['rc']:
                break
    metrics = []
    for i, res in enumerate(results):
        group, out = groups[i], os.path.join(runs, f'g{i:02d}')
        rec = {'group': group, 'rc': res['rc'], 'wall_s': res['wall_s'], 'peak_private_gb': procmon.gb(res['peak_private']),
               'peak_ws_gb': procmon.gb(res['peak_ws']), 'killed': res['killed']}
        metrics.append(rec)
        if res['killed']:
            raise SystemExit(f'Rewind was stopped: {procmon.stopped_why(watch)}. Close other programs, or '
                             'use --threads 2, and run again.')
        if res['rc'] != 0:
            raise SystemExit(f'Rewind failed (exit {res["rc"]}), see {out}.log')
        for a in group:
            s = os.path.join(out, 'src', a)
            if not os.path.isdir(s):
                raise SystemExit(f'Rewind wrote no source for {a} ({out}.log)')
            shutil.copytree(s, os.path.join(src, a))
            rec.setdefault('paths_normalised', 0)
            rec['paths_normalised'] += normalize_paths(os.path.join(src, a), out)
            shutil.copy2(os.path.join(out, 'assemblies', a + '.dll'), asm_dir)
        if i == 0:
            for n in r['stubs']:
                shutil.copy2(os.path.join(out, 'assemblies', n + '.dll'), stubs)
        keep_unemitted(out)
        if not c.a.keep_runs:
            shutil.rmtree(out)
    return {'rewind': r['version'], 'jobs': jobs, 'runs': metrics, 'output': recover_out(c)}


UNEMITTED = '.unemitted.tsv'     # <work>/recover/runs/gNN.unemitted.tsv, beside gNN.log


def keep_unemitted(out):
    """The rows of Rewind's recovery-report.tsv for the methods it left as stubs ('not emitted': method name and
    reason, no code), kept beside the run's log when the run folder goes. Issue 8: a PC whose run log said 3 stubs
    where every PC of ours says 1, and which methods they were and why is in this report alone. Returns the count."""
    rows = []
    try:
        with open(os.path.join(out, 'recovery-report.tsv'), encoding='utf-8', errors='replace') as f:
            rows = [ln.rstrip('\r\n') for ln in f if 'not emitted' in ln.split('\t', 1)[0]]
    except OSError:
        return 0
    with open(out + UNEMITTED, 'w', encoding='utf-8', newline='\n') as f:
        f.write(''.join(ln + '\n' for ln in rows))
    return len(rows)


RECOVER_FILES = 'files.tsv'      # in <work>/recover, beside src/: what a PC whose result differs recovered


def recover_reference(c):
    """What the recover stage writes for the supported build (supported.json game.recover_output), or None: no
    reference is pinned, or the APK is another build."""
    if (c.m.stage('verify') or {}).get('build') == 'unsupported':
        return None
    return SUPPORTED['game'].get('recover_output') or None


def recover_listing(c):
    """Names, sizes and hashes of what this PC recovered (no code): which files differ from the reference is read
    from it. The logs zip takes it."""
    rows = ['path\tbytes\tsha256']
    for d in ('src', 'assemblies', 'stubs'):
        root = c.p('recover', d)
        for dp, dns, fns in os.walk(root):
            dns.sort()
            for fn in sorted(fns):
                p = os.path.join(dp, fn)
                rel = os.path.relpath(p, root).replace(os.sep, '/')
                rows.append(f'{d}/{rel}\t{os.path.getsize(p)}\t{file_sha256(p)[:16]}')
    with open(c.p('recover', RECOVER_FILES), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(rows) + '\n')
    return len(rows) - 1


def recover_run(c):
    """Rewind's source for one APK is the same on every PC we have seen it made on, and the repairs are written for
    exactly that text. A PC that recovers something else (issue 8: one constructor call more, and the repair stage
    stopped at patch 099 on every retry because the stage was up to date) gets a second run. When that differs too
    the conversion goes on (the difference may be in a file no repair touches) with the listing written."""
    rec = recover_once(c)
    ref = recover_reference(c)
    listing = c.p('recover', RECOVER_FILES)
    if not ref:
        return rec
    if rec['output'] != ref:
        first = rec['output']
        log('recover: this is not the code this game build gives on other PCs. Running it once more')
        for n in os.listdir(c.p('recover', 'runs')):       # the first run's own words are kept for the report
            m = re.fullmatch(r'(g\d+)(\.log|\.unemitted\.tsv)', n)
            if m:
                shutil.copyfile(c.p('recover', 'runs', n), c.p('recover', 'runs', m[1] + '.first' + m[2]))
        rec = recover_once(c)
        rec['first_output'] = first
    rec['reference'] = 'same' if rec['output'] == ref else 'differs'
    if rec['reference'] == 'differs':
        n = recover_listing(c)
        again = 'the same result twice' if rec.get('first_output') == rec['output'] else 'two different results'
        log(f'recover: DIFFERS from the reference ({again}). The repairs are made for the reference, so a later stage '
            f'may stop. {n} files listed in {listing}')
    else:
        if rec.get('first_output'):
            log('recover: the second run gave the reference')
        if os.path.isfile(listing):
            os.remove(listing)
    return rec


def recover_again(c, rec):
    """An up-to-date recover stage that is run again all the same: its result is not the reference and no second run
    has been made for it yet (a record from before the check, or from before the reference was pinned)."""
    ref = recover_reference(c)
    return bool(ref) and rec.get('output') != ref and rec.get('reference') != 'differs'


def recover_out(c):
    return text_digest(*(tree_digest(c.p('recover', d))[0] for d in ('src', 'assemblies', 'stubs')))


def load_sanitize(c):
    spec = importlib.util.spec_from_file_location('recomp_sanitize', c.sanitize_py)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sanitize_fp(c):
    return text_digest('sanitize', c.m.stage('recover')['output'], file_sha256(c.sanitize_py))


def sanitize_run(c):
    mod = load_sanitize(c)
    mod.SRC = c.p('recover', 'src')
    mod.DST = c.p('sanitize', 'src')
    os.makedirs(mod.DST, exist_ok=True)
    buf = io.StringIO()
    with redirect_stdout(buf):
        mod.main()
    open(c.p('sanitize', 'sanitize.log'), 'w', encoding='utf-8').write(buf.getvalue())
    d, n, size = tree_digest(mod.DST)
    log(f'sanitize: {n} files')
    return {'files': n, 'output': d}


def sanitize_out(c):
    return tree_digest(c.p('sanitize', 'src'))[0]


DERIVE = os.path.join(HERE, 'derive')


def derive_fp(c):
    return text_digest('derive', c.m.stage('verify')['output'], c.m.stage('recover')['output'],
                       tree_digest(DERIVE, ('.py', '.json'))[0] if os.path.isdir(DERIVE) else 'none',
                       file_sha256(os.path.join(c.patches, f'000_build_map.{SUPPORTED["game"]["build"]}.tsv')))


def derive_run(c):
    """The game-data tables the patches read (string literals, assembly attributes, hand poses, the Highlight resource),
    made from this APK and its recovered assemblies by recomp/derive (wp-export's). The patch stage passes the folder
    as RECOMP_DERIVED (port/patches/_lib.py's build_table looks there first once wp-export's _lib.py is in)."""
    out = c.p('derive')
    empty_dir(out)
    if not os.path.isfile(os.path.join(DERIVE, 'tables.py')):
        log('derive: SKIPPED (recomp/derive not present): the patches use the tables in port/patches')
        return {'skipped': True, 'output': 'skipped'}
    sys.path.insert(0, os.path.dirname(HERE))
    from recomp.derive import derive
    written = derive(c.apk, c.p('recover'), out, build=SUPPORTED['game']['build'])
    log(f'derive: {len(written)} tables')
    return {'tables': written, 'output': derive_out(c)}


def derive_out(c):
    rec = c.m.stage('derive')
    if rec and rec.get('skipped'):
        return 'skipped'
    return tree_digest(c.p('derive'))[0]


def patch_list(c):
    return sorted(glob.glob(os.path.join(c.patches, '[0-9][0-9][0-9]_*.py')))


VENDOR_MANAGED = ('FMODUnity', 'FMODUnityHaptics', 'FMODUnityResonance')


def vendor_managed_dir(c):
    """Where FMOD for Unity's managed assemblies come from: the player's Managed folder (vendor-included player) or
    --vendor (vendor-stripped public player: the player's own FMOD build). Both the patch stage (the compiler-guided
    patches compile Footlong, which references FMODUnity) and the compile stage need them; without them the guided
    compiles fail differently and the patched tree diverges (seen 2026-12-09: patch 099). Returns None when the player
    has them; stops with a clear message when neither has them (FMOD is required)."""
    player = c.need('player', 'compiling')
    if all(os.path.isfile(os.path.join(player, n + '.dll')) for n in VENDOR_MANAGED):
        return None
    if c.a.vendor and all(os.path.isfile(os.path.join(c.a.vendor, n + '.dll')) for n in VENDOR_MANAGED):
        return os.path.abspath(c.a.vendor)
    variant = (c.player_info() or {}).get('vendor', '?')
    raise SystemExit(f'FMOD for Unity ({", ".join(n + ".dll" for n in VENDOR_MANAGED)}) is in neither the player\'s Managed '
                     f'folder (empty player vendor variant: {variant}) nor --vendor. FMOD is required: give --vendor <folder '
                     'with FMOD for Unity 2.03.12 built for this player (recomp/player/build_vendor.py)>.')


def compile_env(c):
    gens = c.generators()
    vendor = vendor_managed_dir(c)
    extra = [c.p('recover', 'stubs')] + ([vendor] if vendor else [])
    return {'RECOMP_CSC': c.csc(), 'RECOMP_PLAYER': c.need('player', 'compiling'),
            'RECOMP_FALLBACK': c.p('recover', 'assemblies'), 'RECOMP_EXTRA_REFS': os.pathsep.join(extra),
            'RECOMP_GEN_ENTITIES': gens['entities'] or '', 'RECOMP_GEN_UNITY': gens['unity'] or '',
            'RECOMP_CORE_REFS': os.pathsep.join(c.core_dirs())}


def patch_fp(c):
    env = compile_env(c) if c.a.ugate == 'shim' else {}
    vend = [tree_digest(d, ('.dll',))[0] for d in env.get('RECOMP_EXTRA_REFS', '').split(os.pathsep)[1:] if d]
    return text_digest('patch', c.m.stage('sanitize')['output'], c.m.stage('derive')['output'], json.dumps(vend),
                       tree_digest(c.patches)[0],
                        *(file_sha256(os.path.join(HERE, 'recomplib', n)) for n in ('patchrun.py', 'ugate_shim.py', 'compile.py')),
                        file_sha256(C.DESCRIPTION),
                        json.dumps(SUPPORTED['patch'], sort_keys=True),
                        c.a.ugate, file_sha256(c.a.ugate[5:]) if c.a.ugate.startswith('file:') else '', json.dumps(sorted((k, v) for k, v in env.items() if k != 'RECOMP_FALLBACK')))


def patch_tree(c):
    """The repaired tree; it sits where a Unity project keeps it (Assets/Recovered), so source paths seen by the
    generators are the ones Unity's build sees"""
    return c.p('patch', 'project', 'Assets', 'Recovered')


def patch_run(c):
    tree, reports, tmp = patch_tree(c), c.p('patch', 'reports'), c.p('patch', 'tmp')
    for d in (tree, reports, tmp):
        empty_dir(d)
    shutil.copytree(c.p('sanitize', 'src'), tree, dirs_exist_ok=True)
    env = dict(os.environ, PORT_SRC=tree, PORT_REPORTS=reports, PORT_GAME_VERSION=SUPPORTED['game']['build'],
               RECOMP_LIBIL2CPP=c.p('unpack', 'libil2cpp.so'), RECOMP_METADATA=c.p('unpack', 'global-metadata.dat'),
               RECOMP_REWIND_OUT=c.p('recover'), RECOMP_UGATE=c.a.ugate, TMP=tmp, TEMP=tmp, TMPDIR=tmp,
               RECOMP_DERIVED=c.p('derive'),   # the game-data tables made from this APK (recomp/derive, wp-export)
               PYTHONDONTWRITEBYTECODE='1')
    if c.a.ugate == 'shim':
        env.update(compile_env(c))
    else:
        env['PORT_REWIND_OUT_NOTE'] = 'real ugate uses _analysis/<build>/rewind_out/assemblies as fallback'
    if c.a.keep_going:
        env['PORT_KEEP_GOING'] = '1'
    runner = os.path.join(HERE, 'recomplib', 'patchrun.py')
    failed, times = [], {}
    plist = patch_list(c)
    log(f'patch: {len(plist)} patches, compiler-guided ones via the {c.a.ugate} gate')
    effects, log_pos = (PatchEffects(tree) if c.a.patch_effects else None), 0
    landing = RepairLanding(tree) if c.a.patch_effects else None
    with open(c.p('patch', 'patch.log'), 'w', encoding='utf-8') as lf:
        for p in plist:
            name = os.path.basename(p)
            lf.write(f'== {name}\n'); lf.flush()
            t0 = time.time()
            rc = subprocess.call([sys.executable, runner, p], env=env, cwd=c.root, stdout=lf, stderr=subprocess.STDOUT)
            times[name[:3]] = round(time.time() - t0, 1)
            if effects:
                lf.flush()
                with open(c.p('patch', 'patch.log'), encoding='utf-8', errors='replace') as rf:
                    rf.seek(log_pos)
                    said = rf.read()
                    log_pos = rf.tell()
                effects.after(name, rc, said.splitlines())
                landing.after(name)
            if rc:
                lf.write(f'!! {name} exit {rc}\n'); lf.flush()
                failed.append(name)
                if not c.a.keep_going:
                    raise SystemExit(f'patch {name} failed (exit {rc}); see {c.p("patch", "patch.log")}' + recover_differs_note(c))
    if effects:
        # before the failures stop the stage: a build move is exactly when patches fail and the record is wanted
        effects.save(c.p('patch', 'effects.json'), SUPPORTED['game']['build'])
        landing.save(c.p('patch', 'landing.json'), SUPPORTED['game']['build'])
        log(f'patch: what each patch changed is in {c.p("patch", "effects.json")}')
    if failed:
        raise SystemExit(f'{len(failed)} patches failed: {", ".join(failed)}; see {c.p("patch", "patch.log")}' + recover_differs_note(c))
    slow = sorted(times.items(), key=lambda kv: -kv[1])[:8]
    d, n, size = tree_digest(tree)
    log(f'patch: done, {n} files; slowest: ' + ', '.join(f'{k} {v}s' for k, v in slow))
    return {'patches': len(plist), 'patch_seconds': times, 'files': n, 'output': d}


def recover_differs_note(c):
    """the end of a failed patch's message when the code this PC recovered is not the reference (RECOVER_DIFFERS is
    what rl_build.py looks for)"""
    if (c.m.stage('recover') or {}).get('reference') != 'differs':
        return ''
    return f'. {RECOVER_DIFFERS} (see {c.p("recover", RECOVER_FILES)})'


RECOVER_DIFFERS = 'The game code recovered on this PC differs from the reference'


def patch_out(c):
    return tree_digest(patch_tree(c))[0]


def outside_dirs(c, desc=None):
    """[(project folder, repo folder)] of assemblies whose source is not the recovered tree (PortTest.Game: the kit)."""
    desc = desc or C.load_description()
    return [(e['dir'], os.path.join(c.root, *e['repo_dir'].split('/'))) for e in desc['assemblies'] if e.get('repo_dir')]


def compile_fp(c):
    env = compile_env(c)
    player = env['RECOMP_PLAYER']
    return text_digest('compile', c.m.stage('patch')['output'], file_sha256(C.DESCRIPTION), file_sha256(env['RECOMP_CSC']),
                       tree_digest(player, ('.dll',))[0], json.dumps(c.generators(), sort_keys=True),
                       json.dumps([tree_digest(d, ('.dll',))[0] for d in c.core_dirs()]),
                       json.dumps([tree_digest(r, ('.cs',))[0] for _, r in outside_dirs(c)]),
                       json.dumps([tree_digest(d, ('.dll',))[0] for d in env['RECOMP_EXTRA_REFS'].split(os.pathsep)[1:]]),
                       file_sha256(os.path.join(HERE, 'recomplib', 'compile.py')))


def compile_run(c):
    env = compile_env(c)
    outd = c.p('compile')
    empty_dir(outd)
    # the kit's PortTest.Game is compiled with the game (it references the game assemblies): its sources go where the
    # Unity project has them, beside Assets/Recovered
    for pdir, rdir in outside_dirs(c):
        dst = os.path.join(c.p('patch', 'project'), *pdir.split('/'))
        empty_dir(dst)
        for dp, _, fns in os.walk(rdir):
            for fn in fns:
                if fn.endswith('.cs'):
                    q = os.path.join(dst, os.path.relpath(os.path.join(dp, fn), rdir))
                    os.makedirs(os.path.dirname(q), exist_ok=True)
                    shutil.copy2(os.path.join(dp, fn), q)
    compiled, results = C.compile_tree(patch_tree(c), outd, env['RECOMP_CSC'], env['RECOMP_PLAYER'],
                                       env['RECOMP_EXTRA_REFS'].split(os.pathsep), c.generators(), log, core_dirs=c.core_dirs(),
                                       project=c.p('patch', 'project'))
    hashes = {asm: file_sha256(dll) for asm, dll in compiled.items()}
    return {'assemblies': results, 'dll_sha256': hashes, 'output': compile_out(c)}


def compile_out(c):
    return tree_digest(c.p('compile'), ('.dll',))[0]


# Unity's IL post-processors, by the assembly that holds them. Burst's is left out by default: its direct-call stubs
# recurse forever in a player whose lib_burst_generated lacks the game's entry points (recomp/player/SPIKES.md 2.5.4).
ILPP_ALL = ['Unity.Entities.CodeGen', 'Unity.Collections.CodeGen', 'Unity.Burst.CodeGen']


def ilpp_codegen(c):
    return [n for n in ILPP_ALL if n != 'Unity.Burst.CodeGen' or c.a.ilpp_burst != 'off']


def ilpp_fp(c):
    if not codegen_source(c):
        return text_digest('ilpp', 'skipped', c.m.stage('compile')['output'])
    if c.a.ilpp_codegen:
        d = os.path.abspath(c.a.ilpp_codegen)
        cg = json.dumps([file_sha256(os.path.join(d, n + '.dll')) for n in ilpp_codegen(c)])
    else:
        pk = os.path.abspath(c.a.unity_packages)
        cg = json.dumps([tree_digest(os.path.join(pk, PACKAGES[k], src), ('.cs',))[0] for src, k in CG.CODEGEN.values()])
    return text_digest('ilpp', c.m.stage('compile')['output'], c.a.ilpp_burst, cg,
                       json.dumps([tree_digest(p, ('.dll',))[0] for p in ilpp_probes(c) if os.path.isdir(p)]),
                       tree_digest(os.path.join(HERE, 'tools'))[0], file_sha256(os.path.join(HERE, 'recomplib', 'codegen.py')))


def metadata_counts(tool, dll):
    """Burst stub members and ISystem forwarders in a DLL, from MetaSurface's full surface listing."""
    lines = subprocess.run(['dotnet', tool, 'surface', dll, '--all'], capture_output=True, encoding='utf-8', errors='replace', check=True).stdout.splitlines()
    burst = [l for l in lines if '$BurstDirectCall' in l or '$BurstManaged' in l or '$BurstDirectCallInitializer' in l
             or '$PostfixBurstDelegate' in l]
    fwd = [l for l in lines if re.search(r' method static \S+ __codegen__On\w*\(', l)]
    return {'burst_stub_lines': len(burst), 'forwarders': len(fwd)}


def netstandard_dll(c):
    return next((os.path.join(d, 'netstandard.dll') for d in c.core_dirs() if os.path.isfile(os.path.join(d, 'netstandard.dll'))), None)


def build_stand_ins(c, csc, tools):
    """Our stand-ins for the editor's Unity.CompilationPipeline.Common and UnityEditor.CoreModule (.NET Standard)."""
    ns = netstandard_dll(c)
    common = dotnet.build_tool('Unity.CompilationPipeline.Common', csc, tools, src='ilpp/CompilationPipelineCommon.cs',
                               target='library', netstandard=ns)
    stub_dir = os.path.join(tools, 'editor_stub')
    dotnet.build_tool('UnityEditor.CoreModule', csc, stub_dir, src='ilpp/UnityEditorCoreModuleStub.cs', target='library',
                      netstandard=ns)
    return common, stub_dir


# folder names of the Unity packages inside --unity-packages (as bootstrap.py lays them out)
PACKAGES = {'entities': 'com.unity.entities', 'collections': 'com.unity.collections', 'burst': 'com.unity.burst',
            'cecil': 'com.unity.nuget.mono-cecil'}


def codegen_source(c):
    return c.a.ilpp_codegen or c.a.unity_packages


def ilpp_probes(c):
    """Where the post-processors find Mono.Cecil and Unity.Cecil.Awesome (and Burst's Cecil, if Burst's runs)."""
    if c.a.ilpp_probe:
        return [os.path.abspath(p) for p in c.a.ilpp_probe]
    pk = os.path.abspath(c.a.unity_packages)
    return [os.path.join(pk, PACKAGES['cecil']), os.path.join(pk, PACKAGES['entities'], 'Unity.Entities.CodeGen'),
            os.path.join(pk, PACKAGES['burst'], 'Unity.Burst.CodeGen')]


def ilpp_run(c):
    """Unity's IL post-processors run by our host (recomp/tools/ilpp) with a stand-in for the editor's interface
    assembly: Entities (ISystem forwarders, type registry) and Collections (job reflection registration). Burst's only
    with --ilpp-burst fallback (and then with managed fallbacks). Verified: no Burst stub left unless asked for."""
    outd = c.p('ilpp')
    empty_dir(outd)
    if not codegen_source(c):
        log('ilpp: SKIPPED (no --ilpp-codegen and no --unity-packages): ISystem forwarders and type registries are '
            'missing; the game\'s unmanaged systems cannot be created')
        return {'skipped': True, 'output': ilpp_out(c)}
    env = compile_env(c)
    tools = c.p('tools')
    common, stub_dir = build_stand_ins(c, env['RECOMP_CSC'], tools)
    host = dotnet.build_tool('IlppHost', env['RECOMP_CSC'], tools, extra_refs=[common], src='ilpp/IlppHost.cs')
    surface = dotnet.build_tool('MetaSurface', env['RECOMP_CSC'], tools)
    if c.a.ilpp_codegen:
        codegen = os.path.abspath(c.a.ilpp_codegen)
    else:
        # built here from the packages' own source (no editor): Entities and Collections CodeGen
        codegen = os.path.join(tools, 'codegen')
        pk = os.path.abspath(c.a.unity_packages)
        for asm, (_, key) in CG.CODEGEN.items():
            CG.build(asm, os.path.join(pk, PACKAGES[key]), codegen, env['RECOMP_CSC'], env['RECOMP_PLAYER'], c.core_dirs(),
                     cecil_dir(c), tools, os.path.join(pk, PACKAGES['entities'], 'Unity.Entities.CodeGen'), log)
    probes = [tools, stub_dir] + ilpp_probes(c) + [env['RECOMP_PLAYER']]
    henv = dict(os.environ)
    if c.a.ilpp_burst == 'fallback':
        henv['UNITY_BURST_ENABLE_MANAGED_FALLBACKS_IN_PLAYER_BUILDS'] = '1'
    desc = C.load_description()
    results = {}
    for entry in desc['assemblies']:
        asm = entry['name']
        dll = os.path.join(c.p('compile'), asm + '.dll')
        if not os.path.exists(dll):
            continue
        refs = re.findall(r'^-r:"(.+)"$', open(os.path.join(c.p('compile'), asm + '.rsp'), encoding='utf-8').read(), re.M)
        defines = [d for d in desc['defines'] if d not in entry.get('defines_remove', [])] + entry.get('defines_add', [])
        rf, df = os.path.join(outd, asm + '.refs'), os.path.join(outd, asm + '.defines')
        open(rf, 'w', encoding='utf-8').write('\n'.join(refs) + '\n')
        open(df, 'w', encoding='utf-8').write('\n'.join(defines) + '\n')
        cmd = ['dotnet', host, '--in', dll, '--pdb', os.path.join(c.p('compile'), asm + '.pdb'), '--out', outd,
               '--refs-file', rf, '--defines-file', df]
        for n in ilpp_codegen(c):
            cmd += ['--ilpp', os.path.join(codegen, n + '.dll')]
        for p in probes:
            cmd += ['--probe', p]
        r = subprocess.run(cmd, capture_output=True, encoding='utf-8', errors='replace', env=henv)
        open(os.path.join(outd, asm + '.log'), 'w', encoding='utf-8').write(r.stdout + r.stderr)
        changed = [l.split(':')[0] for l in r.stdout.splitlines() if l.endswith('bytes)')]
        if r.returncode:
            raise SystemExit(f'IL post-processing of {asm} failed, see {os.path.join(outd, asm + ".log")}')
        counts = metadata_counts(surface, os.path.join(outd, asm + '.dll'))
        results[asm] = {'processed_by': [x.split('.')[-1] for x in changed], **counts}
        if changed:
            log(f'ilpp: {asm:36s} {", ".join(results[asm]["processed_by"])}; forwarders {counts["forwarders"]}, '
                f'Burst stub members {counts["burst_stub_lines"]}')
        if c.a.ilpp_burst == 'off' and counts['burst_stub_lines']:
            raise SystemExit(f'ilpp: {asm} has {counts["burst_stub_lines"]} Burst direct-call members although Burst\'s '
                             'post-processor was not run')
    total = sum(v['forwarders'] for v in results.values())
    log(f'ilpp: ISystem forwarders in all: {total}')
    return {'assemblies': results, 'forwarders': total, 'burst': c.a.ilpp_burst, 'output': ilpp_out(c)}


def ilpp_out(c):
    return tree_digest(c.p('ilpp'), ('.dll',))[0]


def stubs_fp(c):
    return text_digest('stubs', c.m.stage('recover')['output'], c.m.stage('ilpp')['output'], c.m.stage('compile')['output'],
                       cecil_dir(c) or '', file_sha256(os.path.join(HERE, 'tools', 'QuietStubs.cs')),
                       tree_digest(os.path.abspath(c.need('player', 'stubs')), ('.dll',))[0])


def cecil_dir(c):
    for p in [c.a.cecil] + (ilpp_probes(c) if codegen_source(c) else []):
        if p and os.path.isfile(os.path.join(p, 'Mono.Cecil.dll')):
            return os.path.abspath(p)
    return None


def stubs_run(c):
    """The final DLL set in <out>: the compiled (and post-processed) assemblies plus the four signature stubs from the
    APK made inert where Unity calls them on its own (QuietStubs, REPAIRS #315; needs Mono.Cecil)."""
    env = compile_env(c)
    outd = c.p('stubs')
    empty_dir(outd)
    cec = cecil_dir(c)
    if not cec:
        raise SystemExit('stubs: Mono.Cecil.dll not found: give --cecil <com.unity.nuget.mono-cecil folder>')
    tools = c.p('tools', 'quietstubs')
    os.makedirs(tools, exist_ok=True)
    for n in ('Mono.Cecil.dll',):
        shutil.copy2(os.path.join(cec, n), tools)
    qs = dotnet.build_tool('QuietStubs', env['RECOMP_CSC'], tools, extra_refs=[os.path.join(cec, 'Mono.Cecil.dll')])
    # Unity's engine modules only (as the developer build's stubs were made): with package assemblies visible too, 11
    # more Oculus.VR types count as components and lose their constructors' throw
    eng = c.p('tools', 'engine_modules')
    empty_dir(eng)
    player = env['RECOMP_PLAYER']
    for fn in os.listdir(player):
        if fn == 'UnityEngine.dll' or (fn.startswith('UnityEngine.') and fn.endswith('Module.dll')):
            shutil.copy2(os.path.join(player, fn), eng)
    rec = {}
    for n in SUPPORTED['rewind']['stubs']:
        r = subprocess.run(['dotnet', qs, c.p('recover', 'stubs', n + '.dll'), os.path.join(outd, n + '.dll'), eng],
                           capture_output=True, encoding='utf-8', errors='replace')
        if r.returncode:
            raise SystemExit(f'QuietStubs failed on {n}:\n{r.stdout}{r.stderr}')
        rec[n] = r.stdout.strip().splitlines()[-1]
    # the final DLL set: <work>/dlls (what assemble adds to the player)
    dlls = c.p('dlls')
    empty_dir(dlls)
    ilpp_dir = c.p('ilpp')
    for fn in sorted(os.listdir(c.p('compile'))):
        if fn.endswith('.dll'):
            src = os.path.join(ilpp_dir, fn) if os.path.exists(os.path.join(ilpp_dir, fn)) else os.path.join(c.p('compile'), fn)
            shutil.copy2(src, dlls)
    for n in SUPPORTED['rewind']['stubs']:
        shutil.copy2(os.path.join(outd, n + '.dll'), dlls)
    final = {fn: file_sha256(os.path.join(dlls, fn)) for fn in sorted(os.listdir(dlls))}
    log(f'stubs: {len(rec)} stubs quieted; {len(final)} DLLs in {dlls}')
    return {'quietstubs': rec, 'dll_sha256': final, 'output': stubs_out(c)}


def stubs_out(c):
    return text_digest(tree_digest(c.p('stubs'), ('.dll',))[0], tree_digest(c.p('dlls'), ('.dll',))[0])


# ---------------------------------------------------------------------------------- content and assembly (wp-player)
# Both are wp-player's scripts in recomp/player/, called as they are; each keeps its own manifest.

def player_script(c, name):
    p = os.path.join(HERE, 'player', name)
    return p if os.path.isfile(p) else None


def content_fp(c):
    if not c.a.data:
        return text_digest('content', 'skipped')
    st = os.stat(c.a.data)
    script = player_script(c, 'convert_content.py')
    # add-on modules beside the content file (footlong.preorder_meta.hdog: convert_content.py takes them along)
    # (and in RECOMP_ADDONS_DIR, the release's own <data>/addons)
    addons = []
    for d in (os.environ.get('RECOMP_ADDONS_DIR'), os.path.dirname(os.path.abspath(c.a.data))):
        if os.environ.get('RECOMP_ADDONS_OFF') == '1':       # the player chose not to import add-ons
            break
        for n in sorted(os.listdir(d)) if d and os.path.isdir(d) else []:
            if n.lower().startswith('footlong.') and n.lower().endswith('.hdog') and n.lower() != os.path.basename(c.a.data).lower():
                s2 = os.stat(os.path.join(d, n))
                addons.append((n.lower(), s2.st_size, s2.st_mtime_ns))
    return text_digest('content', c.m.stage('verify')['output'], os.path.abspath(c.a.data), st.st_size, st.st_mtime_ns,
                       file_sha256(script) if script else 'none', c.a.content_jobs or '', *([repr(addons)] if addons else []))


# A PC with less than 16 GB: two content workers at most. A worker holds about 0.5 GB, up to 2.3 GB for the largest
# bundle (build_test_content.entry_cost); two of those and the conversion itself stay within what an 8 GB PC has free
# with Windows paging, and the conversion still starts one entry alone when memory is short (it never waits for more).
CONTENT_JOBS_LOW = 2


def content_jobs(c):
    """the content conversion's --jobs: --content-jobs, two on a PC with less than 16 GB, else its own choice (None)"""
    if c.a.content_jobs:
        return c.a.content_jobs
    return CONTENT_JOBS_LOW if getattr(c, 'low_memory', False) else None


def content_run(c, started=None, background=False):
    script = player_script(c, 'convert_content.py')
    if not c.a.data or not script:
        log('content: SKIPPED (' + ('no --data <footlong.base.hdog>' if not c.a.data else 'recomp/player/convert_content.py not found') + ')')
        return {'skipped': True, 'output': 'skipped'}
    cmd = [sys.executable, script, c.apk, '--out', c.p('content'), '--container', os.path.abspath(c.a.data)]
    if os.environ.get('RECOMP_ALLOW_UNKNOWN_BUILD') == '1':
        cmd.append('--allow-unknown')
    jobs = content_jobs(c)
    if jobs:
        cmd += ['--jobs', str(jobs)]
    log('content: ' + os.path.basename(script) + ' (resumable on its own; see <work>/content/recomp_content.json)'
        + (f'; under 16 GB: {jobs} workers at most' if c.low_memory and not c.a.content_jobs else ''))
    watch = c.watch
    res = procmon.run(cmd, cwd=c.root, log=c.p('content.log'), started=started, background=background, **watch)
    if res['killed'] and jobs != 1:
        # The conversion chooses its workers by the free memory and holds back while it is short; if the machine
        # still ran out (another program took the memory meanwhile), one more try with fewer workers before giving up:
        # two, or one where it had two at most already (a PC with less than 16 GB).
        fewer = 1 if jobs and jobs <= 2 else 2
        log(f'content: memory ran short; trying once more with {"1 worker" if fewer == 1 else "2 workers"} '
            '(slower, needs far less memory)')
        keep = c.p('content.log') + '.first'
        if os.path.exists(keep):
            os.remove(keep)
        os.replace(c.p('content.log'), keep)
        again = [x for i, x in enumerate(cmd) if x != '--jobs' and (i == 0 or cmd[i - 1] != '--jobs')] + ['--jobs', str(fewer)]
        res = procmon.run(again, cwd=c.root, log=c.p('content.log'), started=started, background=background, **watch)
    if res['min_free'] is not None:
        log(f'content: least free memory {procmon.gb(res["min_free"])} GB'
            + (f', with the page file {procmon.gb(res["min_commit"])} GB' if res.get('min_commit') is not None else ''))
    if res['killed'] or res['rc']:
        raise SystemExit(f'content conversion failed (exit {res["rc"]}'
                         f'{", low memory: " + procmon.stopped_why(watch) if res["killed"] else ""}), '
                         f'see {c.p("content.log")}')
    return {'wall_s': res['wall_s'], 'peak_private_gb': procmon.gb(res['peak_private']),
            'output': file_sha256(c.p('content', 'recomp_content.json'))}


CONTENT_BESIDE_GB = 24   # --content-beside auto: machines with at least this much memory
# The content conversion starts when this stage is done. Not earlier: beside the Rewind runs, both fight for every
# processor (measured 2026-12-10: recover 287 s in place of 104 s, content 371 s in place of 253 s). The stages after
# it (the patches above all) mostly use one processor at a time.
BESIDE_AFTER = 'recover'


class ContentBeside:
    """The content stage run beside the code stages (it needs only the APK and the container, not the code). Started
    once `recover` is done; the stage loop takes its result when it reaches `content`. What it writes is the same as
    when it runs in its place: the same script with the same arguments."""

    def __init__(self, c):
        self.c, self.proc, self.t0 = c, None, time.time()
        self.ex = concurrent.futures.ThreadPoolExecutor(1)
        self.fp = content_fp(c)
        # below normal priority: its workers take every processor otherwise and the code stages, which decide when
        # the build ends, run half as fast (measured: patch 319 s in place of 209 s)
        self.future = self.ex.submit(content_run, c, self._started, True)

    def _started(self, p):
        self.proc = p

    def result(self):
        try:
            return self.future.result()
        finally:
            self.ex.shutdown(wait=False)

    def stop(self):
        """the build is ending early: do not leave the conversion (and its workers) running on their own"""
        procmon.kill_tree(self.proc)
        self.ex.shutdown(wait=False)


def content_beside_wanted(c, wanted, force=()):
    """Whether to start the content stage early: asked for, has its input, has work to do, and the machine is big
    enough for it to run beside Rewind (--content-beside yes|no decides it outright)."""
    if 'content' not in wanted or not c.a.data or not player_script(c, 'convert_content.py') or c.a.content_beside == 'no':
        return False
    if len([s for s in wanted if s != 'content']) < 3:
        return False   # nothing much to run beside
    rec = c.m.stage('content')
    forced = any(s in force for s in STAGES[:STAGES.index('content') + 1])
    if rec and not forced and rec.get('input') == content_fp(c):
        try:
            if content_current(c, rec):
                return False   # already done
        except (OSError, KeyError, TypeError):
            pass
    if c.a.content_beside == 'yes':
        return True
    if getattr(c, 'low_memory', False):
        return False   # under 16 GB: one heavy step at a time
    total, _ = procmon.machine_memory()
    return total >= CONTENT_BESIDE_GB * 2**30


def content_out(c):
    rec = c.m.stage('content')
    if rec and rec.get('skipped'):
        return 'skipped'
    return file_sha256(c.p('content', 'recomp_content.json'))


TEXTURES_RUNNING = 'textures.running'   # in <work>: the texture stage started and has not finished yet


def mipgroups():
    sys.path.insert(0, os.path.join(HERE, 'player'))
    import mipgroups as MG
    return MG


def content_current(c, rec):
    """The content stage's output (the hash of its record) is still the recorded one. The texture stage after it
    rewrites module files and brings the record up to date with them (convert_content.py's stages stay up to date), so
    a record changed by that stage alone counts as current: a run of it that was stopped or failed (TEXTURES_RUNNING is
    still there: it goes on), or 0.2.13's texture quality options, built outside this manifest. The record as it is
    becomes the content stage's output then, and nothing is converted again."""
    out = content_out(c)
    if out == rec.get('output'):
        return True
    if rec.get('skipped'):
        return False
    try:
        ours = os.path.exists(c.p(TEXTURES_RUNNING)) or mipgroups().record_ours(c.p('content'))
    except Exception:  # noqa: BLE001 - not sure: the content stage runs and finds out
        ours = False
    if ours:
        log('content: its record changed with the texture stage only; the content stays as converted')
        rec['output'] = out
        c.m.save()
    return ours


def textures_fp(c):
    rec = c.m.stage('content')
    MG = mipgroups()
    return text_digest('textures', rec.get('input'), bool(rec.get('skipped')), MG.VERSION, MG.RULE, MG.GROUP)


def textures_run(c):
    """The texture quality options (recomp/player/mipgroups.py --game): the converted content's world textures join the
    mipmap limit group the in-game Texture Quality row moves, in <work>/content; each rewritten file is linked into
    <out>/Content at once (the old copy's space comes back then), and assemble links all of it again next. Tagged files
    are left as they are, so a stopped run goes on where it was. Never the reason a build fails: without it the game
    greys the row out (the stamp is missing or stale), and the next build tries again."""
    if c.m.stage('content').get('skipped'):
        log('textures: SKIPPED (no content)')
        return {'skipped': True, 'output': 'skipped'}
    work = c.p('content')
    open(c.p(TEXTURES_RUNNING), 'w').close()
    cmd = [sys.executable, player_script(c, 'mipgroups.py'), work, '--game', os.path.join(c.out, 'Content')]
    tail = []
    with open(c.p('textures.log'), 'w', encoding='utf-8') as f:
        p = subprocess.Popen(cmd, cwd=c.root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8',
                             errors='replace')
        try:
            for line in p.stdout:
                f.write(line)
                f.flush()
                m = re.match(r'^\[mipgroups\] (\d+) %$', line.strip())
                if m:
                    log(f'textures: {m.group(1)} %')
                elif line.strip():
                    tail = (tail + [line.strip()])[-3:]
            rc = p.wait()
        except BaseException:
            procmon.kill_tree(p)
            raise
    if rc:
        MG = mipgroups()
        if not MG.up_to_date(work) and os.path.exists(os.path.join(work, MG.STAMP)):
            os.remove(os.path.join(work, MG.STAMP))      # stale: assemble must not link it into the game folder
        log(f'textures: not built ({tail[-1] if tail else f"exit {rc}"}); the Texture Quality row stays greyed out '
            f'until the next build. See {c.p("textures.log")}')
        return {'failed': True, 'output': 'failed'}
    rec = c.m.stage('content')
    rec['output'] = content_out(c)      # its record changed with the files (see content_current)
    c.m.save()
    os.remove(c.p(TEXTURES_RUNNING))
    st = mipgroups().read_stamp(work) or {}
    log(f'textures: {st.get("tagged")} textures in the group')
    return {'output': textures_out(c), 'tagged': st.get('tagged')}


def textures_out(c):
    rec = c.m.stage('textures')
    if rec and rec.get('skipped'):
        return 'skipped'
    MG = mipgroups()
    work = c.p('content')
    return file_sha256(os.path.join(work, MG.STAMP)) if MG.up_to_date(work) else 'not tagged'


def empty_player(c):
    return os.path.abspath(c.a.empty_player) if c.a.empty_player else None


XR_LAYER_SRC = os.path.join(HERE, 'player', 'xr_layer')   # RETUBED's OpenXR layer for the Vulkan start


def xr_layer_tools():
    """recomp/player/xr_layer/build_xr_layer.py as a module"""
    if XR_LAYER_SRC not in sys.path:
        sys.path.insert(0, XR_LAYER_SRC)
    import build_xr_layer
    return build_xr_layer


def xr_layer_fp(c):
    """what the layer in the game folder depends on: its source and whether the compiler is there (installing it
    later assembles the game again, now with the layer). '' with --no-xr-layer."""
    if c.a.no_xr_layer:
        return ''
    BX = xr_layer_tools()
    tools = bool(BX.find_msvc_bin()) and bool(BX.find_kernel32_lib_dir())
    return text_digest('xr_layer', tools, *(file_sha256(os.path.join(XR_LAYER_SRC, f))
                                            for f in ('retubed_xr_layer.c', BX.MANIFEST, 'build_xr_layer.py')))


def xr_layer_build(c):
    """RETUBED's OpenXR layer for the Vulkan start (recomp/player/xr_layer), built into <work>/xr_layer for assemble.py
    with the compiler build_xr_layer.py finds (MSVC and the Windows SDK). The game works without it, so without a
    compiler or after a failed build the folder is assembled without it and one line says so. --no-xr-layer leaves it
    out without building. Returns the folder or None. The release's setup step passes --no-xr-layer: it places the
    layer the release carries."""
    if c.a.no_xr_layer:
        return None
    out = c.p('xr_layer')
    if os.path.isdir(out):
        shutil.rmtree(out)
    ok, why = xr_layer_tools().build_quietly(out)
    if not ok:
        log(f'assemble: OpenXR layer not built ({why}). The game works without it. It helps the start on Quest Link / '
            'Air Link and needs Visual Studio\'s C++ compiler and the Windows SDK')
        return None
    log('assemble: OpenXR layer built')
    return out


def assemble_fp(c):
    ep = empty_player(c)
    script = player_script(c, 'assemble.py')
    # game_settings.py decides what assemble writes into globalgamemanagers (--game-settings-from-apk): a change there
    # (e.g. the nav mesh agent settings, port/REPAIRS.md #566) must assemble an already built game again
    settings = player_script(c, 'game_settings.py')
    parts = [c.m.stage('stubs')['output'], c.m.stage('content')['output'],
             (c.m.stage('textures') or {}).get('output', ''), ep or '',
             tree_digest(ep)[0] if ep else '', file_sha256(script) if script else 'none', c.out,
             c.a.vendor or '', bool(c.a.settings_from_apk), c.a.content_mode,
             file_sha256(settings) if settings and c.a.settings_from_apk else 'none']
    layer = xr_layer_fp(c)
    if layer:      # without the layer the fingerprint stays what it was before the layer existed
        parts.append(layer)
    return text_digest('assemble', *parts)


def assemble_run(c):
    """The playable folder: wp-player's assemble.py (empty player + our DLLs + the content). Without an empty player or
    content, <out> gets the DLL set only."""
    script = player_script(c, 'assemble.py')
    ep = empty_player(c)
    if not ep or not script or c.m.stage('content').get('skipped'):
        why = 'no --empty-player' if not ep else 'recomp/player/assemble.py not found' if not script else 'no content'
        log(f'assemble: SKIPPED ({why}); the DLL set goes to {c.out}')
        os.makedirs(c.out, exist_ok=True)
        for fn in os.listdir(c.p('dlls')):
            shutil.copy2(c.p('dlls', fn), c.out)
        return {'skipped': True, 'output': tree_digest(c.out, ('.dll',))[0]}
    cmd = [sys.executable, script, '--player', ep, '--dlls', c.p('dlls'), '--content', c.p('content'), '--out', c.out,
           '--apk', c.apk, '--container', os.path.abspath(c.a.data), '--content-mode', c.a.content_mode, '--force']
    if c.a.vendor:
        cmd += ['--vendor', os.path.abspath(c.a.vendor)]
    if c.a.settings_from_apk:
        cmd += ['--game-settings-from-apk', c.apk]
    layer = xr_layer_build(c)
    if layer:
        cmd += ['--xr-layer', layer]
    log('assemble: ' + os.path.basename(script) + f' -> {c.out}')
    r = subprocess.run(cmd, cwd=c.root, capture_output=True, encoding='utf-8', errors='replace')
    open(c.p('assemble.log'), 'w', encoding='utf-8').write(r.stdout + r.stderr)
    if r.returncode:
        raise SystemExit(f'assembly failed (exit {r.returncode}), see {c.p("assemble.log")}:\n' + (r.stdout + r.stderr)[-1500:])
    for line in (r.stdout + r.stderr).splitlines():
        if line.startswith('WARNING'):
            log('assemble: ' + line)
    return {'output': assemble_out(c)}


def assemble_out(c):
    rec = c.m.stage('assemble')
    if rec and rec.get('skipped'):
        return tree_digest(c.out, ('.dll',))[0]
    f = os.path.join(c.out, 'recomp_assembly.json')
    return file_sha256(f) if os.path.exists(f) else 'missing'


FUNCS ={s: (globals()[s + '_fp'], globals()[s + '_run'], globals()[s + '_out']) for s in STAGES}


def main():
    ap = argparse.ArgumentParser(description='RETUBED converter (code half)', usage=__doc__)
    ap.add_argument('apk')
    ap.add_argument('--work', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--stages')
    ap.add_argument('--force', default='')
    ap.add_argument('--rewind')
    ap.add_argument('--threads', type=int)
    ap.add_argument('--recover-jobs', type=int, help='Rewind runs at a time (default: by free memory and cores)')
    ap.add_argument('--min-free-gb', type=float, default=None,
                    help='stop Rewind / the content conversion under this much free memory (default 1.5; on a PC with '
                         'less than 16 GB, by default: only when less than 1 GB is left with the page file)')
    ap.add_argument('--keep-runs', action='store_true')
    ap.add_argument('--player')
    ap.add_argument('--roslyn')
    ap.add_argument('--gen-entities')
    ap.add_argument('--gen-unity')
    ap.add_argument('--netstandard', action='append', default=[])
    ap.add_argument('--ilpp-codegen')
    ap.add_argument('--ilpp-probe', action='append', default=[])
    ap.add_argument('--ilpp-burst', choices=['off', 'fallback'], default='off')
    ap.add_argument('--cecil')
    ap.add_argument('--unity-packages')
    ap.add_argument('--tools', help='tools.json written by recomp/bootstrap.py')
    ap.add_argument('--ugate', default='shim', help='shim | real | file:<modified ugate.py>')
    ap.add_argument('--keep-going', action='store_true')
    ap.add_argument('--patch-effects', action='store_true',
                    help='record what every patch changed in <work>/patch/effects.json and where it landed in <work>/patch/landing.json (for moving to a new build)')
    ap.add_argument('--port-root')
    ap.add_argument('--data', help='the game\'s content container footlong.base.hdog (from the headset)')
    ap.add_argument('--empty-player', help='the prebuilt empty RETUBED player folder')
    ap.add_argument('--vendor', help='folder of vendor DLLs (FMOD, atmoky, haptics) for assemble.py, if the player lacks them')
    ap.add_argument('--settings-from-apk', action='store_true', help='assemble.py --game-settings-from-apk')
    ap.add_argument('--content-jobs', type=int, help='worker processes for the content conversion (4 fits 16 GB)')
    ap.add_argument('--content-beside', choices=['auto', 'yes', 'no'], default='auto',
                    help='run the content conversion beside the code stages (auto: with 24 GB of memory or more)')
    ap.add_argument('--content-mode', choices=['link', 'copy', 'reference'], default='link')
    ap.add_argument('--no-xr-layer', action='store_true',
                    help='assemble without RETUBED\'s OpenXR layer for the Vulkan start (built when a compiler is found)')
    a = ap.parse_args()
    if not a.player and a.empty_player:
        datas = [d for d in os.listdir(a.empty_player) if d.endswith('_Data')]
        if len(datas) == 1:
            a.player = os.path.join(a.empty_player, datas[0], 'Managed')
    if a.tools:
        # what recomp/bootstrap.py put in place; explicit options win
        t = json.load(open(a.tools, encoding='utf-8'))
        for k in ('rewind', 'roslyn', 'unity_packages'):
            if not getattr(a, k) and t.get(k):
                setattr(a, k, t[k])
        if not a.netstandard and t.get('netstandard'):
            a.netstandard = list(t['netstandard'])
    if a.ugate.startswith('file:'):
        a.ugate = 'file:' + os.path.abspath(a.ugate[5:])
    elif a.ugate not in ('shim', 'real'):
        raise SystemExit('--ugate must be shim, real or file:<path>')
    if a.empty_player:
        # the empty player's build tools folder (<player>_buildtools: Entities generators, post-processors, Cecil): the
        # defaults when no bootstrap package folder says otherwise
        bt = os.path.abspath(a.empty_player).rstrip('\\/') + '_buildtools'
        if os.path.isdir(bt) and not a.unity_packages:
            if not a.gen_entities and os.path.isdir(os.path.join(bt, 'gen-entities')):
                a.gen_entities = os.path.join(bt, 'gen-entities')
            if not a.ilpp_codegen and os.path.isdir(os.path.join(bt, 'ilpp-codegen')):
                a.ilpp_codegen = os.path.join(bt, 'ilpp-codegen')
            if not a.ilpp_probe and os.path.isdir(os.path.join(bt, 'ilpp-probe')):
                a.ilpp_probe = [os.path.join(bt, 'ilpp-probe')]
    c = Ctx(a)
    info = c.player_info()
    if info:
        log(f'empty player: vendor {info.get("vendor")}, settings {info.get("settings")}')
        if info.get('settings') == 'apk' and not a.settings_from_apk:
            a.settings_from_apk = True   # built to take the game's settings from the APK at assembly
            log('empty player built with RECOMP_GAME_SETTINGS=apk: assemble applies the settings from the APK')
    if a.player:
        vendor_managed_dir(c)   # fail now, not after recovery, when FMOD for Unity is missing
    wanted = a.stages.split(',') if a.stages else STAGES
    for s in wanted:
        if s not in STAGES:
            raise SystemExit(f'unknown stage {s}; stages: {", ".join(STAGES)}')
    force = {s for s in a.force.split(',') if s}
    t_all = time.time()
    beside = None
    try:
        for s in STAGES:
            fp_f, run_f, out_f = FUNCS[s]
            prev = STAGES[:STAGES.index(s)]
            if s not in wanted:
                continue
            for p in prev:
                if not c.m.stage(p):
                    raise SystemExit(f'stage {s} needs stage {p} first')
            fp = fp_f(c)
            rec = c.m.stage(s)
            forced = s in force or any(p in force for p in prev)
            if rec and not forced and rec.get('input') == fp and not (s == 'content' and beside):
                try:
                    same = content_current(c, rec) if s == 'content' else out_f(c) == rec['output']
                except (OSError, KeyError, TypeError):
                    same = False
                if same and s == 'recover' and recover_again(c, rec):
                    same = False
                    log('recover: the code recovered earlier is not what this game build gives on other PCs')
                if same:
                    log(f'{s}: up to date' + (' (differs from the reference)' if s == 'recover' and rec.get('reference') == 'differs' else ''))
                    if s == BESIDE_AFTER and content_beside_wanted(c, wanted, force):
                        log('content: started beside the code stages')
                        beside = ContentBeside(c)
                    continue
                if not (s == 'recover' and recover_again(c, rec)):
                    log(f'{s}: output changed on disk, running again')
            c.m.drop_from(STAGES[STAGES.index(s):])
            t0 = time.time()
            log(f'{s}: running')
            if s == 'content' and beside:
                if beside.fp != fp:
                    raise SystemExit('the content input changed while it was being converted; run again')
                waited = time.time()
                rec = beside.result()
                rec['beside'] = True
                rec['waited_s'] = round(time.time() - waited, 1)
                t0 = beside.t0
                beside = None
            else:
                rec = run_f(c)
            rec['input'] = fp
            rec['seconds'] = round(time.time() - t0, 1)
            c.m.set_stage(s, rec)
            log(f'{s}: done in {rec["seconds"]} s' + (f' (beside the code stages; {rec["waited_s"]} s of it after them)'
                                                      if rec.get('beside') else ''))
            if s == BESIDE_AFTER and content_beside_wanted(c, wanted, force):
                log('content: started beside the code stages')
                beside = ContentBeside(c)
    finally:
        if beside:
            beside.stop()
    log(f'all requested stages done in {round(time.time() - t_all, 1)} s; manifest {c.m.path}')
    summary(c)


def summary(c):
    """Stage timings and output hashes, printed and kept in <work>/summary.json."""
    rows = []
    for s in STAGES:
        rec = c.m.stage(s)
        if rec:
            rows.append({'stage': s, 'seconds': rec.get('seconds'), 'skipped': bool(rec.get('skipped')),
                         'output': rec.get('output'), 'finished': rec.get('finished')})
    json.dump({'apk_sha256': (c.m.stage('verify') or {}).get('output'), 'out': c.out, 'stages': rows},
              open(c.p('summary.json'), 'w', encoding='utf-8'), indent=1)
    print('\nstage      seconds  output (SHA-256)')
    for r in rows:
        out = 'skipped' if r['skipped'] else (r['output'] or '')[:16]
        print(f'{r["stage"]:9s} {r["seconds"] if r["seconds"] is not None else "":>8}  {out}')
    total = sum(r['seconds'] or 0 for r in rows)
    print(f'{"total":9s} {round(total, 1):>8}  (stages as last run; summary in {c.p("summary.json")})')


if __name__ == '__main__':
    main()
