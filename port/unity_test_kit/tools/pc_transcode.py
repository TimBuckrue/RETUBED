"""Patch one Unity bundle (bytes) from the Quest build for a Windows player.

  * LDR ASTC Texture2D  -> BC7, EVERY MIP LEVEL TRANSCODED FROM THE QUEST'S OWN MIP (each ASTC mip decoded and encoded
    to BC7 with etcpak; same mip count as the Quest, down to 1x1). wp-barrel (REPAIRS #480): the earlier version let
    UnityPy's set_image regenerate the chain with PIL resize(BICUBIC) of an RGBA image, which Pillow does in
    PREMULTIPLIED alpha (RGBA -> RGBa -> resize -> RGBA): every texel with alpha 0 lost its RGB from mip 1 on. Data
    textures keep data in alpha (the Footlong ORMT maps: O,R,M + a tint mask in A, 0 on the untinted metal), so the
    destructibles' trimsheet had occlusion 0 = black metal at every mip but 0 (black from ~1 m, smoothly with
    distance through trilinear filtering); normal maps lost precision where A is low. The chain is also the Quest's
    exact one now (Unity's mip filter, not bicubic of bicubic) and keeps the 2x2/1x1 tail (padded to one 4x4 block).
  * HDR ASTC Texture2D / Cubemap (lightmaps, reflection probes) -> BC6H (when an encoder such as DirectXTex texconv
    or python bc6h is available and RECOMP_HDR_FORMAT != rgbahalf), otherwise RGBAHalf; every face and mip decoded
    with astc-encoder's HDR profile (UnityPy's default decoder clips HDR to LDR).
  * every serialized file re-targeted Android(13) -> StandaloneWindows64(19)
Normal maps are left in the mobile RGB layout on purpose: the first PC test reuses the shipped Vulkan shader
programs, which were compiled to read that layout.
"""
import io, os, shutil, struct, subprocess, tempfile

try:
    import UnityPy
    import astc_encoder as A
    import etcpak
    import texture2ddecoder as T2D
    from UnityPy.enums import TextureFormat as TF, BuildTarget
    UnityPy.config.FALLBACK_UNITY_VERSION = '6000.3.3f1'
except ImportError:
    UnityPy = A = etcpak = T2D = TF = BuildTarget = None

HDR = ({TF.ASTC_HDR_4x4: 4, TF.ASTC_HDR_5x5: 5, TF.ASTC_HDR_6x6: 6, TF.ASTC_HDR_8x8: 8, TF.ASTC_HDR_10x10: 10, TF.ASTC_HDR_12x12: 12}
       if TF is not None else {66: 4, 67: 5, 68: 6, 69: 8, 70: 10, 71: 12})
LDR = ({TF.ASTC_RGB_4x4: 4, TF.ASTC_RGB_5x5: 5, TF.ASTC_RGB_6x6: 6, TF.ASTC_RGB_8x8: 8, TF.ASTC_RGB_10x10: 10, TF.ASTC_RGB_12x12: 12,
        TF.ASTC_RGBA_4x4: 4, TF.ASTC_RGBA_5x5: 5, TF.ASTC_RGBA_6x6: 6, TF.ASTC_RGBA_8x8: 8, TF.ASTC_RGBA_10x10: 10, TF.ASTC_RGBA_12x12: 12}
       if TF is not None else {48: 4, 49: 5, 50: 6, 51: 8, 52: 10, 53: 12, 54: 4, 55: 5, 56: 6, 57: 8, 58: 10, 59: 12})
_ctx = {}
_bc6h_warned = False

DDS_MAGIC = b'DDS '
DDSD_CAPS = 0x1
DDSD_HEIGHT = 0x2
DDSD_WIDTH = 0x4
DDSD_PITCH = 0x8
DDSD_PIXELFORMAT = 0x1000
DDSCAPS_TEXTURE = 0x1000
DDPF_FOURCC = 0x4
DXGI_FORMAT_R16G16B16A16_FLOAT = 10
DXGI_FORMAT_BC6H_UF16 = 95
DDS_DIMENSION_TEXTURE2D = 3


def find_texconv(explicit=None):
    """Find DirectXTex texconv executable for fast HDR -> BC6H encoding."""
    env = explicit or os.environ.get('RECOMP_TEXCONV')
    if env and os.path.isfile(env):
        return env
    return shutil.which('texconv') or shutil.which('texconv.exe')


def hdr_format_preference():
    return (os.environ.get('RECOMP_HDR_FORMAT') or 'auto').strip().lower()


