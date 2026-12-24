"""Derive stage: the game-data tables the repairs need, regenerated from the player's own files at convert time, so the
published patches carry code, file names and offsets but no game content.

API (for recomp/convert.py; run it after `recover`, before `patch`):
    from recomp.derive import derive
    written = derive(apk, rewind_dir, out_dir)          # {table file name: sha256}
  apk         the APK file, or a folder holding its entries (assets/..., lib/arm64-v8a/...)
  rewind_dir  the recover stage's folder: Rewind's rebuilt DLLs in <rewind_dir>/assemblies (or the DLLs directly)
  out_dir     where the tables go, under the names the patches look for (<name>.<build>.<ext>); the patch stage then
              runs with RECOMP_DERIVED=<out_dir> (port/patches/_lib.py build_table / build_table_path look there first)
  build_map   000_build_map.<build>.tsv (address pairs, shipped with the patches; default: port/patches next to recomp/)
  slots       slots.<build>.json next to this file: the literal-slot numbers of tables 050 / 064 / 284 (offsets only)

CLI:  python recomp/derive/tables.py --apk APK --rewind DIR --out DIR [--check DIR]
      --check compares every table with the same-named file in DIR (byte for byte) and exits 1 on a difference.

Tables (sources in the player's files):
  185_highlight_resources.<b>.txt          APK assets/bin/Data/Managed/Resources/BrewedInk.MarkdownSupport.Highlight.dll-resources.dat
  134_sirenix_assembly_attributes.<b>.cs.txt   assembly-level custom attributes of Rewind's rebuilt Sirenix DLLs
  184_markdig_assembly_attributes.<b>.cs.txt   the same for BrewedInk.MarkdownSupport.Markdig
  074_hand_poses.<b>.json                  APK assets/bin/Data/data.unity3d: the HandPoseAsset MonoBehaviours
  050_string_literals.<b>.tsv, 064_string_literal_loads.<b>.tsv, 284_humanizer_literals.<b>.tsv
                                           string literals by slot: APK libil2cpp.so (slot -> metadata usage) and
                                           global-metadata.dat (literal text)
Not derived (they hold no game content): 000_build_map (address pairs between two builds; deriving it needs the older
build, which players do not have) and 027_members.txt (member names the compiler reported; see INTEGRATION notes).
Standard library only. Prints nothing read from the game.
"""
import base64, hashlib, json, os, struct, sys, zipfile

try:
    from . import ecma335, unityfs
except ImportError:          # run as a script
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import ecma335, unityfs  # noqa: E401

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_BUILD = 'v200609'


class Apk:
    """Entries of the APK, from the zip or from a folder of its entries."""
    def __init__(self, path):
        self.path = path
        self.zip = zipfile.ZipFile(path) if os.path.isfile(path) else None

    def read(self, name):
        if self.zip is not None:
            return self.zip.read(name)
        for cand in (os.path.join(self.path, *name.split('/')), os.path.join(self.path, os.path.basename(name))):
            if os.path.isfile(cand):
                with open(cand, 'rb') as f:
                    return f.read()
        raise FileNotFoundError(f'{name} not in {self.path}')


# --- 185: managed resources ------------------------------------------------------------------------------------------
def highlight_table(apk):
    d = apk.read('assets/bin/Data/Managed/Resources/BrewedInk.MarkdownSupport.Highlight.dll-resources.dat')
    hsize, count = struct.unpack_from('<ii', d, 0)
    p, ents = 8, []
    for _ in range(count):
        size, nlen = struct.unpack_from('<ii', d, p); p += 8
        ents.append((d[p:p + nlen].decode('utf-8'), size)); p += nlen
    if p not in (hsize, hsize + 4):
        raise ValueError(f'resources header: parsed to {p}, header size {hsize}')
    p = hsize + 4 if p == hsize + 4 else hsize
    out = []
    for name, size in ents:
        data = d[p:p + size]; p += size
        b = base64.b64encode(data).decode('ascii')
        out.append(f'//== RESOURCE {name} {size} {hashlib.sha256(data).hexdigest()}\n')
        out += [b[i:i + 76] + '\n' for i in range(0, len(b), 76)]
    if p != len(d):
        raise ValueError(f'resources: {len(d) - p} trailing bytes')
    return ''.join(out).encode('ascii')


