"""MarchingSquares.GenerateMesh: each square is read from the grid instead of a placeholder (see port/REPAIRS.md #751).

The machine code (v200609, GenerateMesh 0x4ef6110) re-reads the grid's squares array in every inner pass (0x4ef635c),
bounds-checks the outer index against dimension 0 and the inner index against dimension 1 (0x4ef6364..0x4ef637c),
loads that element (0x4ef6380..0x4ef6388), passes it to SmoothSquare when smoothing is on (0x4ef638c, 0x4ef6394), and
then to TriangulateSquare (0x4ef639c). The recovered C# left placeholders for the element read and both arguments,
which throw at run time, so the method threw on the first square of any grid. The element is read with the two loop
indices into a local that both calls take; the method's "not recovered" note goes. Found by shape inside GenerateMesh:
the squares array local of the inner loop, the placeholder read after it, and the two calls that take it.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 751
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Habrador_Computational_Geometry/MarchingSquares.cs'
if not os.path.exists(path(P)):
    print(f'{N}: MarchingSquares not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public static SquareGrid GenerateMesh\(float\[,\] \w+, float \w+, bool \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: GenerateMesh(float[,], float, bool) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
# the two loop indices: the outer one advances by num8 = num5 + 1L-style steps; take them from the loop counters
outer = re.search(r'(?m)^\t+long (\w+) = 0L;\r?\n\t+while \(true\)\r?\n\t+\{\r?\n\t+if \(\w+ >= 1\)\r?\n\t+\{\r?\n\t+long (\w+) = 0L;\r?\n', body)
if not outer:
    raise SystemExit(f'{N}: the two loop counters not found')
ox, iy = outer[1], outer[2]
rx = re.compile(r'(?m)^(?P<sq>(?P<i>\t+)Square\[,\] (?P<arr>\w+) = \w+\.squares;\r?\n)'
                r'(?P=i)long (?P<bits>\w+) = __Rewind\.Opaque<long>\("[^"\n]*"\);(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the placeholder square read x{len(ms)} (expected 1)')
x = ms[0]
ref = f"__Rewind.Reference<Square>({x['bits']})"
seg_end = b
uses = [u for u in re.finditer(re.escape(ref), s[x.end():seg_end])]
if len(uses) != 2:
    raise SystemExit(f'{N}: the placeholder square uses x{len(uses)} (expected 2)')
note = list(re.finditer(r'(?m)^\t+__Rewind\.Note\("[^"\n]*not recovered[^"\n]*"\);\r?\n', body))
if len(note) != 1:
    raise SystemExit(f'{N}: the note x{len(note)} (expected 1)')
loc = 'portSquare751'
tail = s[x.end():]
first_two = 0
def sub(mm):
    return loc
tail2 = re.sub(re.escape(ref), sub, tail, count=2)
# tag the lines that changed
lines = tail2.split(x['eol'])
cnt = 0
for k, ln in enumerate(lines):
    if loc in ln and cnt < 2:
        lines[k] = ln + f' {TAG}: the square read above'
        cnt += 1
tail2 = x['eol'].join(lines)
new = x['sq'] + f"{x['i']}Square {loc} = {x['arr']}[{ox}, {iy}]; {TAG}: squares[outer, inner] (0x4ef6380..0x4ef6388){x['eol']}"
s = s[:x.start()] + new + tail2
s = s[:a + note[0].start()] + s[a + note[0].end():]
write(P, s)
print(f'{N}: MarchingSquares.GenerateMesh reads each square from the grid (1 read, 2 uses)')
