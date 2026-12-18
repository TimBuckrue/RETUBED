"""SMOL-V <-> SPIR-V in Python: decode and encode, byte for byte as SMOL-V's own C++ code (encoding version 1).

Unity keeps each Vulkan shader stage as SMOL-V, a compact transform of SPIR-V. Repair #577 (port/REPAIRS.md) decodes a
few vertex programs, changes them, and encodes them again, so the release needs both directions without a native tool.
Ported from smol-v by Aras Pranckevicius (https://github.com/aras-p/smol-v, used here under its public-domain licence,
the Unlicense; MIT is the other choice it offers). Only what Unity's programs use: no debug-info stripping, no
"before version 0" decoding.

    decode(smolv_bytes) -> spirv_bytes        encode(spirv_bytes) -> smolv_bytes
Both raise SmolvError on input they cannot read.
"""
import struct

SMOL_MAGIC = 0x534D4F4C          # "SMOL" (the bytes 'LOMS' little-endian)
SPIRV_MAGIC = 0x07230203
VERSION = 1                      # SMOL-V encoding version written
M32 = 0xFFFFFFFF

# per SPIR-V op (0..366, SMOL-V version 1): has result, has type, ids written as deltas from the result, varint rest
_TABLE = (
    "0000110000000001000000000000000000011100000010001101112100010001000100011100100110011001100110011001100110011001"
    "1001100110011001100110011001100110011001100100011100110011001100119011011100110011001100110011901100110011011100"
    "0000119011001101110011110021000000001101110011001100110011000001000110000000000011001111112111211190111111211110"
    "1100110011001121112111311131112111211131113111211131113111210031111011101110112011101120111011101100111011101110"
    "1110111011101110111011101110111011101110111011111110110011101110112011201120112011201120112011201120112011201120"
    "1120112011201120112011201120112011201120112011201120110011101110111011101110111011101120112011201120112011201120"
    "1110113011201120112011201120112011201120112011201120112011201120112011201120112011201120112011201100110011201120"
    "1120112011201120111011401130113011101110110011001100110011001100110011001100110011001100000000000000000011001100"
    "0030002011001100000011001100110011001100110011001100110011001100110011001100110011001100002100111000001000310000"
    "0000000000000000000000001100110000001100110011001100110011001100110011001100110011001100110011001100110011001100"
    "0000000011001100110011001100000000001100110011001100110011001100110000000000110011000000000011001100112111211131"
    "1131112111211131113111211131113111100000110000001100110011001100110011001100110011010021110000010001111111111111"
    "1111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111"
    "111111111111")
_OPS = len(_TABLE) // 4
assert _OPS == 367, _OPS

OP_DECORATE, OP_MEMBER_DECORATE, OP_VECTOR_SHUFFLE, OP_SHUFFLE_COMPACT = 71, 72, 79, 13
OP_LOAD, OP_ACCESS_CHAIN = 61, 65
_SWAP = {71: 0, 0: 71, 61: 1, 1: 61, 62: 2, 2: 62, 65: 3, 3: 65, 79: 4, 4: 79, 72: 7, 7: 72, 248: 8, 8: 248, 59: 9, 9: 59,
         133: 10, 10: 133, 129: 11, 11: 129, 32: 14, 14: 32, 127: 15, 15: 127}


class SmolvError(ValueError):
    pass


def _field(op, k):
    return int(_TABLE[op * 4 + k]) if 0 <= op < _OPS else 0


def _has_result(op): return _field(op, 0) != 0
def _has_type(op): return _field(op, 1) != 0
def _delta_count(op): return _field(op, 2)
def _var_rest(op): return _field(op, 3) != 0


def _decoration_extra(dec):
    if dec == 0 or 2 <= dec <= 5:
        return 0
    if 29 <= dec <= 37:
        return 1
    return -1


def _zig(i):
    i &= M32
    s = i - (1 << 32) if i & 0x80000000 else i
    return ((i << 1) ^ (s >> 31)) & M32


def _unzig(u):
    return ((u >> 1) ^ M32) & M32 if u & 1 else u >> 1


def _encode_len(op, n):
    n -= 1
    if op in (OP_VECTOR_SHUFFLE, OP_SHUFFLE_COMPACT): n -= 4
    if op == OP_DECORATE: n -= 2
    if op in (OP_LOAD, OP_ACCESS_CHAIN): n -= 3
    return n


