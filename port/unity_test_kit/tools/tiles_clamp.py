"""Repair #577 (port/REPAIRS.md): Forward+ light tile reads in the game's vertex programs stay inside their buffer.

URP's clustered light loop reads two uniform blocks, urp_Tiles and urp_ZBins, each one float4[1024] array (16384
bytes, the size the game's Quest programs were built with; URP on the PC binds exactly that much, #574). A fragment
always lies on screen, so its tile index is in range. A VERTEX program that runs the loop (the game's ambient particle
shader lights its particles per vertex) computes the tile from the vertex's own screen position, and a vertex off
screen, or behind or near the camera, gives a tile past the end: the read leaves the 16384-byte buffer, by up to
about 135 KB in a Facility level. On AMD's driver such a read can reach memory that is not mapped and stop the GPU
(the freeze or the graphics reset two players reported on a gunshot in the Facility: the shot's muzzle light is what
makes the loop read tiles at all; with no light in range it reads none). Nvidia's driver returns something harmless.

What this does, in every Vulkan vertex program of a shader: before each array access into a uniform block that is
a single float4[1024] array (urp_Tiles, urp_ZBins), the index becomes min(index, 1023) (unsigned). Every read that was
in range reads the same word as before, so nothing on screen changes; a read that was past the end reads the block's
last vector instead of memory outside it. Fragment programs are left as they are (their index cannot leave the screen). A program already
changed this way is recognized and left alone, so running it twice changes nothing.

Unity's layout, as found in the game's shaders (Unity 6000.3; what does not match is not searched, see below): a Shader's
compressedBlob holds LZ4 segments; a segment starts with a table of (offset, length, segment) per blob; a program blob
(version 202012090, type 25 = Vulkan) holds its keyword names, then the size D of its data block, the data block's
header (a word whose top byte is the stage count, then (offset, length) per stage, offsets from the data block's
start), one 16-byte hash per stage at data offset 80, the stages' SMOL-V (the last one ending at D), padding to four
bytes and a binding table. A changed program is written at the end of its segment and the table points to it; the
bytes of every other program stay exactly as they were. The changed stage's hash is replaced by one derived from its
new code (its algorithm is not known; it identifies the program, so a cache keyed on it cannot hand back the old one).

What is searched, and what stops the conversion. Every vertex sub-program's blob is looked at. A blob that is not a
Vulkan program (another version or graphics API) cannot hold SPIR-V and is skipped ("other"). A Vulkan program whose
stages cannot be located or decoded cannot be searched: it is counted ("not searched") and left as it is, and the
conversion goes on; for the game's own content that count is 0 (a unit test and the content log's line show it, and
port/REPAIRS.md #577 / recomp/docs/UPDATING.md say to check it on a new game build). A program in which the pattern
is found and which cannot then be rewritten (its stage hashes or stages not where they are expected, a code that does
not encode back) raises ClampError: the conversion stops rather than ship a program with a known out-of-range read
half fixed. Stages of length 0 (stripped) are skipped; any stage count is handled.

    patch_shader(tree) -> (changed, stats)    tree: the Shader object's type tree (read_typetree), changed in place;
        stats: {'searched', 'programs', 'reads', 'not_searched', 'other'} (vertex program blobs searched, changed,
        reads clamped, Vulkan programs that could not be searched, blobs of other kinds)
"""
import hashlib
import struct

import lz4.block

import smolv

PROGRAM_VERSION = 202012090
PROGRAM_VULKAN = 25
HASH_AT = 80                     # the stage hashes, from the data block's start (the word before them is a set of
                                 # flags: 1 in most of the game's programs, 15 in Meta/Lit's; not read)
HASH_TAG = b'RETUBED repair 577'
GLSL_UMIN = 38
BLOCK_VECTORS = 1024             # urp_Tiles and urp_ZBins in the game's programs: float4[1024] (MAX_TILE_VEC4S and
                                 # MAX_ZBIN_VEC4S of URP's mobile limits); no other uniform block of the game is one
                                 # float4[1024] array


class ClampError(Exception):
    """a program that has the pattern cannot be rewritten: the conversion stops"""


class NotSearchable(ClampError):
    """a program (or a whole shader blob) whose stages cannot be located or read: it cannot be searched"""


# ------------------------------------------------------------------------------------------ SPIR-V
def _instructions(w):
    out, i = [], 5
    while i < len(w):
        n = w[i] >> 16
        if n < 1 or i + n > len(w):
            raise NotSearchable('SPIR-V: malformed instruction')
        out.append(list(w[i:i + n]))
        i += n
    return out


