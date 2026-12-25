"""SosigVerticalSlice.Update: the hand's blend into the aim rotation is a Lerp, not a Slerp (see port/REPAIRS.md #720).

The machine code (v200609, Update 0x4def54c), in the branch where aimLerp is neither 0 nor 1 (0x4defc7c..0x4defcf4),
multiplies the hand parent's rotation by the hand pose's rotation (0x4defca4), takes LookRotation of aimDir
(0x4defcc4), passes aimLerp as the blend factor, and calls 0x4caecb4: a copy of Quaternion.Lerp whose body calls
Quaternion::Internal_Lerp (0x9a391e4, the callee of the named Quaternion.Lerp at 0x9a392f0). Quaternion.Slerp
(0x9a392b8) calls Internal_Slerp instead, which only the hand pose blend earlier in the method uses. Repair 069 could
not name the native and inferred Slerp, so while the vertical slice sosig blends into or out of aiming its hand (and
the gun on it) turned along the spherical path instead of the Quest's normalized linear one; the end points (0 and 1)
were the same. The call becomes Quaternion.Lerp. Found by shape inside Update: the one Slerp from a local rotation to
LookRotation(aimDir) by a local factor.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 720
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/SosigVerticalSlice.cs'
if not os.path.exists(path(P)):
    print(f'{N}: SosigVerticalSlice not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'(?:private|protected|public) (?:override )?void Update\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: SosigVerticalSlice.Update not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)(?P<pre>Quaternion \w+ = Quaternion\.)Slerp(?P<args>\(\w+, Quaternion\.LookRotation\(aimDir\), \w+\);)[ \t]*$')
ms = [x for x in rx.finditer(s, a, b)]
if len(ms) != 1:
    raise SystemExit(f'{N}: the aim blend Slerp x{len(ms)} (expected 1)')
g = ms[0]
new = f"{g['i']}{g['pre']}Lerp{g['args']} {TAG}: the native at 0x4caecb4 is Quaternion.Lerp (Internal_Lerp)"
s = s[:g.start()] + new + s[g.end():]
write(P, s)
print(f'{N}: SosigVerticalSlice.Update blends the aiming hand with Quaternion.Lerp (1 site)')
