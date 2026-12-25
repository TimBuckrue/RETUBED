"""Shapes.Arrow: the arrow head triangle is added to the set (see port/REPAIRS.md #753).

The machine code (v200609, Arrow 0x4fdb1fc) stores the head triangle's three points in a stack copy (0x4fdb344 the
tip, 0x4fdb3b0 and 0x4fdb3b4 the two base corners) and passes it to the set's Add (0x4fdb3b8, the same HashSet<Triangle2>
Add and method item as the foreach's Add at 0x4fdb444), before the shaft's LineSegment call (0x4fdb3ec). The recovered
C# built the triangle and dropped it, so the returned arrow mesh had no head. The Add is put back right after the
triangle's last point, before the shaft. Found by shape inside Arrow: the store of the triangle local's p3.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 753
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Habrador_Computational_Geometry/MeshAlgorithms/Shapes.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Shapes not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public static HashSet<Triangle2> Arrow\(MyVector2 \w+, MyVector2 \w+, float \w+, float \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: Arrow(MyVector2, MyVector2, float, float) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
hs = re.search(r'HashSet<Triangle2> (\w+) = new HashSet<Triangle2>\(\);', s[a:b])
if not hs:
    raise SystemExit(f'{N}: the set local in Arrow not found')
rx = re.compile(r'(?m)^(?P<i>\t+)(?P<t>\w+)\.p3 = new MyVector2\([^;\n]+\);(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the triangle p3 store x{len(ms)} (expected 1)')
x = ms[0]
if re.search(r'\b' + hs[1] + r'\.Add\(' + x['t'] + r'\)', s[a:b]):
    raise SystemExit(f'{N}: the triangle is already added')
line = f"{x['i']}{hs[1]}.Add({x['t']}); {TAG}: the head triangle (0x4fdb3b8), before the shaft{x['eol']}"
s = s[:x.end()] + line + s[x.end():]
write(P, s)
print(f'{N}: Shapes.Arrow adds the head triangle (1 site)')
