"""Patch one Unity bundle (bytes) from the Quest build for a Windows player.

  * LDR ASTC Texture2D  -> BC7, EVERY MIP LEVEL TRANSCODED FROM THE QUEST'S OWN MIP (each ASTC mip decoded and encoded
    to BC7 with etcpak; same mip count as the Quest, down to 1x1). wp-barrel (REPAIRS #480): the earlier version let
    UnityPy's set_image regenerate the chain with PIL resize(BICUBIC) of an RGBA image, which Pillow does in
    PREMULTIPLIED alpha (RGBA -> RGBa -> resize -> RGBA): every texel with alpha 0 lost its RGB from mip 1 on. Data
    textures keep data in alpha (the Footlong ORMT maps: O,R,M + a tint mask in A, 0 on the untinted metal), so the
    destructibles' trimsheet had occlusion 0 = black metal at every mip but 0 (black from ~1 m, smoothly with
    distance through trilinear filtering); normal maps lost precision where A is low. The chain is also the Quest's
    exact one now (Unity's mip filter, not bicubic of bicubic) and keeps the 2x2/1x1 tail (padded to one 4x4 block).
  * HDR ASTC Texture2D / Cubemap (lightmaps, reflection probes) -> RGBAHalf, every face and mip decoded with
    astc-encoder's HDR profile (UnityPy's default decoder clips HDR to LDR). BC6H would be 4x smaller; no encoder
    is available offline, RGBAHalf is exact and fine for testing.
  * every serialized file re-targeted Android(13) -> StandaloneWindows64(19)
  * every Shader: its Vulkan vertex programs' reads of the Forward+ light tiles (urp_Tiles, urp_ZBins) clamped to the
    1024 vectors of their buffer (port/REPAIRS.md #577, tiles_clamp.py). A program that has the pattern and cannot be
    rewritten stops the conversion (TileClampError); one whose stages cannot be located is counted as not searched
Normal maps are left in the mobile RGB layout on purpose: the first PC test reuses the shipped Vulkan shader
programs, which were compiled to read that layout.
"""
import io, struct, UnityPy, astc_encoder as A, etcpak, texture2ddecoder as T2D
import tiles_clamp
from UnityPy.enums import TextureFormat as TF, BuildTarget
UnityPy.config.FALLBACK_UNITY_VERSION = '6000.3.3f1'

HDR = {TF.ASTC_HDR_4x4: 4, TF.ASTC_HDR_5x5: 5, TF.ASTC_HDR_6x6: 6, TF.ASTC_HDR_8x8: 8, TF.ASTC_HDR_10x10: 10, TF.ASTC_HDR_12x12: 12}
LDR = {TF.ASTC_RGB_4x4: 4, TF.ASTC_RGB_5x5: 5, TF.ASTC_RGB_6x6: 6, TF.ASTC_RGB_8x8: 8, TF.ASTC_RGB_10x10: 10, TF.ASTC_RGB_12x12: 12,
       TF.ASTC_RGBA_4x4: 4, TF.ASTC_RGBA_5x5: 5, TF.ASTC_RGBA_6x6: 6, TF.ASTC_RGBA_8x8: 8, TF.ASTC_RGBA_10x10: 10, TF.ASTC_RGBA_12x12: 12}
_ctx = {}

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

class TileClampError(RuntimeError):
    pass


def clamp_shaders(env, stats: dict):
    """repair #577: each Shader of the bundle through tiles_clamp.patch_shader (changed ones written back). Counted in
    stats: tile_clamp_searched / _programs / _reads, and _not_searched / _not_searched_shaders (programs whose stages
    could not be located: left as they are, the conversion goes on)"""
    for o in env.objects:
        if o.type.name != 'Shader': continue
        tree = o.read_typetree()
        try:
            changed, st = tiles_clamp.patch_shader(tree)
        except (tiles_clamp.ClampError, ValueError) as e:
            name = tree.get('m_ParsedForm', {}).get('m_Name', '?')
            raise TileClampError(f'repair #577: shader {name!r} (path id {o.path_id}): {e}') from e
        for k in ('searched', 'programs', 'reads', 'not_searched'):
            if st[k]:
                stats['tile_clamp_' + k] = stats.get('tile_clamp_' + k, 0) + st[k]
        if st['not_searched']:
            stats['tile_clamp_not_searched_shaders'] = stats.get('tile_clamp_not_searched_shaders', 0) + 1
        if changed:
            o.save_typetree(tree)


def patch_bundle(data: bytes, stats: dict) -> bytes:
    env = UnityPy.load(io.BytesIO(data))
    clamp_shaders(env, stats)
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
            half = _hdr_to_half(d, HDR[fmt])
            d.image_data = half; d.m_CompleteImageSize = len(half) // max(1, getattr(d, 'm_ImageCount', 1) or 1)
            d.m_TextureFormat = TF.RGBAHalf
            if d.m_StreamData is not None: d.m_StreamData.path = ''; d.m_StreamData.offset = 0; d.m_StreamData.size = 0
            stats['hdr_' + o.type.name] = stats.get('hdr_' + o.type.name, 0) + 1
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
