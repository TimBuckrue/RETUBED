"""HalfEdgeFace3.GetEdges: the next edge is read before the safety counter test (see port/REPAIRS.md #749).

The machine code (v200609, GetEdges 0x4fd30bc) null-checks the current edge for its next edge read (0x4fd31c8, to the
NullReferenceException thrower) right after adding it to the list and before the safety counter test (0x4fd31cc
subs, 0x4fd31d0 b.eq to the warning); only the load itself was sunk below the test (0x4fd31d4). A throwing check cannot
be moved above a branch onto a path that had none, so the original reads the next edge before the counter test. The
recovered C# tested the counter first, so a null edge on the last allowed step logged the warning and returned null
where the Quest throws. The next edge read moves before the counter test. Found by shape inside GetEdges: the counter
test that breaks out of the loop, followed by the next edge read.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 749
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Habrador_Computational_Geometry/HalfEdgeFace3.cs'
if not os.path.exists(path(P)):
    print(f'{N}: HalfEdgeFace3 not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public List<HalfEdge3> GetEdges\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: GetEdges() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<test>(?P<i>\t+)if \(\w+ == 1\)(?P<eol>\r?\n)(?P=i)\{\r?\n(?P=i)\tbreak;\r?\n(?P=i)\}\r?\n)'
                r'(?P<st>(?P=i)HalfEdge3 (?P<n>\w+) = (?P<c>\w+)\.nextEdge;\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the counter test before the next edge read x{len(ms)} (expected 1)')
x = ms[0]
line = f"{x['i']}HalfEdge3 {x['n']} = {x['c']}.nextEdge; {TAG}: read before the counter test (null check 0x4fd31c8){x['eol']}"
s = s[:x.start()] + line + x['test'] + s[x.end():]
write(P, s)
print(f'{N}: HalfEdgeFace3.GetEdges reads the next edge before the counter test (1 site)')