def _string(words):
    return struct.pack(f'<{len(words)}I', *words).split(b'\0')[0]


def clamp_spirv(spirv):
    """(new SPIR-V, reads clamped now). A program that is not a vertex program, has no such block, or has every
    access clamped already comes back unchanged with 0."""
    w = struct.unpack(f'<{len(spirv) // 4}I', spirv)
    if len(spirv) % 4 or len(w) < 5 or w[0] != smolv.SPIRV_MAGIC:
        raise NotSearchable('not SPIR-V')
    ins = _instructions(w)
    if not any((x[0] & 0xFFFF) == 15 and x[1] == 0 for x in ins):      # OpEntryPoint Vertex
        return spirv, 0
    types, consts, variables, defs, glsl = {}, {}, {}, {}, None
    for x in ins:
        op = x[0] & 0xFFFF
        if op == 11 and _string(x[2:]) == b'GLSL.std.450':
            glsl = x[1]
        elif op in (21, 23, 28, 30, 32):                   # Int, Vector, Array, Struct, Pointer
            types[x[1]] = (op, x[2:])
        elif op == 43 and len(x) == 4:                     # Constant (32-bit)
            consts[x[2]] = (x[1], x[3])
        elif op == 59:
            variables[x[2]] = (x[1], x[3])
        if smolv._has_type(op) and smolv._has_result(op) and len(x) >= 3:
            defs[x[2]] = x                                 # value instructions: result id -> instruction
    blocks = {}                                            # variable -> N
    for vid, (ptr, storage) in variables.items():
        if storage != 2 or types.get(ptr, (0,))[0] != 32:
            continue
        st = types[ptr][1][1]
        if types.get(st, (0,))[0] != 30 or len(types[st][1]) != 1:
            continue
        arr = types[st][1][0]
        if types.get(arr, (0,))[0] != 28:
            continue
        elem, length = types[arr][1]
        if types.get(elem, (0,))[0] != 23 or types[elem][1][1] != 4 or length not in consts:
            continue
        if consts[length][1] != BLOCK_VECTORS:
            continue                                       # not urp_Tiles / urp_ZBins
        blocks[vid] = consts[length][1]
    if not blocks:
        return spirv, 0
    uint_t = next((t for t, v in types.items() if v[0] == 21 and list(v[1]) == [32, 0]), None)

    def clamped(idx, n):
        """the index is already min(x, n - 1): our own pattern (UMin, optionally wrapped in a bitcast)"""
        d = defs.get(idx)
        if d and (d[0] & 0xFFFF) == 124:
            d = defs.get(d[3])
        return bool(d and (d[0] & 0xFFFF) == 12 and len(d) == 7 and d[3] == glsl and d[4] == GLSL_UMIN
                    and d[6] in consts and consts[d[6]][1] == n - 1)

    todo = [k for k, x in enumerate(ins)
            if (x[0] & 0xFFFF) in (65, 66) and len(x) == 6 and x[3] in blocks and not clamped(x[5], blocks[x[3]])]
    if not todo:
        return spirv, 0
    bound = w[3]

    def fresh():
        nonlocal bound
        bound += 1
        return bound - 1
    new_imports, new_globals = [], []
    if uint_t is None:
        uint_t = fresh()
        new_globals.append([(4 << 16) | 21, uint_t, 32, 0])
    if glsl is None:
        glsl = fresh()
        name = b'GLSL.std.450\0\0\0\0'
        new_imports.append([(6 << 16) | 11, glsl] + list(struct.unpack('<4I', name)))
    last = {}
    for n in sorted(set(blocks[ins[k][3]] for k in todo)):
        c = next((cid for cid, (t, v) in consts.items() if t == uint_t and v == n - 1), None)
        if c is None:
            c = fresh()
            new_globals.append([(4 << 16) | 43, uint_t, c, n - 1])
        last[n] = c
    result_type = {}
    for x in ins:
        if len(x) >= 3 and x[2] in defs and defs[x[2]] is x:
            result_type[x[2]] = x[1]
    out = []
    todo_set = set(todo)
    for k, x in enumerate(ins):
        if k in todo_set:
            idx = x[5]
            n = blocks[x[3]]
            t = result_type.get(idx)
            m = fresh()
            if t == uint_t:
                out.append([(7 << 16) | 12, uint_t, m, glsl, GLSL_UMIN, idx, last[n]])
                x = x[:5] + [m]
            else:
                if t is None or types.get(t, (0,))[0] != 21 or types[t][1][0] != 32:
                    raise ClampError('SPIR-V: an index of an unexpected type')
                a, b = fresh(), fresh()
                out.append([(4 << 16) | 124, uint_t, a, idx])
                out.append([(7 << 16) | 12, uint_t, m, glsl, GLSL_UMIN, a, last[n]])
                out.append([(4 << 16) | 124, t, b, m])
                x = x[:5] + [b]
        out.append(x)
    res = []
    for x in out:
        op = x[0] & 0xFFFF
        if op == 14 and new_imports:               # OpMemoryModel: the import goes before it
            res += new_imports; new_imports = []
        if op == 54 and new_globals:               # OpFunction: types and constants before the first one
            res += new_globals; new_globals = []
        res.append(x)
    if new_imports or new_globals:
        raise ClampError('SPIR-V: no place for the new declarations')
    header = list(w[:5])
    header[3] = bound
    flat = header + [v for x in res for v in x]
    return struct.pack(f'<{len(flat)}I', *flat), len(todo)


