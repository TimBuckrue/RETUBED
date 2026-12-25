"""KinematicCharacterMotor.UpdatePhase1: a NaN in the z of either velocity resets it, like x and y (see port/REPAIRS.md #763).

The machine code (v200609, UpdatePhase1 0x4fe1028) tests each component of BaseVelocity (+0x1f8..+0x200) and of
_attachedRigidbodyVelocity (+0x1a4..+0x1ac) for NaN on the float's bits: x and y with the absolute bits above
0x7f800000 (b.hi at 0x4fe10f4, 0x4fe1104, 0x4fe1168, 0x4fe1178), z with the absolute bits at or above 0x7f800001
(b.lo past the reset at 0x4fe111c and 0x4fe1190); any NaN stores Vector3.zero into that velocity. The recovered C#
wrote the z test as a compare with the NaN constant, which is never true, so a NaN only in z was kept and moved the
character on PC. The z test becomes float.IsNaN on that component (both velocities). Found by shape inside
UpdatePhase1: the two compares of a z component's absolute value with 0f / 0f.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 763
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/KinematicCharacterController/KinematicCharacterMotor.cs'
if not os.path.exists(path(P)):
    print(f'{N}: KinematicCharacterMotor not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public void UpdatePhase1\(float \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: UpdatePhase1 not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'Math\.Abs\((?P<v>(?:BaseVelocity|_attachedRigidbodyVelocity)\.z)\) >= 0f / 0f\)(?P<rest>[^\n]*?)(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 2 or {x['v'] for x in ms} != {'BaseVelocity.z', '_attachedRigidbodyVelocity.z'}:
    raise SystemExit(f'{N}: the z compares with NaN x{len(ms)} (expected 2, one per velocity)')
for x in reversed(ms):
    s = s[:x.start()] + f"float.IsNaN({x['v']}))" + x['rest'] + f' {TAG}: z is NaN' + x['eol'] + s[x.end():]
write(P, s)
print(f'{N}: UpdatePhase1 resets a velocity whose z is NaN (2 tests)')
