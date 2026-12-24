"""Repair #577: the content conversion clamps the Forward+ light tile reads of the game's vertex programs
(port/unity_test_kit/tools/tiles_clamp.py, smolv.py; pc_transcode.clamp_shaders).

  * SMOL-V: decode and encode are exact inverses on hand-made modules (every encoding path: MemberDecorate runs,
    compact and long vector shuffles, decorations, result deltas), and on the game's own programs when the working
    repository's decoded samples are there (skipped otherwise); smolv_decode.exe is the referee when it is there
  * the clamp: a hand-made vertex module with an unclamped access into a float4[1024] uniform block gets
    UMin(index, 1023) before the access, stays well formed, and a second pass changes nothing; a fragment program, a
    block of another size, and an access that is already clamped are left alone
  * Unity's program blob and Shader object: a hand-made blob in the game's layout gets its vertex stage replaced, its
    sizes and the stage's hash updated, everything else byte for byte as it was; the shader's other blobs keep their
    bytes; a layout it does not know stops with ClampError (the conversion stops, pc_transcode.TileClampError)
  * the converter's stage hashes include the two new tools, so an install's content is converted again once
Nothing here starts the game or reads the game's content."""
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

import lz4.block

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
TOOLS = os.path.join(ROOT, 'port', 'unity_test_kit', 'tools')
sys.path.insert(0, TOOLS)
import smolv  # noqa: E402
import tiles_clamp as TC  # noqa: E402

SAMPLES = os.path.join(ROOT, '_analysis', 'work', 'render', 'out', 'fs_fwd')
DECODER = os.path.join(ROOT, '_analysis', 'tools', 'smolv_build', 'smolv_decode.exe')


# ------------------------------------------------------------------------------------------ a small SPIR-V assembler
def ins(op, *words):
    return [((1 + len(words)) << 16) | op] + list(words)


def string(s):
    b = s.encode() + b'\0'
    b += b'\0' * (-len(b) % 4)
    return list(struct.unpack(f'<{len(b) // 4}I', b))


def module(instructions, bound):
    words = [smolv.SPIRV_MAGIC, 0x00010300, 0x000D000B, bound, 0] + [w for x in instructions for w in x]
    return struct.pack(f'<{len(words)}I', *words)


def vertex_module(stage=0, length=1024, clamped=False, with_glsl=False, index_type='int'):
    """ids: 1 main 2 void 3 fn 4 f32 5 v4 6 int 7 uint 8 c1024 9 arr 10 struct 11 ptrU 12 var 13 ptrUv4 14 c0
    15 ptrFint 16 label 17 iv 18 i 19 ac 20 x 21 glsl 22 umin 23 c1023 24 cast"""
    out = [ins(17, 1)]
    if with_glsl or clamped:
        out.append(ins(11, 21, *string('GLSL.std.450')))
    out += [ins(14, 0, 1), ins(15, stage, 1, *string('main')),
            ins(71, 10, 2), ins(72, 10, 0, 35, 0), ins(71, 9, 6, 16), ins(71, 12, 34, 1), ins(71, 12, 33, 5),
            ins(19, 2), ins(33, 3, 2), ins(22, 4, 32), ins(23, 5, 4, 4), ins(21, 6, 32, 1), ins(21, 7, 32, 0),
            ins(43, 7, 8, length), ins(28, 9, 5, 8), ins(30, 10, 9), ins(32, 11, 2, 10), ins(59, 11, 12, 2),
            ins(32, 13, 2, 5), ins(43, 6, 14, 0), ins(32, 15, 7, 6 if index_type == 'int' else 7)]
    if clamped:
        out.append(ins(43, 7, 23, length - 1))
    out += [ins(54, 2, 1, 0, 3), ins(248, 16), ins(59, 15, 17, 7), ins(61, 6 if index_type == 'int' else 7, 18, 17)]
    idx = 18
    if clamped:
        out += [ins(124, 7, 24, 18), ins(12, 7, 22, 21, 38, 24, 23)]
        idx = 22
        if index_type == 'int':
            out.append(ins(124, 6, 25, 22)); idx = 25
    out += [ins(65, 13, 19, 12, 14, idx), ins(61, 5, 20, 19), ins(253), ins(56)]
    return module(out, 26)


