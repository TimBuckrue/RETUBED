"""BezierQuadratic.GetSecondDerivativeVec(float): passes its own t instead of a placeholder (see port/REPAIRS.md #745).

The machine code (v200609, 0x4efde50) loads posA, posB, and handlePos from the curve (0x4efde58..0x4efde70) and calls
the static GetSecondDerivativeVec (0x4efde74), returning its result. The t argument's stack slot is never written,
because the static overload (0x4efddac..0x4efde4c) never reads it: the original passes t through. The recovered C#
passed a placeholder there, which throws at run time, so every call of the override (the Frenet frame code reaches it
through the curve base class) threw instead of returning the second derivative. The placeholder becomes t, and the
method's "not recovered" note goes. Found by shape: the override GetSecondDerivativeVec(float) whose call of the
static overload ends in the placeholder argument.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 745
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Habrador_Computational_Geometry/BezierQuadratic.cs'
if not os.path.exists(path(P)):
    print(f'{N}: BezierQuadratic not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public override MyVector3 GetSecondDerivativeVec\(float (?P<t>\w+)\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: the GetSecondDerivativeVec(float) override not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
note = list(re.finditer(r'(?m)^\t+__Rewind\.Note\("[^"\n]*not recovered[^"\n]*"\);\r?\n', s[a:b]))
rx = re.compile(r'(?m)^(?P<i>\t+)return GetSecondDerivativeVec\((?P<args>\w+, \w+, \w+), BitConverter\.Int32BitsToSingle\(\(int\)__Rewind\.Opaque<long>\("[^"\n]*"\)\)\);(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1 or len(note) != 1:
    raise SystemExit(f'{N}: the placeholder call x{len(ms)} / the note x{len(note)} (expected 1 each)')
x = ms[0]
new = f"{x['i']}return GetSecondDerivativeVec({x['args']}, {m['t']}); {TAG}: t passed through (the static overload never reads it){x['eol']}"
s = s[:x.start()] + new + s[x.end():]
s = s[:a + note[0].start()] + s[a + note[0].end():]
write(P, s)
print(f'{N}: BezierQuadratic.GetSecondDerivativeVec passes t (1 site)')