# ------------------------------------------------------------------------------------------ Unity's program blob
def _locate(raw):
    """None for a blob that is not a Vulkan program; the program's layout; NotSearchable when it cannot be located"""
    if len(raw) < 32:
        return None
    version, kind = struct.unpack_from('<II', raw, 0)
    if version != PROGRAM_VERSION or kind != PROGRAM_VULKAN:
        return None
    try:
        keywords = struct.unpack_from('<I', raw, 24)[0]
        p = 28
        for _ in range(keywords):
            n = struct.unpack_from('<I', raw, p)[0]
            p = (p + 4 + n + 3) & ~3
        size = struct.unpack_from('<I', raw, p)[0]
        q = p + 4
        count = struct.unpack_from('<I', raw, q)[0] >> 24
        stages = [list(struct.unpack_from('<II', raw, q + 4 + 8 * i)) for i in range(count)]
    except struct.error:
        raise NotSearchable('program blob: its header runs past its end')
    live = [(o, n) for o, n in stages if n]
    if not live or max(o + n for o, n in live) != size or q + size > len(raw):
        raise NotSearchable('program blob: the stages do not end where the data block does')
    if any(raw[q + o:q + o + 4] != b'LOMS' for o, n in live):
        raise NotSearchable('program blob: a stage is not SMOL-V')
    return {'q': q, 'p': p, 'size': size, 'stages': stages}


def _parse_program(raw):
    """the program's layout, or None (not a Vulkan program); NotSearchable when it cannot be located"""
    return _locate(raw)


def search_program(raw):
    """('other' | 'not searched' | 'clean' | 'found', {stage: patched SPIR-V}, reads, layout)"""
    try:
        info = _locate(raw)
    except NotSearchable:
        return 'not searched', {}, 0, None
    if info is None:
        return 'other', {}, 0, None
    q = info['q']
    found, total = {}, 0
    for i, (o, n) in enumerate(info['stages']):
        if not n:
            continue                                       # a stripped stage
        try:
            spirv = smolv.decode(raw[q + o:q + o + n])
            patched, reads = clamp_spirv(spirv)
        except (smolv.SmolvError, NotSearchable):
            return 'not searched', {}, 0, info
        if reads:
            found[i] = patched
            total += reads
    return ('found' if found else 'clean'), found, total, info


def patch_program(raw):
    """(new blob or None, reads clamped). None for a blob that needs nothing or cannot be searched (search_program
    tells which); ClampError when the pattern is there and the program cannot be rewritten."""
    status, found, total, info = search_program(raw)
    if status != 'found':
        return None, 0
    q, size, stages = info['q'], info['size'], info['stages']
    live = [i for i in range(len(stages)) if stages[i][1]]
    if min(stages[i][0] for i in live) < HASH_AT + 16 * len(stages):
        raise ClampError('program blob: the stage hashes are not where they are in the game\'s programs')
    new_code = {}
    for i, patched in found.items():
        code = smolv.encode(patched)
        if smolv.decode(code) != patched:
            raise ClampError('SMOL-V: the encoded stage does not decode to the patched program')
        new_code[i] = code
    # the data block again: the header part as it is, the stages in their order, the changed ones replaced
    order = sorted(live, key=lambda i: stages[i][0])
    first = stages[order[0]][0]
    block = bytearray(raw[q:q + first])
    pos = first
    for i in order:
        o, n = stages[i]
        if o != pos:
            raise ClampError('program blob: the stages are not packed one after the other')
        code = new_code.get(i, raw[q + o:q + o + n])
        struct.pack_into('<II', block, 4 + 8 * i, len(block), len(code))
        if i in new_code:
            block[HASH_AT + 16 * i:HASH_AT + 16 * i + 16] = hashlib.sha256(HASH_TAG + code).digest()[:16]
        block += code
        pos += n
    tail = raw[(q + size + 3) & ~3:]
    head = bytearray(raw[:q])
    struct.pack_into('<I', head, info['p'], len(block))
    out = bytes(head) + bytes(block)
    out += b'\0' * (-len(out) % 4) + tail
    return out, total


