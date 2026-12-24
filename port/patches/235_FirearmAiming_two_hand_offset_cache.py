"""FirearmAiming.ApplyAiming: the two-hand offset cache, left / right by the first hand (see port/REPAIRS.md #235).
RUNTIME.

0x4CA77AC. With two hands on an aimable firearm, ApplyAiming builds the offset of the aimed pose from each grip's hold
pose: pose2 (Pose::Pose at 0x4CA95B0, x22 = sp+0x150, from _grip0HoldPose) and pose3 (0x4CA967C, x24 = sp+0x130,
from _grip1HoldPose). Then (0x4CA9680..0x4CA96E8), with eq = (_heldHand0.xrHand == Left):
    x8  = eq ? pose2 : pose3   -> 28 bytes to _twoHandOffsetCacheL (+0x64)
    x11 = eq ? 0x190 : 0x198   -> _twoHandOffsetCacheLGrip (+0xA0) = eq ? _heldGrip0 : _heldGrip1
    x24 = eq ? pose3 : pose2   -> 28 bytes to _twoHandOffsetCacheR (+0x80)
    x22 = eq ? 0x198 : 0x190   -> _twoHandOffsetCacheRGrip (+0xA8) = eq ? _heldGrip1 : _heldGrip0
Rewind left the two pose addresses as `__frame()` opaques and the copies as raw loads, which threw on every frame a
gun was held in two hands (ApplyAiming is the held firearm's pose modifier). Repaired: the two Pose selects; the grip
selects were already right. The two-hand filtering condition after it was checked (it really reads the Grip button
of _heldHand0 for both grips: 0x4CA9824).
v200596 changed other parts of ApplyAiming (early return when the interactable is not its root, the one-main-grip
rotation now a plain Quaternion product) but not this block: only temporaries renumbered, so it is found by shape.
v200609 reworked the cache (one-hand offset cache: an OffsetCache struct of two poses and two grips, written to
_oneHandOffsetCacheNext at +0xB0 and blended over 0.2 s, was 0.4 s). The same block writes it, with the same defect:
ApplyAiming 0x4CB8230, poses sp+0x140 (grip0, Pose::Pose 0x4CB9D88) and sp+0x120 (grip1, 0x4CB9E54), then
0x4CB9E70..0x4CB9EBC with eq = (_heldHand0.xrHand == Left): x8 = eq ? grip0 pose : grip1 pose -> OffsetL (+0xB0),
x11 = eq ? _heldGrip0 (0x1D8) : _heldGrip1 (0x1E0) -> GripL (+0xE8), x23 = eq ? grip1 pose : grip0 pose -> OffsetR
(+0xCC), GripR (+0xF0) = eq ? _heldGrip1 : _heldGrip0. Re-derived on that code: the same two selects, new names.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

P = 'Footlong/Footlong/FirearmAiming.cs'
if not os.path.exists(path(P)):
    print('235: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #235)'
if TAG in s:
    print('235: already applied'); sys.exit(0)

# Found by shape (temporaries renumber with every build: num50 / t424 on v200584, num47 / t413 on v200596): from the
# two `__frame()` selects on (_heldHand0.xrHand == Left) to the last raw store into the cache's OffsetR.
RX = re.compile(r'(?m)^\t\t\tInput\.XRHand (\w+) = _heldHand0\.xrHand;\n'
                r'((?:\t\t\tlong \w+ = \(\(\1 != Input\.XRHand\.Left\) \? __Rewind\.Opaque<long>\("__frame\(\)"\) : '
                r'__Rewind\.Opaque<long>\("__frame\(\)"\)\);\n){2}'
                r'(?:\t\t\t[^\n]*\n)*?\t\t\t_oneHandOffsetCacheNext\.OffsetR\.rotation = new Quaternion\([^\n]*\n)')
ms = list(RX.finditer(s))
if len(ms) != 1: raise SystemExit(f'235: offset cache x{len(ms)}')
m = ms[0]
hand, region = m.group(1), m.group(2)
LG = re.compile(r'\t\t\tGrip (\w+) = \(\(' + hand + r' != Input\.XRHand\.Left\) \? _heldGrip1 : _heldGrip0\);\n')
lg = LG.findall(region)
if len(lg) != 1: raise SystemExit(f'235: the left-grip select x{len(lg)}')
RG = f'\t\t\t_oneHandOffsetCacheNext.GripR = (({hand} != Input.XRHand.Left) ? _heldGrip0 : _heldGrip1);\n'
if region.count(f'\t\t\t_oneHandOffsetCacheNext.GripL = {lg[0]};\n') != 1 or region.count(RG) != 1:
    raise SystemExit('235: the grip stores are not in the offset cache block')
rest = LG.sub('', region).replace(f'\t\t\t_oneHandOffsetCacheNext.GripL = {lg[0]};\n', '').replace(RG, '')
for line in rest.splitlines():          # everything else must be the opaque loads / raw stores this repair replaces
    if not re.fullmatch(r'\t\t\t(?:long \w+ = [^\n]*__Rewind\.Opaque<long>\("__(?:frame\(\)|load8)[^\n]*'
                        r'|_oneHandOffsetCacheNext\.Offset[LR]\.(?:position|rotation)(?:\.[xyz])? = [^\n]*)', line):
        raise SystemExit(f'235: unexpected statement in the offset cache block: {line.strip()[:60]}')
# the two hold poses: the last two `X = new Pose(..)` before the block; the first from _grip0HoldPose, then _grip1HoldPose
g0 = s.rfind('Quaternion.Inverse(_grip0HoldPose.rotation)', 0, m.start())
poses = list(re.finditer(r'(?m)^\t\t\t(\w+) = new Pose\(\w+, \w+\);\n', s[g0:m.start()])) if g0 >= 0 else []
if len(poses) != 2: raise SystemExit(f'235: the two hold poses x{len(poses)}')
between = s[g0 + poses[0].end():g0 + poses[1].start()]
if '_grip1HoldPose.position' not in between or '_grip0HoldPose.position' in between:
    raise SystemExit('235: the second hold pose is not built from _grip1HoldPose')
pose_g0, pose_g1 = poses[0].group(1), poses[1].group(1)
new = f'''			Grip {lg[0]} = (({hand} != Input.XRHand.Left) ? _heldGrip1 : _heldGrip0);
			_oneHandOffsetCacheNext.OffsetL = (({hand} != Input.XRHand.Left) ? {pose_g1} : {pose_g0}); {TAG}: x8 = Left ? sp+0x140 (grip0) : sp+0x120 (grip1), v200609 0x4CB9E74
			_oneHandOffsetCacheNext.GripL = {lg[0]};
{RG.rstrip(chr(10))}
			_oneHandOffsetCacheNext.OffsetR = (({hand} != Input.XRHand.Left) ? {pose_g0} : {pose_g1}); {TAG}: x23 = Left ? sp+0x120 (grip1) : sp+0x140 (grip0), 0x4CB9E7C
'''
s = s[:m.start(2)] + new + s[m.end(2):]
write(P, s)
print('235: FirearmAiming.ApplyAiming two-hand offset cache')