# --- 134 / 184: assembly attributes (as _analysis/tools/cecil/AsmAttrsCs prints them) ---------------------------------
SKIP = {'CompilationRelaxationsAttribute', 'RuntimeCompatibilityAttribute', 'DebuggableAttribute',
        'ExtensionAttribute', 'TargetFrameworkAttribute'}
PRIM = {0x02: 'System.Boolean', 0x03: 'System.Char', 0x04: 'System.SByte', 0x05: 'System.Byte', 0x06: 'System.Int16',
        0x07: 'System.UInt16', 0x08: 'System.Int32', 0x09: 'System.UInt32', 0x0A: 'System.Int64', 0x0B: 'System.UInt64',
        0x0E: 'System.String', 0x1C: 'System.Object'}
SIRENIX = ['Sirenix.OdinInspector.Attributes', 'Sirenix.Utilities', 'Sirenix.Serialization.Config', 'Sirenix.Serialization']
MARKDIG = ['BrewedInk.MarkdownSupport.Markdig']


def simple(n):
    i = n.find('`')
    return n if i < 0 else n[:i] + '<' + ',' * (int(n[i + 1:]) - 1) + '>'


def cs_type(ns, name, outer):
    if outer:
        return cs_type(*outer) + '.' + simple(name)
    return 'global::' + (ns + '.' if ns else '') + simple(name)


def cs_type_string(s):
    """typeof() text of a serialized type name ('Ns.Outer+Inner`2, Assembly, ...'), as Cecil's TypeParser reads it."""
    if '[' in s:
        raise ecma335.Unsupported(f'closed generic type argument {s}')
    parts = s.split(',')[0].strip().split('+')
    ns, _, first = parts[0].rpartition('.')
    t = 'global::' + (ns + '.' if ns else '') + simple(first)
    for p in parts[1:]:
        t += '.' + simple(p)
    return t


def lit(s):
    out = ['"']
    units = s.encode('utf-16-le')
    for i in range(0, len(units), 2):
        c = units[i] | (units[i + 1] << 8)
        if c in (0x22, 0x5C):
            out.append('\\' + chr(c))
        elif c < 32 or c > 126:
            out.append(f'\\u{c:04X}')
        else:
            out.append(chr(c))
    return ''.join(out) + '"'


def cs_value(v):
    k = v[0]
    if k == 'null':
        return 'null'
    if k == 'str':
        return lit(v[1])
    if k == 'bool':
        return 'true' if v[1] else 'false'
    if k == 'int':
        return str(v[1])
    if k == 'type':
        return 'null' if v[1] is None else f'typeof({cs_type_string(v[1])})'
    if k == 'array':
        et = v[1]
        en = 'global::System.Type' if et[0] == 'type' else 'global::' + PRIM[et[1]]
        return f'new {en}[] {{ ' + ', '.join(cs_value(x) for x in v[2]) + ' }'
    raise ecma335.Unsupported(k)


def asm_attr_section(dll_path):
    with open(dll_path, 'rb') as f:
        a = ecma335.Assembly(f.read())
    name, version, full = a.assembly_full_name()
    lines = [f'//== {name}', f"// Assembly-level attributes of {full}, read from the game build's metadata.",
             f'[assembly: global::System.Reflection.AssemblyVersion("{version}")]']
    for atype, fixed, named in a.assembly_attributes(skip=SKIP):
        args = [cs_value(x) for x in fixed]
        args += [f'{n} = {cs_value(x)}' for k, n, x in named if k == 'property']
        args += [f'{n} = {cs_value(x)}' for k, n, x in named if k == 'field']
        lines.append(f'[assembly: {cs_type(*atype)}(' + ', '.join(args) + ')]')
    return lines