def parse(spirv):
    w = struct.unpack(f'<{len(spirv) // 4}I', spirv)
    out, i = [], 5
    while i < len(w):
        n = w[i] >> 16
        assert n >= 1 and i + n <= len(w), 'malformed'
        out.append(list(w[i:i + n])); i += n
    return w, out


def well_formed(test, spirv):
    """ids defined once and below the bound; the GLSL import, types and constants before the first function"""
    w, out = parse(spirv)
    seen = set()
    first_fn = next(k for k, x in enumerate(out) if (x[0] & 0xFFFF) == 54)
    for k, x in enumerate(out):
        op = x[0] & 0xFFFF
        rid = None
        if op in (11, 19, 21, 22, 23, 28, 30, 32, 33, 248):
            rid = x[1]
        elif smolv._has_result(op) and smolv._has_type(op):
            rid = x[2]
        if op in (21, 43, 11):
            test.assertLess(k, first_fn, 'a declaration inside a function')
        if rid is not None:
            test.assertNotIn(rid, seen, f'id {rid} defined twice')
            test.assertLess(rid, w[3], 'id past the bound')
            seen.add(rid)
    return out


# ------------------------------------------------------------------------------------------ SMOL-V
class SmolvTests(unittest.TestCase):
    def synthetic(self):
        out = [ins(17, 1), ins(11, 2, *string('GLSL.std.450')), ins(14, 0, 1), ins(15, 0, 3, *string('main'), 9),
               ins(71, 9, 11, 0)]
        out += [ins(72, 5, m, 35, 16 * m) for m in range(6)]              # a run of Offset member decorations
        out += [ins(72, 5, 0, 7, 16), ins(72, 6, 0, 24), ins(72, 6, 1, 5)]   # MatrixStride, NonWritable, ColMajor
        out += [ins(19, 4), ins(22, 7, 32), ins(23, 8, 7, 4), ins(30, 5, 8, 8, 8, 8, 8, 8), ins(30, 6, 8, 8),
                ins(33, 10, 4), ins(32, 12, 1, 8), ins(59, 12, 9, 1), ins(43, 7, 13, 0x3F800000)]
        out += [ins(54, 4, 3, 0, 10), ins(248, 14), ins(61, 8, 15, 9),
                ins(79, 8, 16, 15, 15, 3, 2, 1, 0),            # compact shuffle
                ins(79, 8, 17, 15, 16, 7, 5, 1, 0),            # long shuffle (index > 3)
                ins(129, 8, 18, 16, 17), ins(133, 8, 19, 18, 18), ins(12, 8, 20, 2, 69, 19),
                ins(62, 9, 20), ins(253), ins(56)]
        return module(out, 21)

    def test_round_trip_on_hand_made_modules(self):
        for spirv in (self.synthetic(), vertex_module(), vertex_module(clamped=True), vertex_module(stage=4)):
            code = smolv.encode(spirv)
            self.assertEqual(code[:4], b'LOMS')
            self.assertEqual(smolv.decoded_size(code), len(spirv))
            self.assertEqual(smolv.decode(code), spirv)
            self.assertEqual(smolv.encode(smolv.decode(code)), code)
            self.assertLess(len(code), len(spirv))

    def test_bad_input_is_refused(self):
        with self.assertRaises(smolv.SmolvError):
            smolv.decode(b'not smol-v at all, not at all')
        with self.assertRaises(smolv.SmolvError):
            smolv.encode(b'\0' * 24)
        code = smolv.encode(self.synthetic())
        with self.assertRaises(smolv.SmolvError):
            smolv.decode(code[:-3])                    # cut short: the size no longer matches

    @unittest.skipUnless(os.path.isfile(DECODER), 'smolv_decode.exe is in the working repository only')
    def test_the_reference_decoder_agrees(self):
        d = tempfile.mkdtemp(prefix='retubed_smolv_')
        self.addCleanup(shutil.rmtree, d, True)
        for k, spirv in enumerate((self.synthetic(), vertex_module(clamped=True))):
            src, dst = os.path.join(d, f'{k}.smolv'), os.path.join(d, f'{k}.spv')
            with open(src, 'wb') as f:
                f.write(smolv.encode(spirv))
            subprocess.run([DECODER, src, dst], check=True, capture_output=True)
            with open(dst, 'rb') as f:
                self.assertEqual(f.read(), spirv)

    @unittest.skipUnless(os.path.isdir(SAMPLES), "the decoded samples are in the working repository only")
    def test_the_games_own_programs(self):
        # p0.smolv is one whole stage (the program's first; the next starts right after it); the last stage's sample was
        # cut at the end of its program blob and carries the binding table behind it, so it is not a whole SMOL-V
        path = os.path.join(SAMPLES, 'p0.smolv')
        if not os.path.isfile(path):
            self.skipTest('no p0.smolv')
        with open(path, 'rb') as f:
            code = f.read()
        spirv = smolv.decode(code)
        self.assertEqual(len(spirv), smolv.decoded_size(code))
        self.assertEqual(smolv.encode(spirv), code)
        if os.path.isfile(DECODER):
            d = tempfile.mkdtemp(prefix='retubed_smolv_')
            self.addCleanup(shutil.rmtree, d, True)
            subprocess.run([DECODER, path, os.path.join(d, 'p0.spv')], check=True, capture_output=True)
            with open(os.path.join(d, 'p0.spv'), 'rb') as f:
                self.assertEqual(f.read(), spirv)