def _decode_len(op, n):
    n += 1
    if op in (OP_VECTOR_SHUFFLE, OP_SHUFFLE_COMPACT): n += 4
    if op == OP_DECORATE: n += 2
    if op in (OP_LOAD, OP_ACCESS_CHAIN): n += 3
    return n & M32


def _varint(out, v):
    v &= M32
    while v > 127:
        out.append((v & 127) | 128)
        v >>= 7
    out.append(v & 127)


class _Reader:
    def __init__(self, b, pos):
        self.b, self.p = b, pos

    def varint(self):
        v = shift = 0
        b = self.b
        while self.p < len(b):
            x = b[self.p]; self.p += 1
            v |= (x & 127) << shift
            shift += 7
            if not x & 128:
                break
        return v & M32

    def u32(self):
        if self.p + 4 > len(self.b):
            raise SmolvError('SMOL-V: truncated')
        v = struct.unpack_from('<I', self.b, self.p)[0]; self.p += 4
        return v

    def byte(self):
        if self.p >= len(self.b):
            raise SmolvError('SMOL-V: truncated')
        v = self.b[self.p]; self.p += 1
        return v


def decoded_size(smolv):
    """the SPIR-V size the header announces, or 0 when this is not SMOL-V"""
    if len(smolv) < 24:
        return 0
    magic, ver = struct.unpack_from('<II', smolv, 0)
    if magic != SMOL_MAGIC or not 0x00010000 <= (ver & 0x00FFFFFF) <= 0x00010600 or (ver >> 24) > VERSION:
        return 0
    return struct.unpack_from('<I', smolv, 20)[0]


def decode(smolv):
    size = decoded_size(smolv)
    if not size:
        raise SmolvError('not SMOL-V (or an encoding version this decoder does not know)')
    r = _Reader(smolv, 4)
    ver = r.u32(); smol_version = ver >> 24
    out = [SPIRV_MAGIC, ver & 0x00FFFFFF, r.u32(), r.u32(), r.u32()]
    r.p += 4                                     # the decoded size
    if smol_version not in (0, 1):
        raise SmolvError(f'SMOL-V encoding version {smol_version}')
    prev_result = prev_decorate = 0
    b = smolv
    while r.p < len(b):
        val = r.varint()
        n = ((val >> 20) << 4) | ((val >> 4) & 0xF)
        op = ((val >> 4) & 0xFFF0) | (val & 0xF)
        op = _SWAP.get(op, op)
        n = _decode_len(op, n)
        swizzle = op == OP_SHUFFLE_COMPACT
        if swizzle:
            op = OP_VECTOR_SHUFFLE
        out.append((n << 16) | op)
        k = 1
        if _has_type(op):
            out.append(r.varint()); k += 1
        if _has_result(op):
            prev_result = (prev_result + _unzig(r.varint())) & M32
            out.append(prev_result); k += 1
        if op in (OP_DECORATE, OP_MEMBER_DECORATE):
            prev_decorate = (prev_decorate + _unzig(r.varint())) & M32
            out.append(prev_decorate); k += 1
        if op == OP_MEMBER_DECORATE:
            count = r.byte()
            prev_index = prev_offset = 0
            for m in range(count):
                index = (r.varint() + prev_index) & M32; prev_index = index
                dec = r.varint()
                extra = _decoration_extra(dec)
                mlen = r.varint() + 4 if extra == -1 else 4 + extra
                if m != 0:
                    out.append((mlen << 16) | op); out.append(prev_decorate)
                out.append(index); out.append(dec)
                if dec == 35:
                    if mlen != 5:
                        raise SmolvError('SMOL-V: Offset decoration of an unexpected length')
                    prev_offset = (r.varint() + prev_offset) & M32
                    out.append(prev_offset)
                else:
                    for _ in range(4, mlen):
                        out.append(r.varint())
            continue
        for _ in range(_delta_count(op)):
            if k >= n:
                break
            out.append((prev_result - _unzig(r.varint())) & M32); k += 1
        if swizzle and n <= 9:
            s = r.byte()
            for i, sh in ((5, 6), (6, 4), (7, 2), (8, 0)):
                if n > i:
                    out.append((s >> sh) & 3)
        elif _var_rest(op):
            for _ in range(k, n):
                out.append(r.varint())
        else:
            for _ in range(k, n):
                out.append(r.u32())
    data = struct.pack(f'<{len(out)}I', *out)
    if len(data) != size:
        raise SmolvError(f'SMOL-V: decoded {len(data)} bytes, the header says {size}')
    return data


