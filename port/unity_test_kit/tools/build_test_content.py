"""Build a PC test container from the shipped Quest content.

python build_test_content.py --out <dir> [--scene footlong.base_StartScreen ...] [--all-scenes]

Writes <dir>/footlong.base.hdog in the game's own packed-file format (same as the shipped one, so both the smoke
test and, later, the recovered ContentLoadManager can read it), containing:
  * the INFO catalog (unchanged), the primary bundle `footlong.base`, every selected scene bundle and its dependency
    closure from BundleDependencyMap — all patched for Windows (pc_transcode.py)
  * all 45 FMOD banks, unchanged
and <dir>/porttest_index.json for the smoke test (bundle offsets + per-scene load lists).
Packed-file offsets are u32, so each file stays under 4 GiB: past that the module continues in footlong.base.1.hdog,
.2 ... - the game's own multi-file layout (ContentLoadManager reads every *.hdog of the content folder; each file has
its INFO entry, a gzipped PackedFileManifest; FileIndex 0 carries the catalog, the others only name the module).
--all: every bundle of the module (the whole game; ~6 GB on PC). --jobs N: transcode in at most N processes (default:
one per core, fewer when the machine's free memory does not carry that many; see default_jobs).
Memory: a worker needs about 0.5 GB on average and up to 2 GB for the largest bundles (measured with 16 workers: 8.5 GB
at the peak). Results are written in the container's order, so finished ones wait for the one before them: the number of
entries in work at once is bounded, the large bundles are counted by what they may need (entry_cost) against the
memory that was free at the start, and while free memory is low no new entry is started until one is finished.
"""
import os, sys, json, time, struct, argparse, gzip, multiprocessing, collections
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', '..', '_analysis', 'asset_spike'))
from hdog import HDOG, manifest, catalog
from pc_transcode import patch_bundle

DEFAULT_SCENES = ['footlong.base_StartScreen', 'footlong.base_Sandbox_IndoorRange']

def _transcode(job):
    """worker: read one entry from the shipped container and patch it for Windows"""
    name, fourcc, off, size = job
    with open(HDOG, 'rb') as src:
        src.seek(off); data = src.read(size)
    st = {}
    if fourcc in ('UABP', 'UABR'):
        data = patch_bundle(data, st); st['bundles'] = st.get('bundles', 0) + 1
    return name, fourcc, data, st

WORKER_GB = 0.75      # free memory counted per worker when choosing how many to start
RESERVE_GB = 2.0      # left to the rest of the machine by that choice
LOW_FREE_GB = 3.0     # below this much free memory no new entry is started while another is in work
ENTRY_BASE = 150 << 20   # entry_cost: what a worker holds for a small bundle ...
ENTRY_FACTOR = 64        # ... and per byte of a bundle (the 33 MB Hub scene bundle: a 2 GB worker; HDR cubemaps and
                         # ASTC blocks are many times their packed size once decoded and re-encoded)

def entry_cost(job):
    """upper estimate of the memory a worker needs for one entry (job: name, fourcc, offset, size)"""
    return job[3] * 2 if job[1] == 'FMBK' else ENTRY_BASE + job[3] * ENTRY_FACTOR

def work_budget(free=None):
    """how much the entries in work may need together: the free memory less the reserve, or None (no limit)"""
    free = free_memory() if free is None else free
    return max(1 << 30, int(free - RESERVE_GB * 2**30)) if free else None

def free_memory():
    """free physical memory in bytes, or None where it cannot be read"""
    try:
        if sys.platform == 'win32':
            import ctypes
            class _M(ctypes.Structure):
                _fields_ = [('size', ctypes.c_uint32), ('load', ctypes.c_uint32), ('total', ctypes.c_uint64),
                            ('avail', ctypes.c_uint64), ('rest', ctypes.c_uint64 * 5)]
            m = _M(); m.size = ctypes.sizeof(_M)
            return m.avail if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)) else None
        return os.sysconf('SC_AVPHYS_PAGES') * os.sysconf('SC_PAGE_SIZE')
    except Exception:
        return None

def default_jobs(free=None, cores=None):
    """one worker per core, but no more than the free memory carries (7 GB free: 6 workers; 3 GB free: 1)"""
    cores = cores or os.cpu_count() or 4
    free = free_memory() if free is None else free
    if not free: return cores
    return max(1, min(cores, int((free / 2**30 - RESERVE_GB) / WORKER_GB)))