def asm_attr_table(dll_dir, assemblies):
    out = []
    for asm in assemblies:
        out += asm_attr_section(os.path.join(dll_dir, asm + '.dll'))
    return ('\n'.join(out) + '\n').encode('utf-8')


# --- 074: hand poses -------------------------------------------------------------------------------------------------
def _aligned_string(raw, p, e):
    n = struct.unpack_from(e + 'i', raw, p)[0]
    return raw[p + 4:p + 4 + n].decode('utf-8', 'replace'), p + 4 + ((n + 3) & ~3)


def hand_poses(apk):
    files = unityfs.read_bundle(apk.read('assets/bin/Data/data.unity3d'))
    sfs = {}
    for path, data in files.items():
        try:
            sfs[os.path.basename(path)] = unityfs.SerializedFile(path, data)
        except (ValueError, struct.error, IndexError):
            continue  # .resS and other non-serialized nodes

    def script_class(sf, raw):
        fid = struct.unpack_from('<i', raw, 16)[0]
        pid = struct.unpack_from('<q', raw, 20)[0]
        target = sf if fid == 0 else sfs.get(os.path.basename(sf.externals[fid - 1]))
        if target is None or pid not in target.by_id or target.by_id[pid][0] != 115:
            return None
        m = target.raw(pid)
        _, q = _aligned_string(m, 0, target.endian)       # m_Name
        q += 4 + 16                                        # m_ExecutionOrder, m_PropertiesHash
        return _aligned_string(m, q, target.endian)[0]    # m_ClassName

    def read_pose(raw, q):
        hand, n = struct.unpack_from('<ii', raw, q); q += 8
        pos = [list(struct.unpack_from('<3f', raw, q + 12 * i)) for i in range(n)]; q += 12 * n
        m = struct.unpack_from('<i', raw, q)[0]; q += 4
        rot = [list(struct.unpack_from('<4f', raw, q + 16 * i)) for i in range(m)]; q += 16 * m
        return {'hand': hand, 'pos': pos, 'rot': rot}, q

    poses = {}
    for sf in sfs.values():
        for pid, cid, _off, _size in sf.objects:
            if cid != 114:
                continue
            raw = sf.raw(pid)
            if len(raw) < 40 or script_class(sf, raw) != 'HandPoseAsset':
                continue
            name, q = _aligned_string(raw, 28, '<')
            left, q = read_pose(raw, q)
            right, q = read_pose(raw, q)
            if len(left['pos']) == 26 and len(right['rot']) == 26:
                poses[name] = {'left': left, 'right': right}
    if 'ClosedHand' not in poses:
        raise ValueError('no ClosedHand HandPoseAsset in data.unity3d')
    return json.dumps({'poses': poses}).encode('utf-8')


# --- 050 / 064 / 284: string literals by slot ------------------------------------------------------------------------
class Literals:
    def __init__(self, so, md):
        self.so, self.md = so, md
        phoff = struct.unpack_from('<Q', so, 0x20)[0]
        phentsize, phnum = struct.unpack_from('<HH', so, 0x36)
        self.segs = []
        for i in range(phnum):
            ptype, _, poff, pvaddr, _, pfilesz, _, _ = struct.unpack_from('<IIQQQQQQ', so, phoff + i * phentsize)
            if ptype == 1:
                self.segs.append((pvaddr, poff, pfilesz))
        lo, _, lc, do, ds, _ = struct.unpack_from('<6I', md, 8)
        self.idx = struct.unpack_from(f'<{lc}I', md, lo)
        self.dat_off, self.dat_size, self.count = do, ds, lc

    def text(self, i):
        a = self.idx[i]
        b = self.idx[i + 1] if i + 1 < self.count else self.dat_size
        return self.md[self.dat_off + a:self.dat_off + b].decode('utf-8', 'replace')

    def slot(self, va):
        for v, o, fs in self.segs:
            if v <= va < v + fs:
                raw = struct.unpack_from('<Q', self.so, o + va - v)[0]
                if raw & 1 and raw >> 29 == 5:
                    return self.text((raw & 0x1FFFFFFF) >> 1)
                return None
        return None


