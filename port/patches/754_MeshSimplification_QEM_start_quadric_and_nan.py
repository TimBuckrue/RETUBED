"""MeshSimplification_QEM: the start vertex's quadric reaches each edge, and a NaN z skips the triangle (see
port/REPAIRS.md #754).

Simplify (v200609, 0x4eeede4): for each half-edge the machine code looks up the quadric of the edge's start vertex
(prevEdge.v.position, 0x4eef2c8..0x4eef300, Dictionary get_Item) and of its end vertex (0x4eef334), and passes the
first as the second QEM_Edge constructor argument and the second as the third (0x4eef384..0x4eef394). The recovered C#
discarded the first lookup and passed a zero matrix (a local that was never assigned), so every initial edge cost and
merge position ignored the start vertex and the simplification contracted other edges to other places. The lookup now
goes into that local before the constructor.
CalculateQMatrix (0x4f043cc): after the triangle normal (0x4f045a8) the machine code takes the warning path when the
bits of |x| or |y| are above infinity (0x4f045b4, 0x4f045c8) or the bits of |z| are not below 0x7f800001 (0x4f045d4,
0x4f045d8): a NaN in any component. The C# tested x and y that way but compared |z| with NaN, which is always false,
so a normal with only z NaN put a NaN plane matrix into the quadric instead of logging and adding zero. The z test
takes the same form as the x and y tests.
Found by shape: in Simplify, the discarded dictionary lookup of a vertex position and the QEM_Edge constructor after
it; in CalculateQMatrix, the compare of the normal's |z| with zero divided by zero.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 754
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Habrador_Computational_Geometry/MeshSimplification_QEM.cs'
if not os.path.exists(path(P)):
    print(f'{N}: MeshSimplification_QEM not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public static HalfEdgeData3 Simplify\(HalfEdgeData3 \w+, int \w+, float \w+, bool \w+ = false, Normalizer3 \w+ = null\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: Simplify(...) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)_ = (?P<d>\w+)\[(?P<v>\w+)\.position\];(?P<eol>\r?\n)'
                r'(?P<mid>(?:(?P=i)[^\n]*\r?\n){0,2}?)'
                r'(?P=i)QEM_Edge \w+ = new QEM_Edge\(\w+, (?P<q>\w+), \w+\);\r?\n')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the discarded lookup before QEM_Edge x{len(ms)} (expected 1)')
x = ms[0]
if not re.search(r'(?m)^\t+Matrix4x4 ' + x['q'] + r' = default;', s[a:b]):
    raise SystemExit(f'{N}: the constructor\'s second argument is not the never-set default local')
line = f"{x['i']}{x['q']} = {x['d']}[{x['v']}.position]; {TAG}: the start vertex's quadric (0x4eef300), the second constructor argument{x['eol']}"
s = s[:x.start()] + line + s[x.end('eol'):]
m = re.search(r'(?:private|public|internal) static Matrix4x4 CalculateQMatrix\(', s)
if not m:
    raise SystemExit(f'{N}: CalculateQMatrix not found')
ob = s.index('{', m.end())
a, b = ob, _block_end(s, ob)
rx = re.compile(r'(?m)^(?P<pre>\t+if \(!\(1f / 0f >= Math\.Abs\((?P<n>\w+)\.x\)\) \|\| !\(1f / 0f >= Math\.Abs\((?P=n)\.y\)\) \|\| )Math\.Abs\((?P=n)\.z\) >= 0f / 0f\)(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the normal NaN test x{len(ms)} (expected 1)')
x = ms[0]
line = f"{x['pre']}!(1f / 0f >= Math.Abs({x['n']}.z))) {TAG}: NaN in z too (0x4f045d4){x['eol']}"
s = s[:x.start()] + line + s[x.end():]
write(P, s)
print(f'{N}: MeshSimplification_QEM passes the start quadric and tests z for NaN (2 sites)')