# ------------------------------------------------------------------------------------------ the clamp
class ClampTests(unittest.TestCase):
    def test_an_unclamped_vertex_access_gets_umin(self):
        for kind in ('int', 'uint'):
            src = vertex_module(index_type=kind)
            new, reads = TC.clamp_spirv(src)
            self.assertEqual(reads, 1)
            out = well_formed(self, new)
            umin = [x for x in out if (x[0] & 0xFFFF) == 12 and x[4] == 38]
            self.assertEqual(len(umin), 1)
            consts = {x[2]: x[3] for x in out if (x[0] & 0xFFFF) == 43}
            self.assertEqual(consts[umin[0][6]], 1023)
            imports = [x for x in out if (x[0] & 0xFFFF) == 11]
            self.assertEqual(len(imports), 1, 'GLSL.std.450 added once')
            ac = next(x for x in out if (x[0] & 0xFFFF) == 65)
            defs = {x[2]: x for x in out if smolv._has_result(x[0] & 0xFFFF) and smolv._has_type(x[0] & 0xFFFF)}
            d = defs[ac[5]]
            if kind == 'int':
                self.assertEqual(d[0] & 0xFFFF, 124)
                d = defs[d[3]]
            self.assertIs(d, umin[0])
            # the access's own operands otherwise as they were, and the new code decodes and re-encodes
            self.assertEqual(ac[:5], [ac[0], 13, 19, 12, 14])
            self.assertEqual(smolv.decode(smolv.encode(new)), new)
            again, n = TC.clamp_spirv(new)
            self.assertEqual((again, n), (new, 0), 'a second pass changes nothing')

    def test_an_existing_import_is_used(self):
        new, reads = TC.clamp_spirv(vertex_module(with_glsl=True))
        out = well_formed(self, new)
        self.assertEqual(len([x for x in out if (x[0] & 0xFFFF) == 11]), 1)
        self.assertEqual(reads, 1)

    def test_left_alone(self):
        for src in (vertex_module(stage=4), vertex_module(length=32), vertex_module(clamped=True),
                    vertex_module(clamped=True, index_type='uint')):
            self.assertEqual(TC.clamp_spirv(src), (src, 0))

    def test_not_spirv_stops(self):
        with self.assertRaises(TC.ClampError):
            TC.clamp_spirv(b'\1\2\3\4' * 8)


