"""RemoveUnwantedTriangles.RemoveFlatTetrahedrons: the new triangle's edges are linked through the mesh (see port/REPAIRS.md #760).

The machine code (v200609, RemoveFlatTetrahedrons 0x4fcd5d0) calls HalfEdgeData3.AddTriangle on the mesh data
(0x4fcda20), then HalfEdgeData3.TryFindOppositeEdge(edge, set) three times (0x4fcda34, 0x4fcda48, 0x4fcda64) for the
new face's edge, its next edge, and the one after, with the new set of opposite edges. The receiver register is not
set for those calls because the callee (0x4fcea6c) never reads it, and there is no cast or type test before them:
the calls are instance calls on the mesh data. The recovered C# cast the new face to HalfEdgeData3 for the first
call (an InvalidCastException) and made the other two on null, so whenever a flat tetrahedron was found the method
threw after it had deleted the three faces and added the new one, and the new triangle stayed unlinked. The three
calls now go to the method's mesh data parameter. Found by shape: the three TryFindOppositeEdge calls on a cast or
null HalfEdgeData3 inside RemoveFlatTetrahedrons.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 760
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Habrador_Computational_Geometry/RemoveUnwantedTriangles.cs'
if not os.path.exists(path(P)):
    print(f'{N}: RemoveUnwantedTriangles not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private static bool RemoveFlatTetrahedrons\(HalfEdgeData3 (?P<md>\w+), Normalizer3 \w+ = null\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: RemoveFlatTetrahedrons not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'\(\(HalfEdgeData3\)(?:\(object\)\w+|null)\)(?P<rest>\.TryFindOppositeEdge\([^;\n]+\);)(?P<eol>\r?\n)')
ms = [x for x in rx.finditer(s, a, b)]
if len(ms) != 3:
    raise SystemExit(f'{N}: TryFindOppositeEdge on a cast or null receiver x{len(ms)} (expected 3)')
for x in reversed(ms):
    s = s[:x.start()] + m['md'] + x['rest'] + f' {TAG}: called on the mesh data' + x['eol'] + s[x.end():]
write(P, s)
print(f'{N}: RemoveFlatTetrahedrons links the new triangle through the mesh data (3 calls)')
