"""Rebuild port/src from scratch: Rewind output -> sanitize -> every NNN_*.py patch in order.

usage: python port/patches/apply_all.py [--fresh]
  --fresh  delete port/src and re-seed it from _analysis/compile_gate/src_fixed (re-running sanitize.py first).
  --keep-going  run every patch even if one fails (hand edits: apply what still matches, report the rest under
                _analysis/<game build>/pipeline_report/) - for replaying the patches on a newer game build.
  --effects FILE  record what every patch did (files changed, added, removed; what it printed) in FILE, to compare
                with the record of the last build: python recomp/dev/patch_effects.py <old record> FILE
  --landing FILE  record where every patch changed the tree (file, type, member, shape) in FILE, to compare with the
                record of the last build: python recomp/dev/repair_landing.py compare <old record> FILE
The game build (which Rewind output, binaries and per-build data tables) comes from port/gamever.py.
Without --fresh, patches are applied to the existing tree (each patch skips itself if already applied).
"""
import os, sys, glob, shutil, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(ROOT, 'port', 'src')
GATE = os.path.join(ROOT, '_analysis', 'compile_gate')

if '--fresh' in sys.argv:
    subprocess.check_call([sys.executable, os.path.join(GATE, 'sanitize.py')])
    # empty port/src but keep the folder itself: on Windows a shell or editor whose working directory is port/src
    # holds the folder open, and deleting it then fails half-way
    # (the same holds for any sub-folder: delete files bottom-up, and leave a locked, now empty folder in place)
    os.makedirs(SRC, exist_ok=True)
    for root, dirs, fnames in os.walk(SRC, topdown=False):
        for n in fnames: os.remove(os.path.join(root, n))
        if root != SRC:
            try: os.rmdir(root)
            except OSError: pass
    shutil.copytree(os.path.join(GATE, 'src_fixed'), SRC, dirs_exist_ok=True)
    n_src = sum(len([f for f in fs if f.endswith('.cs')]) for _, _, fs in os.walk(SRC))
    assert n_src > 1000, f'port/src re-seed looks wrong: {n_src} .cs files'
    print('re-seeded', SRC)
keep_going = '--keep-going' in sys.argv
effects = None
if '--effects' in sys.argv:
    effects_file = os.path.abspath(sys.argv[sys.argv.index('--effects') + 1])
    sys.path.insert(0, os.path.join(ROOT, 'recomp'))
    from recomplib.effects import PatchEffects
    sys.path.insert(0, os.path.join(ROOT, 'port'))
    import gamever
    effects = PatchEffects(os.environ.get('PORT_SRC') or SRC)
landing = None
if '--landing' in sys.argv:
    landing_file = os.path.abspath(sys.argv[sys.argv.index('--landing') + 1])
    sys.path.insert(0, os.path.join(ROOT, 'recomp'))
    sys.path.insert(0, os.path.join(ROOT, 'port'))
    import gamever
    from recomplib.landing import RepairLanding
    landing = RepairLanding(os.environ.get('PORT_SRC') or SRC)
failed = []
env = dict(os.environ, PORT_KEEP_GOING='1') if keep_going else None
for p in sorted(glob.glob(os.path.join(HERE, '[0-9][0-9][0-9]_*.py'))):
    print('==', os.path.basename(p), flush=True)
    if landing and not effects:
        rc = subprocess.call([sys.executable, p], env=env)
        landing.after(os.path.basename(p))
        landing.save(landing_file, gamever.VERSION)
        if rc:
            if not keep_going:
                sys.exit(rc)
            failed.append((os.path.basename(p), rc))
        continue
    if effects:
        r = subprocess.run([sys.executable, p], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           encoding='utf-8', errors='replace')
        print(r.stdout, end='', flush=True)
        effects.after(os.path.basename(p), r.returncode, r.stdout.splitlines())
        effects.save(effects_file, gamever.VERSION)
        if landing:
            landing.after(os.path.basename(p))
            landing.save(landing_file, gamever.VERSION)
        if r.returncode:
            if not keep_going:
                sys.exit(r.returncode)
            failed.append((os.path.basename(p), r.returncode))
    elif keep_going:
        rc = subprocess.call([sys.executable, p], env=env)
        if rc: failed.append((os.path.basename(p), rc))
    else:
        subprocess.check_call([sys.executable, p])
if keep_going:
    print(f'keep-going: {len(failed)} patch(es) did not apply cleanly:', ', '.join(f'{n} (exit {rc})' for n, rc in failed) or '-')
    sys.exit(1 if failed else 0)