# ------------------------------------------------------------------------------------------ Unity's layout
def program_blob(stages, keywords=('_CLUSTER_LIGHT_LOOP', 'FOG_EXP2'), tail=b'\x1b\0\0\0\x04\0\0\0' * 5, flags=1,
                 first=176, kind=None):
    """a program blob in the game's layout. stages: SMOL-V per stage in stage order (b'' = a stripped stage); they are
    written last stage first (the game's vertex stage, stage 0, ends the data block). flags: the word before the
    hashes (1 in most of the game's programs, 15 in Meta/Lit's); first: where the first stage starts"""
    head = struct.pack('<6I', TC.PROGRAM_VERSION, TC.PROGRAM_VULKAN if kind is None else kind, 0, 0, 0, 0)
    head += struct.pack('<I', len(keywords))
    for k in keywords:
        b = k.encode()
        head += struct.pack('<I', len(b)) + b + b'\0' * (-len(b) % 4)
    block = bytearray(first)
    block[0:4] = struct.pack('<I', (len(stages) << 24) | 0x60)
    pos = first
    offsets = [0] * len(stages)
    body = b''
    for i in reversed(range(len(stages))):
        if stages[i]:
            offsets[i] = pos
            pos += len(stages[i])
            body += stages[i]
    for i, st in enumerate(stages):
        struct.pack_into('<II', block, 4 + 8 * i, offsets[i], len(st))
    if first >= 80:
        struct.pack_into('<I', block, 76, flags)
    for i in range(len(stages)):
        if first >= TC.HASH_AT + 16 * (i + 1):
            block[TC.HASH_AT + 16 * i:TC.HASH_AT + 16 * (i + 1)] = bytes(range(16 * i, 16 * (i + 1)))
    block += body
    raw = head + struct.pack('<I', len(block)) + bytes(block)
    raw += b'\0' * (-len(raw) % 4) + tail
    return raw, head, tail


def stages(clamped=False):
    return [smolv.encode(vertex_module(clamped=clamped)), smolv.encode(vertex_module(stage=4))]


def corrupt_size(raw, head, delta=8):
    bad = bytearray(raw)
    struct.pack_into('<I', bad, len(head), struct.unpack_from('<I', bad, len(head))[0] + delta)
    return bytes(bad)


