"""QuickHull3D.setPoints: each vertex's index is stored after its point is set (see port/REPAIRS.md #829).

setPoints(double[], int) (v200609, 0x91cb7fc): per point the machine code checks the buffer's vertex, then coords
(null, and the bounds of the three coordinates 3i, 3i+1, 3i+2 in that order, 0x91cb834..0x91cb858), then the vertex's
point (0x91cb860), and only then stores the vertex index (0x91cb870) and the three coordinates. setPoints(Point3d[],
int) (0x91cbd8c) checks pnts and its bounds, the vertex's point (0x91cbdd8), and the source point (0x91cbde0) before the
index store (0x91cbde8). A store cannot be moved past the throwing checks, so the index is set after the point copy:
the vertex point's set call with the coordinates (or the source point) as arguments, then the index. The recovered C#
stores the index first, so a short or null coordinate array, or a null point, left that vertex's index set before the
exception (authoring code the game does not call). Each loop now sets the point through the vertex point's set
overload, then the index. Found by shape: inside each overload, the index store followed by the coordinate copy
through locals (exactly one each).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 829
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'TechniePhysicsCreator/Technie/PhysicsCreator/QHull/QuickHull3D.cs'
if not os.path.exists(path(P)):
    print(f'{N}: QuickHull3D not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)


def body(sig):
    m = re.search(sig, s)
    if not m:
        raise SystemExit(f'{N}: {sig[:50]} not found')
    return m, m.end() - 1, _block_end(s, m.end() - 1)


# setPoints(double[], int)
m, a, b = body(r'protected void setPoints\(double\[\] (?P<c>\w+), int \w+\)\s*\{')
c = m['c']
rx = re.compile(r'(?m)^(?P<i>\t+)(?P<v>\w+)\.index = \(int\)(?P<n>\w+);\r?\n'
                r'(?P<keep>\t+long \w+ = (?P=n) \+ 1L;\r?\n\t+int \w+ = (?P<k>\w+) \+ 3;\r?\n)'
                r'\t+double (?P<y>\w+) = ' + c + r'\[(?P=k) \+ -1\];\r?\n'
                r'\t+double (?P<z>\w+) = ' + c + r'\[(?P=k)\];\r?\n'
                r'\t+(?P<p>\w+)\.x = ' + c + r'\[(?P=k) \+ -2\];\r?\n'
                r'\t+(?P=p)\.y = (?P=y);\r?\n'
                r'\t+(?P=p)\.z = (?P=z);(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the index store and coordinate copy in setPoints(double[], int) x{len(ms)} (expected 1)')
x = ms[0]
i, e, k = x['i'], x['eol'], x['k']
new = (f"{i}{x['p']}.set({c}[{k} + -2], {c}[{k} + -1], {c}[{k}]); {TAG}: the point first{e}"
       f"{i}{x['v']}.index = (int){x['n']}; {TAG}: then the index{e}" + x['keep'])
s = s[:x.start()] + new + s[x.end():]

# setPoints(Point3d[], int)
m, a, b = body(r'protected void setPoints\(Point3d\[\] (?P<c>\w+), int \w+\)\s*\{')
c = m['c']
rx = re.compile(r'(?m)^(?P<i>\t+)Point3d (?P<q>\w+) = ' + c + r'\[(?P<n>\w+)\];\r?\n'
                r'\t+(?P<v>\w+)\.index = \(int\)(?P=n);\r?\n'
                r'(?P<keep>\t+long \w+ = (?P=n) \+ 1L;\r?\n)'
                r'\t+double (?P<x>\w+) = (?P=q)\.x;\r?\n'
                r'\t+double (?P<y>\w+) = (?P=q)\.y;\r?\n'
                r'\t+(?P<p>\w+)\.x = (?P=x);\r?\n'
                r'\t+(?P=p)\.y = (?P=y);\r?\n'
                r'\t+(?P=p)\.z = (?P=q)\.z;(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the index store and point copy in setPoints(Point3d[], int) x{len(ms)} (expected 1)')
x = ms[0]
i, e = x['i'], x['eol']
new = (f"{i}{x['p']}.set({c}[{x['n']}]); {TAG}: the point first{e}"
       f"{i}{x['v']}.index = (int){x['n']}; {TAG}: then the index{e}" + x['keep'])
s = s[:x.start()] + new + s[x.end():]
write(P, s)
print(f'{N}: QuickHull3D.setPoints stores the index after the point (2 overloads)')