def transcode_all(pool, jobs, work, low_free, free=free_memory, note=print, budget=None, cost=entry_cost, hold=None):
    """yield _transcode's result for every entry of work, in order. Up to 4 * jobs entries are in work or queued for the
    workers (a short queue leaves them idle when this process gets little processor time); finished ones
    wait for the one before them (a large scene bundle takes a minute while hundreds of small ones pass), up to hold
    bytes of input (default: 1/32 of the budget, between 64 and 512 MB; the output is about three times that).
    An entry is started only when it fits: the cost of the entries in work plus its own stays within budget bytes
    (None: no limit), and free memory is not under low_free bytes - or when no other entry is in work."""
    if hold is None:
        hold = min(512 << 20, max(64 << 20, (budget or 1 << 40) // 32))
    todo = iter(work); pending = collections.deque(); told = False; job = None
    while True:
        while True:
            busy = [c for r, c, _ in pending if not r.ready()]
            if len(busy) >= 4 * jobs: break
            if busy and sum(n for r, _, n in pending if r.ready()) > hold: break
            if job is None:
                job = next(todo, None)
                if job is None: break
            mine = cost(job) if budget is not None else 0
            if busy:
                if budget is not None and sum(busy) + mine > budget: break
                f = free() if low_free else None
                if f is not None and f < low_free:
                    if not told:
                        told = True
                        note(f'  free memory is low ({f / 2**30:.1f} GB): fewer entries at a time until it recovers', flush=True)
                    break
            size = job[3] if isinstance(job, tuple) and len(job) > 3 else 0
            pending.append((pool.apply_async(_transcode, (job,)), mine, size)); job = None
        if not pending: return
        if pending[0][0].ready():
            yield pending.popleft()[0].get()
        else:
            # not .get(): while the one at the front is still in work, the workers that finish need new entries
            pending[0][0].wait(0.05)

def write_str(s):
    b = s.encode('utf-8'); n = len(b); out = bytearray()
    while True:
        x = n & 0x7F; n >>= 7
        out.append(x | (0x80 if n else 0))
        if not n: return bytes(out) + b

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--out', required=True)
    ap.add_argument('--scene', action='append'); ap.add_argument('--all-scenes', action='store_true')
    ap.add_argument('--bundles', default='', help='regex: also include matching bundles (e.g. items) and their dependencies')
    ap.add_argument('--all', action='store_true', help='every bundle of the module (the whole game)')
    ap.add_argument('--jobs', type=int, default=0, help='transcoding processes (default: CPU count)')
    ap.add_argument('--split-gib', type=float, default=3.75, help='start a new .hdog file past this size')
    a = ap.parse_args()
    entries = manifest(); by = {e['name']: e for e in entries}; cat, _ = catalog()
    deps = cat['BundleDependencyMap']
    scenes = a.scene or DEFAULT_SCENES
    if a.all_scenes:
        scenes = [n for n in deps if n.split('_', 1)[-1] in ('ProcGenDummyLightProbes', 'FacilityScoreboard', 'StartScreen', 'Facility',
                  'ChallengesRange', 'Sandbox_Duney', 'SceneDef_Sandbox_DevScene', 'Sandbox_IndoorRange', 'Sandbox_Hangar', 'ProvingGrounds',
                  'Sandbox_SniperRange', 'ChallengesRangeLarge', 'CertificationRange', 'Hub')]
    for s in scenes:
        if s not in by: sys.exit(f'unknown bundle {s}')
    wanted = {'footlong.base'}
    for s in scenes: wanted.add(s); wanted.update(deps.get(s, []))
    if a.bundles:
        import re as _re
        extra = [n for n in by if _re.search(a.bundles, n)]
        print(f'extra bundles ({len(extra)}):', ', '.join(extra))
        for n in extra: wanted.add(n); wanted.update(deps.get(n, []))
    if a.all:
        wanted.update(e['name'] for e in entries if e['fourcc'] in ('UABP', 'UABR'))
    os.makedirs(a.out, exist_ok=True)
    for old in os.listdir(a.out):                 # stale parts of an earlier, larger build would be loaded too
        if old.startswith('footlong.base') and old.endswith('.hdog'): os.remove(os.path.join(a.out, old))
    stats = {}; t0 = time.time()
    info = next(e for e in entries if e['fourcc'] == 'INFO')
    work = [e for e in entries if e['fourcc'] == 'FMBK' or (e['fourcc'] != 'INFO' and e['name'] in wanted)]
    limit = int(a.split_gib * (1 << 30))
    files = []                                   # [(path, [entry dicts])]
    out = None
    def open_part():
        nonlocal out
        k = len(files)
        path = os.path.join(a.out, 'footlong.base.hdog' if k == 0 else f'footlong.base.{k}.hdog')
        out = open(path + '.part', 'wb'); out.write(b'HDOG\0')
        files.append((path, []))
        # every file starts with its INFO entry: the original catalog in file 0, a manifest naming the module elsewhere
        if k == 0:
            with open(HDOG, 'rb') as src:
                src.seek(info['off']); data = src.read(info['size'])
        else:
            data = gzip.compress(json.dumps({'ModuleNamespace': 'footlong.base', 'FileIndex': k, 'AssetToBundleMap': {},
                                             'BundleDependencyMap': {}, 'RefIdRemaps': {}}).encode('utf-8'))
        add(info['name'], 'INFO', data)
    def add(name, fourcc, data):
        off = out.tell(); out.write(data)
        files[-1][1].append(dict(name=name, off=off, size=len(data), fourcc=fourcc))
    def close_part():
        moff = out.tell()
        for e in files[-1][1]:
            out.write(struct.pack('<II', e['off'], e['size']) + write_str(e['name']) + e['fourcc'].encode('latin1'))
        out.write(struct.pack('<II', len(files[-1][1]), moff)); out.close()
        os.replace(files[-1][0] + '.part', files[-1][0])
    open_part()
    jobs = min(a.jobs, default_jobs()) if a.jobs else default_jobs()
    low_free = float(os.environ.get('RECOMP_CONTENT_LOW_FREE_GB', LOW_FREE_GB)) * 2**30
    f0 = free_memory(); budget = work_budget(f0)
    print(f"  {jobs} transcoding processes ({os.cpu_count()} cores" + (f", {f0 / 2**30:.1f} GB of memory free)" if f0 else ")"), flush=True)
    done = 0
    # a worker is replaced after 64 entries: what the large bundles made it allocate goes back to the system
    with multiprocessing.Pool(jobs, maxtasksperchild=64) as pool:
        for name, fourcc, data, st in transcode_all(pool, jobs, [(e['name'], e['fourcc'], e['off'], e['size']) for e in work], low_free, budget=budget):
            for k, v in st.items(): stats[k] = stats.get(k, 0) + v
            if out.tell() + len(data) + 64 * 1024 >= limit and len(files[-1][1]) > 1:
                close_part(); open_part()
            if out.tell() + len(data) >= 1 << 32: sys.exit(f'{name}: a single entry does not fit a 4 GiB file')
            add(name, fourcc, data)
            done += 1
            if done % 50 == 0:
                print(f"  {done}/{len(work)} entries, {len(files)} file(s), {time.time() - t0:.0f}s", flush=True)
    close_part()
    print(f"  checking the {len(files)} file(s) written ...", flush=True)
    new = [dict(e, file=os.path.basename(path)) for path, es in files for e in es]
    first = [e for e in new if e['file'] == 'footlong.base.hdog']
    idx = dict(container='footlong.base.hdog', module='footlong.base', primary='footlong.base',
               files=[os.path.basename(path) for path, _ in files],
               # the smoke test (ContentSmokeTest) reads one container: it lists the first file's entries only
               bundles=[dict(name=e['name'], offset=e['off'], size=e['size']) for e in first if e['fourcc'] in ('UABP', 'UABR')],
               banks=[dict(name=e['name'], offset=e['off'], size=e['size']) for e in first if e['fourcc'] == 'FMBK'],
               scenes=[dict(bundle=s, dependencies=[d for d in deps.get(s, [])]) for s in scenes])
    json.dump(idx, open(os.path.join(a.out, 'porttest_index.json'), 'w'), indent=1)
    # verify: re-read our own manifest and open every bundle
    import io, UnityPy
    nb = 0
    for path, es in files:
        back = manifest(path)
        assert [(x['name'], x['off'], x['size']) for x in back] == [(x['name'], x['off'], x['size']) for x in es], path
        with open(path, 'rb') as f:
            for e in back:
                if e['fourcc'] in ('UABP', 'UABR'):
                    f.seek(e['off']); env = UnityPy.load(io.BytesIO(f.read(e['size']))); nb += 1
                    assert all(int(sf._m_target_platform) == 19 for sf in env.assets), e['name']
    sizes = ', '.join(f"{os.path.basename(p)} {os.path.getsize(p)/1e6:.0f} MB" for p, _ in files)
    print(f"repair #577: {stats.get('tile_clamp_searched', 0)} vertex programs searched, {stats.get('tile_clamp_programs', 0)} "
          f"clamped ({stats.get('tile_clamp_reads', 0)} light tile reads); not searched: {stats.get('tile_clamp_not_searched', 0)} "
          f"programs in {stats.get('tile_clamp_not_searched_shaders', 0)} shaders")
    print(f"done: {sizes}; {len(new)} entries, {time.time()-t0:.0f}s, {stats}; {nb} bundles verified")

if __name__ == '__main__':
    main()