class BlobTests(unittest.TestCase):
    def check_rewritten(self, st, raw, head, tail, vertex_index=0):
        new, reads = TC.patch_program(raw)
        self.assertEqual(reads, 1)
        info = TC._parse_program(new)
        q = info['q']
        for i, (o, n) in enumerate(info['stages']):
            if i == vertex_index:
                self.assertEqual(TC.clamp_spirv(smolv.decode(new[q + o:q + o + n]))[1], 0, 'the new vertex stage is clamped')
                self.assertNotEqual(new[q + TC.HASH_AT + 16 * i:q + TC.HASH_AT + 16 * (i + 1)],
                                    bytes(range(16 * i, 16 * (i + 1))), 'its hash changed')
            else:
                self.assertEqual(new[q + o:q + o + n] if n else b'', st[i], f'stage {i} byte for byte')
                if n:
                    self.assertEqual(new[q + TC.HASH_AT + 16 * i:q + TC.HASH_AT + 16 * (i + 1)],
                                     bytes(range(16 * i, 16 * (i + 1))), f'stage {i} keeps its hash')
        self.assertEqual(new[:len(head)], head, 'keywords as they were')
        self.assertTrue(new.endswith(tail), 'the binding table as it was')
        self.assertEqual(TC.patch_program(new), (None, 0), 'a second pass changes nothing')
        self.assertEqual(TC.search_program(new)[0], 'clean')

    def test_the_games_layout(self):
        st = stages()
        raw, head, tail = program_blob(st)
        self.assertEqual(TC.search_program(raw)[0], 'found')
        self.check_rewritten(st, raw, head, tail)

    def test_meta_lit_flags(self):
        # Meta/Lit's programs (a dedup bundle of the game) have 15 in the word before the hashes, the others 1
        st = stages()
        raw, head, tail = program_blob(st, flags=15)
        self.check_rewritten(st, raw, head, tail)

    def test_other_stage_counts_and_stripped_stages(self):
        frag = smolv.encode(vertex_module(stage=4))
        vert = smolv.encode(vertex_module())
        for st in ([vert], [vert, frag, frag], [vert, b''], [vert, b'', frag]):
            raw, head, tail = program_blob(st, first=TC.HASH_AT + 16 * len(st) + 16)
            self.check_rewritten(st, raw, head, tail)
        st = [frag, vert]                                   # the vertex stage is not the last one written
        raw, head, tail = program_blob(st)
        self.check_rewritten(st, raw, head, tail, vertex_index=1)

    def test_already_clamped_and_other_blobs_are_left(self):
        raw, _, _ = program_blob(stages(clamped=True))
        self.assertEqual(TC.search_program(raw)[0], 'clean')
        self.assertEqual(TC.patch_program(raw), (None, 0))
        params = struct.pack('<8I', TC.PROGRAM_VERSION, 8, 0, 0, 0, 0, 0, 0)       # a parameter blob
        self.assertEqual(TC.search_program(params)[0], 'other')
        other_api, _, _ = program_blob(stages(), kind=4)                          # not a Vulkan program
        self.assertEqual(TC.search_program(other_api)[0], 'other')
        self.assertEqual(TC.patch_program(other_api), (None, 0))

    def test_a_program_that_cannot_be_located_is_not_searched(self):
        raw, head, _ = program_blob(stages())
        bad = corrupt_size(raw, head)                                             # the data block's size is wrong
        self.assertEqual(TC.search_program(bad)[0], 'not searched')
        self.assertEqual(TC.patch_program(bad), (None, 0), 'left as it is, no stop')
        q = len(head) + 4
        o0 = struct.unpack_from('<I', raw, q + 4)[0]
        bad = bytearray(raw); bad[q + o0:q + o0 + 4] = b'XXXX'                    # a stage that is not SMOL-V
        self.assertEqual(TC.search_program(bytes(bad))[0], 'not searched')
        bad = bytearray(raw); bad[q + o0 + 30:q + o0 + 40] = b'\xff' * 10         # SMOL-V that does not decode
        self.assertEqual(TC.search_program(bytes(bad))[0], 'not searched')
        self.assertEqual(TC.search_program(raw[:40])[0], 'not searched', 'a header that runs past the end')

    def test_the_pattern_in_a_program_that_cannot_be_rewritten_stops(self):
        st = stages()
        raw, _, _ = program_blob(st, first=TC.HASH_AT + 8)                        # no room for the stage hashes
        self.assertEqual(TC.search_program(raw)[0], 'found')
        with self.assertRaises(TC.ClampError):
            TC.patch_program(raw)


def shader_tree(blobs):
    """a Shader type tree with one Vulkan segment: blob 0 a parameter blob, the rest program blobs named by vertex
    sub-programs"""
    entries = []
    body = bytearray()
    base = 4 + 12 * len(blobs)
    for b in blobs:
        entries.append((base + len(body), len(b), 0))
        body += b + b'\0' * (-len(b) % 4)
    seg = struct.pack('<I', len(blobs)) + b''.join(struct.pack('<III', *e) for e in entries) + bytes(body)
    comp = lz4.block.compress(seg, store_size=False)
    sub = [{'m_BlobIndex': i, 'm_KeywordIndices': []} for i in range(1, len(blobs))]
    return {
        'm_ParsedForm': {'m_Name': 'Test/Lit', 'm_SubShaders': [{'m_Passes': [
            {'progVertex': {'m_PlayerSubPrograms': [[], [], [], sub]}}]}]},
        'platforms': [18], 'offsets': [[0]], 'compressedLengths': [[len(comp)]], 'decompressedLengths': [[len(seg)]],
        'compressedBlob': comp}


