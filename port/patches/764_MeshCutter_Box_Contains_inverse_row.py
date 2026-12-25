"""MeshCutter.Box.Contains: the divisor's m30 and m31 are read from the inverse matrix (see port/REPAIRS.md #764).

The machine code (v200609, Box.Contains 0x4e2aa74) builds the box matrix (get_Matrix into sp+0x70), inverts it
(Internal_Inverse 0x4e2aae8 into sp+0x30), copies the inverse over the box matrix (0x4e2ab00, 0x4e2ab0c), and only
then reads m30 and m31 (0x4e2ab04, 0x4e2ab08 at +0x0c and +0x1c of the copy), so the point is transformed by the
inverse alone. The recovered C# read m30 and m31 of the box matrix before it replaced it with the inverse. For a
finite box both are zero in either matrix, so no difference is expected in play; with a non-finite box the two
could differ. The two reads move after the assignment of the inverse. Found by shape inside Contains: the m30 and
m31 reads just before the matrix is set to the inverse.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 764
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/MeshCutter.cs'
if not os.path.exists(path(P)):
    print(f'{N}: MeshCutter not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
ms = list(re.finditer(r'public bool Contains\(Vector3 \w+\)\s*\{', s))
if len(ms) != 1:
    raise SystemExit(f'{N}: Contains(Vector3) x{len(ms)} (expected 1)')
a, b = ms[0].end() - 1, _block_end(s, ms[0].end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)float (?P<a>\w+) = (?P<mx>\w+)\.m30;\r?\n\t+float (?P<b>\w+) = (?P=mx)\.m31;\r?\n'
                r'(?P<asg>\t+(?P=mx) = (?P<inv>\w+);)(?P<eol>\r?\n)')
hs = list(rx.finditer(s, a, b))
if len(hs) != 1:
    raise SystemExit(f'{N}: the m30/m31 reads before the inverse assignment x{len(hs)} (expected 1)')
h = hs[0]
if not re.search(rf'Matrix4x4 {re.escape(h["inv"])} = {re.escape(h["mx"])}\.inverse;', s[a:h.start()]):
    raise SystemExit(f'{N}: {h["inv"]} is not the inverse of {h["mx"]}')
i, eol, mx = h['i'], h['eol'], h['mx']
new = (h['asg'] + eol
       + f"{i}float {h['a']} = {mx}.m30; {TAG}: read from the inverse{eol}"
       + f"{i}float {h['b']} = {mx}.m31; {TAG}: read from the inverse{eol}")
s = s[:h.start()] + new + s[h.end():]
write(P, s)
print(f'{N}: Box.Contains reads m30 and m31 from the inverse matrix (2 reads moved)')
