"""EarClippingHoleMethods.FindReflectVertices: the vertex index advances on both paths (see port/REPAIRS.md #748).

The machine code (v200609, FindReflectVertices 0x4ef482c) adds one to the hull vertex index both when the vertex lies
left of the hole's rightmost vertex (0x4ef491c) and when it does not (0x4ef494c, the same register then gives the next
vertex's ClampListIndex at 0x4ef4960), before the loop test (0x4ef49f4..0x4ef49fc). The recovered C# advanced only in
the first case, so a hull vertex at or right of the hole's rightmost x made the loop repeat it forever, adding a
reflex vertex to the list on every pass. The next index is computed before the x test and the assignment inside the
first branch goes. Found by shape inside FindReflectVertices: the x test against the hole's rightmost vertex whose
block is only the next-index assignment.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 748
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Habrador_Computational_Geometry/EarClippingHoleMethods.cs'
if not os.path.exists(path(P)):
    print(f'{N}: EarClippingHoleMethods not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private static List<MyVector2> FindReflectVertices\(EarClippingPolygon \w+, EarClippingPolygon (?P<h>\w+)\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: FindReflectVertices(EarClippingPolygon, EarClippingPolygon) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)if \(\w+\.x < ' + m['h'] + r'\.maxX_Vert\.x\)(?P<eol>\r?\n)(?P=i)\{\r?\n'
                r'(?P<st>(?P=i)\t(?P<n>\w+) = (?P<cur>\w+) \+ 1;\r?\n)(?P=i)\}\r?\n')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the x test with the next-index assignment x{len(ms)} (expected 1)')
x = ms[0]
i, eol = x['i'], x['eol']
line = f"{i}{x['n']} = {x['cur']} + 1; {TAG}: the index advances on both paths (0x4ef491c, 0x4ef494c){eol}"
# the branch keeps an empty block, so the else branch below stays as it is
s = s[:x.start()] + line + s[x.start():x.start('st')] + s[x.end('st'):]
write(P, s)
print(f'{N}: EarClippingHoleMethods.FindReflectVertices advances the index on both paths (1 site)')