def segment(tree):
    cb = bytes(tree['compressedBlob'])
    seg = lz4.block.decompress(cb[tree['offsets'][0][0]:][:tree['compressedLengths'][0][0]],
                               uncompressed_size=tree['decompressedLengths'][0][0])
    n = struct.unpack_from('<I', seg, 0)[0]
    return seg, [struct.unpack_from('<III', seg, 4 + 12 * i) for i in range(n)]


def stats(**kw):
    out = {'searched': 0, 'programs': 0, 'reads': 0, 'not_searched': 0, 'other': 0}
    out.update(kw)
    return out


class ShaderTests(unittest.TestCase):
    def test_the_shader_object(self):
        params = struct.pack('<4I', TC.PROGRAM_VERSION, 8, 0, 0) + b'urp_TileBuffer\0\0'
        p1, _, _ = program_blob(stages())
        p2, _, _ = program_blob(stages(clamped=True))
        tree = shader_tree([params, p1, p2])
        old_seg, old_table = segment(tree)
        changed, st = TC.patch_shader(tree)
        self.assertEqual((changed, st), (True, stats(searched=2, programs=1, reads=1)))
        seg, table = segment(tree)
        self.assertEqual(seg[4 + 12 * 3:len(old_seg)], old_seg[4 + 12 * 3:], 'every old byte stays where it was')
        self.assertEqual(table[0], old_table[0]); self.assertEqual(table[2], old_table[2])
        self.assertEqual(table[1][0] % 4, 0)
        self.assertGreaterEqual(table[1][0], len(old_seg), 'the changed program is written after the old bytes')
        new = seg[table[1][0]:table[1][0] + table[1][1]]
        self.assertEqual(TC.patch_program(new), (None, 0))
        self.assertEqual(TC.patch_shader(tree), (False, stats(searched=2)), 'a second pass changes nothing')

    def test_a_shader_without_vertex_programs(self):
        tree = shader_tree([b'\0' * 16])
        tree['m_ParsedForm']['m_SubShaders'][0]['m_Passes'][0]['progVertex']['m_PlayerSubPrograms'] = [[]]
        self.assertEqual(TC.patch_shader(tree), (False, stats()))

    def test_programs_that_cannot_be_located_are_counted_not_stopped(self):
        p1, head, _ = program_blob(stages())
        tree = shader_tree([b'\0' * 16, corrupt_size(p1, head), p1])
        changed, st = TC.patch_shader(tree)
        self.assertEqual((changed, st), (True, stats(searched=1, programs=1, reads=1, not_searched=1)))
        # a whole blob that cannot be decompressed: every vertex program of it not searched
        tree = shader_tree([b'\0' * 16, p1])
        tree['compressedBlob'] = b'\xff' * 16
        before = bytes(tree['compressedBlob'])
        self.assertEqual(TC.patch_shader(tree), (False, stats(not_searched=1)))
        self.assertEqual(bytes(tree['compressedBlob']), before)

    def test_the_pattern_that_cannot_be_rewritten_stops_the_shader(self):
        bad, _, _ = program_blob(stages(), first=TC.HASH_AT + 8)
        tree = shader_tree([b'\0' * 16, bad])
        before = bytes(tree['compressedBlob'])
        with self.assertRaises(TC.ClampError):
            TC.patch_shader(tree)
        self.assertEqual(bytes(tree['compressedBlob']), before, 'nothing half written')