def _pad4_f16(raw_f16, w, h):
    """Pad tightly packed RGBA16F (8 bytes/texel) image to a multiple of 4 in each dimension."""
    pw, ph = -(-w // 4) * 4, -(-h // 4) * 4
    if (pw, ph) == (w, h):
        return raw_f16, pw, ph
    stride = w * 8
    rows = []
    for y in range(h):
        r = raw_f16[y * stride:(y + 1) * stride]
        rows.append(r + r[-8:] * (pw - w))
    rows += [rows[-1]] * (ph - h)
    return b''.join(rows), pw, ph


def _clamp_f16_unsigned(raw_f16):
    """Clamp negative or NaN IEEE-754 float16 values to +0.0 for unsigned BC6H_UF16 encoding."""
    vals = struct.unpack(f'<{len(raw_f16) // 2}H', raw_f16)
    clamped = []
    changed = False
    for h in vals:
        exp = (h >> 10) & 0x1F
        mant = h & 0x3FF
        if (exp == 31 and mant != 0) or (h & 0x8000):
            clamped.append(0)
            changed = True
        else:
            clamped.append(h)
    return struct.pack(f'<{len(clamped)}H', *clamped) if changed else raw_f16


def _make_dds_rgba16f(rgba_f16, w, h):
    """Wrap raw RGBA16F image bytes into a minimal DX10 DDS container."""
    pf = struct.pack('<8I', 32, DDPF_FOURCC, int.from_bytes(b'DX10', 'little'), 0, 0, 0, 0, 0)
    flags = DDSD_CAPS | DDSD_HEIGHT | DDSD_WIDTH | DDSD_PITCH | DDSD_PIXELFORMAT
    hdr = struct.pack('<7I', 124, flags, h, w, w * 8, 0, 1) + b'\x00' * (11 * 4) + pf + struct.pack('<5I', DDSCAPS_TEXTURE, 0, 0, 0, 0)
    dx10 = struct.pack('<5I', DXGI_FORMAT_R16G16B16A16_FLOAT, DDS_DIMENSION_TEXTURE2D, 0, 1, 0)
    return DDS_MAGIC + hdr + dx10 + rgba_f16


def _extract_dds_payload(dds_bytes, expected_len):
    """Extract raw pixel/block payload from a DX10 DDS file."""
    if len(dds_bytes) < 128 or dds_bytes[:4] != DDS_MAGIC:
        raise ValueError('not a DDS file')
    fourcc = struct.unpack_from('<I', dds_bytes, 84)[0]
    offset = 148 if fourcc == int.from_bytes(b'DX10', 'little') else 128
    payload = dds_bytes[offset:]
    if len(payload) < expected_len:
        raise ValueError(f'DDS payload too short ({len(payload)} < {expected_len})')
    return payload[:expected_len]


def _encode_bc6h_texconv(rgba_f16, w, h, texconv):
    padded, pw, ph = _pad4_f16(_clamp_f16_unsigned(rgba_f16), w, h)
    expected = (pw // 4) * (ph // 4) * 16
    with tempfile.TemporaryDirectory(prefix='retubed_bc6h_') as td:
        in_path = os.path.join(td, 'mip.dds')
        out_path = os.path.join(td, 'out', 'mip.dds')
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(in_path, 'wb') as f:
            f.write(_make_dds_rgba16f(padded, pw, ph))
        r = subprocess.run(
            [texconv, '-f', 'BC6H_UF16', '-m', '1', '-nologo', '-y', '-o', os.path.dirname(out_path), in_path],
            capture_output=True, text=True
        )
        if r.returncode != 0 or not os.path.isfile(out_path):
            raise RuntimeError(f'texconv BC6H failed ({r.returncode}): {r.stdout}{r.stderr}')
        with open(out_path, 'rb') as f:
            return _extract_dds_payload(f.read(), expected)

def _hdr_ctx(b):
    if b not in _ctx: _ctx[b] = A.ASTCContext(A.ASTCConfig(A.ASTCProfile.HDR, b, b, 1, 100.0))
    return _ctx[b]

def _hdr_to_half(d, blk):
    """All images (cubemap faces) x all mips, face-major as Unity stores them -> RGBAHalf bytes."""
    raw = bytes(d.get_image_data()); out = bytearray(); p = 0
    images = max(1, getattr(d, 'm_ImageCount', 1) or 1); mips = max(1, d.m_MipCount or 1)
    for _ in range(images):
        w, h = d.m_Width, d.m_Height
        for _ in range(mips):
            n = -(-w // blk) * -(-h // blk) * 16
            img = A.ASTCImage(A.ASTCType.F16, w, h, 1)
            _hdr_ctx(blk).decompress(raw[p:p + n], img, A.ASTCSwizzle())
            out += bytes(img.data); p += n
            w, h = max(1, w // 2), max(1, h // 2)
    if p != len(raw): raise ValueError(f'{d.m_Name}: consumed {p} of {len(raw)} bytes (layout assumption broken)')
    return bytes(out)

def _hdr_to_bc6h(d, blk, texconv):
    """All images (cubemap faces) x all mips, face-major as Unity stores them -> BC6H_UF16 blocks."""
    raw = bytes(d.get_image_data()); out = bytearray(); p = 0
    images = max(1, getattr(d, 'm_ImageCount', 1) or 1); mips = max(1, d.m_MipCount or 1)
    for _ in range(images):
        w, h = d.m_Width, d.m_Height
        for _ in range(mips):
            n = -(-w // blk) * -(-h // blk) * 16
            img = A.ASTCImage(A.ASTCType.F16, w, h, 1)
            _hdr_ctx(blk).decompress(raw[p:p + n], img, A.ASTCSwizzle())
            out += _encode_bc6h_texconv(bytes(img.data), w, h, texconv)
            p += n
            w, h = max(1, w // 2), max(1, h // 2)
    if p != len(raw): raise ValueError(f'{d.m_Name}: consumed {p} of {len(raw)} bytes (layout assumption broken)')
    return bytes(out)


def _pad4(rgba, w, h):
    """RGBA8 rows (storage order) padded to a multiple of 4 by repeating the last column / row (as UnityPy's pad_image)."""
    pw, ph = -(-w // 4) * 4, -(-h // 4) * 4
    if (pw, ph) == (w, h): return rgba, pw, ph
    rows = []
    for y in range(h):
        r = rgba[y * w * 4:(y + 1) * w * 4]
        rows.append(r + r[-4:] * (pw - w))
    rows += [rows[-1]] * (ph - h)
    return b''.join(rows), pw, ph

def _ldr_to_bc7(d, blk):
    """Each ASTC mip (storage order, bottom-up as Unity keeps it) -> RGBA8 -> BC7. Returns (bytes, mip count)."""
    raw = bytes(d.get_image_data()); out = bytearray(); p = 0
    mips = max(1, d.m_MipCount or 1); w, h = d.m_Width, d.m_Height
    for _ in range(mips):
        n = -(-w // blk) * -(-h // blk) * 16
        bgra = T2D.decode_astc(raw[p:p + n], w, h, blk, blk)
        rgba = bytearray(bgra); rgba[0::4], rgba[2::4] = bgra[2::4], bgra[0::4]
        data, pw, ph = _pad4(bytes(rgba), w, h)
        out += etcpak.compress_bc7(data, pw, ph, None)
        p += n
        w, h = max(1, w // 2), max(1, h // 2)
    if p != len(raw): raise ValueError(f'{d.m_Name}: consumed {p} of {len(raw)} bytes (layout assumption broken)')
    return bytes(out), mips

def patch_bundle(data: bytes, stats: dict) -> bytes:
    if UnityPy is None:
        raise RuntimeError('UnityPy / astc_encoder / etcpak / texture2ddecoder are required for bundle transcoding')
    global _bc6h_warned
    hdr_pref = hdr_format_preference()
    texconv = find_texconv() if hdr_pref != 'rgbahalf' else None
    if hdr_pref == 'bc6h' and not texconv and not _bc6h_warned:
        _bc6h_warned = True
        print('[pc_transcode] RECOMP_HDR_FORMAT=bc6h requested but texconv was not found; falling back to RGBAHalf')
    env = UnityPy.load(io.BytesIO(data))
    for o in env.objects:
        if o.type.name not in ('Texture2D', 'Cubemap'): continue
        d = o.read(); fmt = TF(d.m_TextureFormat)
        if fmt in LDR and o.type.name == 'Texture2D':
            bc7, mips = _ldr_to_bc7(d, LDR[fmt])
            d.image_data = bc7; d.m_CompleteImageSize = len(bc7)
            d.m_TextureFormat = TF.BC7; d.m_MipCount = mips
            if d.m_MipMap is not None: d.m_MipMap = mips > 1
            if d.m_StreamData is not None: d.m_StreamData.path = ''; d.m_StreamData.offset = 0; d.m_StreamData.size = 0
            stats['bc7'] = stats.get('bc7', 0) + 1
        elif fmt in HDR:
            if texconv and hasattr(TF, 'BC6H'):
                bc6h = _hdr_to_bc6h(d, HDR[fmt], texconv)
                d.image_data = bc6h; d.m_CompleteImageSize = len(bc6h) // max(1, getattr(d, 'm_ImageCount', 1) or 1)
                d.m_TextureFormat = TF.BC6H
                stats['hdr_bc6h_' + o.type.name] = stats.get('hdr_bc6h_' + o.type.name, 0) + 1
            else:
                half = _hdr_to_half(d, HDR[fmt])
                d.image_data = half; d.m_CompleteImageSize = len(half) // max(1, getattr(d, 'm_ImageCount', 1) or 1)
                d.m_TextureFormat = TF.RGBAHalf
                stats['hdr_' + o.type.name] = stats.get('hdr_' + o.type.name, 0) + 1
            if d.m_StreamData is not None: d.m_StreamData.path = ''; d.m_StreamData.offset = 0; d.m_StreamData.size = 0
        elif fmt in LDR:
            stats['ldr_astc_cubemap_left'] = stats.get('ldr_astc_cubemap_left', 0) + 1   # none in this game so far
            continue
        else:
            continue
        d.save()
    for sf in env.assets:
        sf.target_platform = BuildTarget.StandaloneWindows64
        sf._m_target_platform = int(BuildTarget.StandaloneWindows64)
        sf.mark_changed()
    return env.file.save(packer='lz4')