def encode(spirv):
    if len(spirv) % 4 or len(spirv) < 20:
        raise SmolvError('not SPIR-V (size)')
    w = struct.unpack(f'<{len(spirv) // 4}I', spirv)
    if w[0] != SPIRV_MAGIC or not 0x00010000 <= w[1] <= 0x00010600:
        raise SmolvError('not SPIR-V (header)')
    out = bytearray(struct.pack('<6I', SMOL_MAGIC, (w[1] & 0x00FFFFFF) + (VERSION << 24), w[2], w[3], w[4], len(spirv)))
    prev_result = prev_decorate = 0
    i, end = 5, len(w)
    while i < end:
        n, op = w[i] >> 16, w[i] & 0xFFFF
        if n < 1 or i + n > end:
            raise SmolvError('SPIR-V: malformed instruction')
        words = w[i:i + n]
        swizzle = 0
        if op == OP_VECTOR_SHUFFLE and n <= 9:
            s = [words[j] if n > j else 0 for j in (5, 6, 7, 8)]
            if all(x < 4 for x in s):
                op = OP_SHUFFLE_COMPACT
                swizzle = (s[0] << 6) | (s[1] << 4) | (s[2] << 2) | s[3]
        ln = _encode_len(op, n)
        if ln > 0xFFFF or ln < 0:
            raise SmolvError('SPIR-V: instruction too short for its op')
        rop = _SWAP.get(op, op)
        _varint(out, ((ln >> 4) << 20) | ((rop >> 4) << 8) | ((ln & 0xF) << 4) | (rop & 0xF))
        k = 1
        if _has_type(op):
            if k >= n: raise SmolvError('SPIR-V: missing type')
            _varint(out, words[k]); k += 1
        if _has_result(op):
            if k >= n: raise SmolvError('SPIR-V: missing result')
            _varint(out, _zig(words[k] - prev_result)); prev_result = words[k]; k += 1
        if op in (OP_DECORATE, OP_MEMBER_DECORATE):
            if k >= n: raise SmolvError('SPIR-V: missing decoration target')
            _varint(out, _zig(words[k] - prev_decorate)); prev_decorate = words[k]; k += 1
        if op == OP_MEMBER_DECORATE:
            target = words[k - 1]
            j = i
            prev_index = prev_offset = 0
            count_at = len(out); out.append(0)
            count = 0
            while j < end and count < 255:
                mn, mop = w[j] >> 16, w[j] & 0xFFFF
                if mn < 1 or j + mn > end:
                    raise SmolvError('SPIR-V: malformed instruction')
                if mop != OP_MEMBER_DECORATE:
                    break
                if mn < 4:
                    raise SmolvError('SPIR-V: short MemberDecorate')
                if w[j + 1] != target:
                    break
                index = w[j + 2]
                _varint(out, index - prev_index); prev_index = index
                dec = w[j + 3]
                _varint(out, dec)
                extra = _decoration_extra(dec)
                if extra == -1:
                    _varint(out, mn - 4)
                elif extra + 4 != mn:
                    raise SmolvError('SPIR-V: MemberDecorate of an unexpected length')
                if dec == 35:
                    if mn != 5:
                        raise SmolvError('SPIR-V: Offset decoration of an unexpected length')
                    _varint(out, w[j + 4] - prev_offset); prev_offset = w[j + 4]
                else:
                    for x in w[j + 4:j + mn]:
                        _varint(out, x)
                j += mn
                count += 1
            out[count_at] = count
            i = j
            continue
        for _ in range(_delta_count(op)):
            if k >= n:
                break
            _varint(out, _zig(prev_result - words[k])); k += 1
        if op == OP_SHUFFLE_COMPACT:
            out.append(swizzle)
        elif _var_rest(op):
            for x in words[k:]:
                _varint(out, x)
        else:
            out += struct.pack(f'<{n - k}I', *words[k:]) if n > k else b''
        i += n
    return bytes(out)