class ConverterTests(unittest.TestCase):
    def test_the_stage_hashes_include_the_new_tools(self):
        sys.path.insert(0, os.path.join(ROOT, 'recomp', 'player'))
        import convert_content as CC
        for stage in ('bundles', 'resources', 'loadingscene', 'addons'):
            self.assertIn('pc_transcode.py', CC.STAGE_TOOLS[stage])
            self.assertIn('tiles_clamp.py', CC.STAGE_TOOLS[stage])
            self.assertIn('smolv.py', CC.STAGE_TOOLS[stage])
        for f in ('tiles_clamp.py', 'smolv.py'):
            self.assertTrue(os.path.isfile(os.path.join(CC.KIT_TOOLS, f)))

    def test_the_transcoders_counts_and_stop(self):
        try:
            import pc_transcode as PT
        except ImportError as e:                       # the converter's own packages (astc-encoder, etcpak, ...)
            self.skipTest(f'pc_transcode needs {e.name}')
        p1, head, _ = program_blob(stages())

        class Obj:
            def __init__(self, tree, pid):
                self.tree, self.path_id, self.saved = tree, pid, None
                self.type = type('T', (), {'name': 'Shader'})

            def read_typetree(self):
                return self.tree

            def save_typetree(self, tree):
                self.saved = tree

        env = type('E', (), {})()
        ok, odd = Obj(shader_tree([b'\0' * 16, p1]), 1), Obj(shader_tree([b'\0' * 16, corrupt_size(p1, head)]), 2)
        env.objects = [ok, odd]
        counts = {}
        PT.clamp_shaders(env, counts)
        self.assertEqual(counts, {'tile_clamp_searched': 1, 'tile_clamp_programs': 1, 'tile_clamp_reads': 1,
                                  'tile_clamp_not_searched': 1, 'tile_clamp_not_searched_shaders': 1})
        self.assertIsNotNone(ok.saved)
        self.assertIsNone(odd.saved, 'a shader that was not changed is not written')
        bad, _, _ = program_blob(stages(), first=TC.HASH_AT + 8)
        env.objects = [Obj(shader_tree([b'\0' * 16, bad]), 3)]
        with self.assertRaises(PT.TileClampError) as cm:
            PT.clamp_shaders(env, {})
        self.assertIn('repair #577', str(cm.exception))
        self.assertIn('Test/Lit', str(cm.exception))


def container(build):
    return os.path.join(ROOT, build, 'com.rustltd.h3vr2', 'footlong.base.hdog')


# per game build: vertex programs searched, clamped, reads clamped (v200609 adds the Slime shader's 74 programs and
# 44 more of Footlong Standard and 2 of the fallback shader; the clamped ones are the same 36 of ParticleScattering)
WHOLE_CONTENT = {'v200599': (6898, 36, 216), 'v200609': (7018, 36, 216)}
PRESENT = [b for b in WHOLE_CONTENT if os.path.isfile(container(b))]


@unittest.skipUnless(os.environ.get('RETUBED_CONTENT_CHECKS') == '1' and PRESENT,
                     'the whole content file (about 2 minutes a build): RETUBED_CONTENT_CHECKS=1 in the working repository')
class WholeContentTest(unittest.TestCase):
    def test_every_vertex_program_of_the_game_is_searched(self):
        sys.path.insert(0, os.path.join(ROOT, 'recomp', 'dev'))
        import check_tile_clamp
        for build in PRESENT:
            with self.subTest(build=build):
                searched, programs, reads = WHOLE_CONTENT[build]
                r = check_tile_clamp.check(container(build), note=lambda s: None)
                self.assertEqual(r.get('tile_clamp_not_searched', 0), 0, r['bundles_not_searched'])
                self.assertEqual((r.get('tile_clamp_programs'), r.get('tile_clamp_reads')), (programs, reads))
                self.assertEqual(r.get('tile_clamp_searched'), searched)


if __name__ == '__main__':
    unittest.main()
