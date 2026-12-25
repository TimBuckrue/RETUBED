"""ConstrainedDelaunaySloan.AddConstraints: the triangulation's edges are read before the constraint count test (see
port/REPAIRS.md #746).

The machine code (v200609, AddConstraints 0x4ef0cb0) null-checks the triangulation (0x4ef0d04, to the
NullReferenceException thrower) right after the constraints null test and before the count test (0x4ef0d08..0x4ef0d10);
only the load of its edges set was sunk below that test (0x4ef0d18). A throwing check cannot be moved above a branch
onto a path that had none, so the original reads the edges as soon as the constraints are not null. The recovered C#
read them only inside the count >= 1 block, so an empty constraint list with a null triangulation returned (or went
on to remove triangles) where the Quest throws. The edges read moves before the count test. Found by shape inside
AddConstraints: the edges local declared as the first statement of the count >= 1 block.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 746
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Habrador_Computational_Geometry/ConstrainedDelaunaySloan.cs'
if not os.path.exists(path(P)):
    print(f'{N}: ConstrainedDelaunaySloan not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private static HalfEdgeData2 AddConstraints\(HalfEdgeData2 (?P<t>\w+), List<MyVector2> (?P<c>\w+), bool \w+, Stopwatch \w+ = null\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: AddConstraints(HalfEdgeData2, List<MyVector2>, bool, Stopwatch) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)if \(' + m['c'] + r'\.Count >= 1\)(?P<eol>\r?\n)(?P=i)\{\r?\n'
                r'(?P<st>(?P=i)\tHashSet<HalfEdge2> (?P<e>\w+) = ' + m['t'] + r'\.edges;\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the edges read inside the count test x{len(ms)} (expected 1)')
x = ms[0]
line = f"{x['i']}HashSet<HalfEdge2> {x['e']} = {m['t']}.edges; {TAG}: read before the count test (null check 0x4ef0d04){x['eol']}"
s = s[:x.start()] + line + s[x.start():x.start('st')] + s[x.end('st'):]
write(P, s)
print(f'{N}: ConstrainedDelaunaySloan.AddConstraints reads the edges before the count test (1 site)')