def literal_table(lits, keys, build_map, quoted):
    """keys: slot numbers as the patches use them (reference-build numbers where the build map maps a slot)."""
    back = {}
    for line in build_map.split('\n'):
        if line.startswith('slot\t'):
            _, new, ref = line.split('\t')
            back[ref] = new
    out = []
    for k in keys:
        t = lits.slot(int(back.get(k, k)))
        if t is None:
            raise SystemExit(f'literal slot {k}: not a string literal in this build')
        out.append(f'{k}\t{json.dumps(t, ensure_ascii=False) if quoted else t}\n')
    return ''.join(out).encode('utf-8')


# --- the stage -------------------------------------------------------------------------------------------------------
def derive(apk, rewind_dir, out_dir, build_map=None, build=DEFAULT_BUILD, slots=None):
    """Write every derived table into out_dir; return {file name: sha256}."""
    a = Apk(apk)
    dlls = os.path.join(rewind_dir, 'assemblies') if os.path.isdir(os.path.join(rewind_dir, 'assemblies')) else rewind_dir
    build_map = build_map or os.path.join(HERE, '..', '..', 'port', 'patches', f'000_build_map.{build}.tsv')
    with open(build_map, encoding='utf-8') as f:
        bm = f.read()
    with open(slots or os.path.join(HERE, f'slots.{build}.json'), encoding='utf-8') as f:
        sl = json.load(f)
    if sl.get('build') != build:
        raise SystemExit(f'slots file is for {sl.get("build")}, not {build}')
    lits = Literals(a.read('lib/arm64-v8a/libil2cpp.so'), a.read('assets/bin/Data/Managed/Metadata/global-metadata.dat'))
    jobs = [
        (f'185_highlight_resources.{build}.txt', lambda: highlight_table(a)),
        (f'134_sirenix_assembly_attributes.{build}.cs.txt', lambda: asm_attr_table(dlls, SIRENIX)),
        (f'184_markdig_assembly_attributes.{build}.cs.txt', lambda: asm_attr_table(dlls, MARKDIG)),
        (f'074_hand_poses.{build}.json', lambda: hand_poses(a)),
        (f'050_string_literals.{build}.tsv', lambda: literal_table(lits, sl['050_string_literals'], bm, False)),
        (f'064_string_literal_loads.{build}.tsv', lambda: literal_table(lits, sl['064_string_literal_loads'], bm, True)),
        (f'284_humanizer_literals.{build}.tsv', lambda: literal_table(lits, sl['284_humanizer_literals'], bm, True)),
    ]
    os.makedirs(out_dir, exist_ok=True)
    written = {}
    for name, fn in jobs:
        data = fn()
        with open(os.path.join(out_dir, name), 'wb') as f:
            f.write(data)
        written[name] = hashlib.sha256(data).hexdigest()
    return written


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description='derive the game-data tables of the repairs from the player\'s files')
    ap.add_argument('--apk', required=True)
    ap.add_argument('--rewind', required=True, help='the recover stage folder (or its assemblies folder)')
    ap.add_argument('--out', required=True)
    ap.add_argument('--build-map')
    ap.add_argument('--build', default=DEFAULT_BUILD)
    ap.add_argument('--check', help='folder with reference tables to compare byte for byte')
    a = ap.parse_args(argv)
    written = derive(a.apk, a.rewind, a.out, a.build_map, a.build)
    bad = 0
    for name, sha in written.items():
        line = f'{name}: sha256 {sha[:16]}'
        if a.check:
            p = os.path.join(a.check, name)
            with open(p, 'rb') as f:
                same = hashlib.sha256(f.read()).hexdigest() == sha
            bad += not same
            line = ('IDENTICAL  ' if same else 'DIFFERENT  ') + line
        print(line)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
