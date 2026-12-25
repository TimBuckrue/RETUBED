"""HalfEdgeHelpMethods: the vertex reads that throw first come back (see port/REPAIRS.md #750).

FlipTriangleEdge (v200609, 0x4fd33cc) null-checks the flipped edge's vertex (0x4fd33fc load, 0x4fd3404 check) and its
previous edge's vertex (0x4fd3428, 0x4fd3430) at the start, before the first heap store (0x4fd3484); the values are
kept and written through only at the end. The original reads through both vertices at the start (their positions,
whose loads were dropped while the null checks stayed). The recovered C# first touched them in the last two stores,
so a null vertex let the whole flip rewire edges, vertices, and faces and then throw, leaving the mesh half flipped,
where the Quest throws before changing anything.
SplitTriangleFaceAtPoint (0x4fd36c8), inner loop: the other edge's vertex is null-checked (0x4fd38d0, 0x4fd38d4)
before the first position test (0x4fd38e8..0x4fd3914); its position is loaded only for the second test (0x4fd3918).
The recovered C# touched it only inside the first test, so a null vertex with a failing first test went on where the
Quest throws.
Each vertex's position is read (and discarded) where the machine code checks it: right after the vertex local is
taken. Found by shape: in FlipTriangleEdge, the vertex locals of the flipped edge and of its previous edge; in
SplitTriangleFaceAtPoint, the vertex local of the inner loop's edge.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 750
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Habrador_Computational_Geometry/HalfEdgeHelpMethods.cs'
if not os.path.exists(path(P)):
    print(f'{N}: HalfEdgeHelpMethods not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)


def method(sig):
    m = re.search(sig, s)
    if not m:
        raise SystemExit(f'{N}: {sig} not found')
    return m, m.end() - 1, _block_end(s, m.end() - 1)


def after(a, b, rx, what, note):
    global s
    ms = list(re.finditer(rx, s[a:b], re.M))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {what} x{len(ms)} (expected 1)')
    x = ms[0]
    line = f"{x['i']}_ = {x['v']}.position; {TAG}: {note}{x['eol']}"
    s = s[:a + x.end()] + line + s[a + x.end():]


FLIP = r'public static void FlipTriangleEdge\(HalfEdge2 (?P<e>\w+)\)\s*\{'
m, a, b = method(FLIP)
e = m['e']
pv = re.search(r'(?m)^\t+HalfEdge2 (\w+) = ' + e + r'\.prevEdge;', s[a:b])
if not pv:
    raise SystemExit(f'{N}: the previous edge local in FlipTriangleEdge not found')
after(a, b, r'^(?P<i>\t+)HalfEdgeVertex2 (?P<v>\w+) = ' + pv[1] + r'\.v;(?P<eol>\r?\n)', 'the previous edge vertex local', 'null check 0x4fd3430, before any store')
m, a, b = method(FLIP)
after(a, b, r'^(?P<i>\t+)HalfEdgeVertex2 (?P<v>\w+) = ' + e + r'\.v;(?P<eol>\r?\n)', 'the flipped edge vertex local', 'null check 0x4fd3404, before any store')
m, a, b = method(r'public static void SplitTriangleFaceAtPoint\(HalfEdgeFace2 \w+, MyVector2 \w+, HalfEdgeData2 \w+\)\s*\{')
fe = re.search(r'foreach \(HalfEdge2 (\w+) in \w+\)', s[a:b])
if not fe:
    raise SystemExit(f'{N}: the inner foreach in SplitTriangleFaceAtPoint not found')
after(a, b, r'^(?P<i>\t+)HalfEdgeVertex2 (?P<v>\w+) = ' + fe[1] + r'\.v;(?P<eol>\r?\n)', 'the inner edge vertex local', 'null check 0x4fd38d4, before the first position test')
write(P, s)
print(f'{N}: HalfEdgeHelpMethods reads the three vertices where the machine code checks them (3 sites)')