# ------------------------------------------------------------------------------------------ the Shader object
def _vertex_blobs(tree):
    """the blob index of every vertex sub-program"""
    found = set()
    for ss in tree['m_ParsedForm']['m_SubShaders']:
        for p in ss['m_Passes']:
            for group in p['progVertex']['m_PlayerSubPrograms']:
                for sp in group:
                    found.add(sp['m_BlobIndex'])
    return found


def _stats():
    return {'searched': 0, 'programs': 0, 'reads': 0, 'not_searched': 0, 'other': 0}


def patch_shader(tree):
    """changes the Shader's compressedBlob in place when a program needs it; (changed, stats)"""
    stats = _stats()
    vertex = _vertex_blobs(tree)
    if not vertex:
        return False, stats
    cb = bytes(tree['compressedBlob'])
    offs, clens, dlens = tree['offsets'], tree['compressedLengths'], tree['decompressedLengths']
    new_parts = []                                         # per platform: its segments, as bytes
    changed = False
    for pi in range(len(offs)):
        try:
            segs = [bytearray(lz4.block.decompress(cb[o:o + c], uncompressed_size=d)) for o, c, d in
                    zip(offs[pi], clens[pi], dlens[pi])]
            n = struct.unpack_from('<I', segs[0], 0)[0] if segs else 0
            table = [list(struct.unpack_from('<III', segs[0], 4 + 12 * i)) for i in range(n)]
        except Exception:                                  # lz4 / struct: this platform's blob cannot be read
            stats['not_searched'] += len(vertex)
            new_parts.append(None)
            continue
        new_segs = list(segs)
        seg_changed = set()
        for bi in sorted(vertex):
            if bi >= n:
                continue                                   # not in this platform's table
            off, ln, sg = table[bi]
            if sg >= len(segs) or off + ln > len(segs[sg]):
                stats['not_searched'] += 1
                continue
            raw = bytes(segs[sg][off:off + ln])
            status, found, _, _ = search_program(raw)
            if status == 'other':
                stats['other'] += 1
                continue
            if status == 'not searched':
                stats['not_searched'] += 1
                continue
            stats['searched'] += 1
            if status == 'clean':
                continue
            new, r = patch_program(raw)
            seg = new_segs[sg] if sg in seg_changed else bytearray(segs[sg])
            seg += b'\0' * (-len(seg) % 4)
            table[bi] = [len(seg), len(new), sg]
            seg += new
            new_segs[sg] = seg
            seg_changed.add(sg)
            stats['programs'] += 1
            stats['reads'] += r
        if seg_changed:
            changed = True
            head = new_segs[0] if 0 in seg_changed else bytearray(segs[0])
            for i, entry in enumerate(table):
                struct.pack_into('<III', head, 4 + 12 * i, *entry)
            new_segs[0] = head
        new_parts.append([bytes(s) for s in new_segs])
    if not changed:
        return False, stats
    blob = bytearray()
    for pi, segs in enumerate(new_parts):
        old = list(zip(offs[pi], clens[pi], dlens[pi]))
        if segs is None:                                   # unreadable: its compressed bytes as they were
            segs_c = [cb[o:o + c] for o, c, d in old]
            offs[pi] = []
            for c in segs_c:
                offs[pi].append(len(blob)); blob += c
            continue
        offs[pi], clens[pi], dlens[pi] = [], [], []
        for k, s in enumerate(segs):
            o, c_len, d_len = old[k]
            same = len(s) == d_len and lz4.block.decompress(cb[o:o + c_len], uncompressed_size=d_len) == s
            c = cb[o:o + c_len] if same else lz4.block.compress(s, store_size=False)   # unchanged: its own bytes
            offs[pi].append(len(blob)); clens[pi].append(len(c)); dlens[pi].append(len(s))
            blob += c
    tree['compressedBlob'] = bytes(blob)
    return True, stats
