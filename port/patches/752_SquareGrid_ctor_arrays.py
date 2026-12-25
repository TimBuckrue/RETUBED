"""SquareGrid(float[,], float): the control node and square grids are built instead of placeholders (see
port/REPAIRS.md #752).

The machine code (v200609, constructor 0x4fd9bf0), after the base constructor:
- reads the map's two lengths and allocates the control node grid with them (0x4fd9c9c..0x4fd9ccc, GenArrayNew of
  the two-dimensional ControlNode array class);
- for each x below length 0 and y below length 1: the x position half a square plus (x times the square size minus
  length 0 times the square size times one half) (0x4fd9d34..0x4fd9d44), the y position likewise with length 1
  (0x4fd9d68..0x4fd9d94), the map value at [x, y] (0x4fd9d48..0x4fd9d88), the active flag "value >= 1 - Mathf.Epsilon"
  (0x4fd9d84, 0x4fd9d90 fcmp, cset ge), a new ControlNode(position, flag, square size, value) (0x4fd9db8) stored at
  [x, y] (0x4fd9dec);
- allocates the square grid with lengths length 0 - 1 and length 1 - 1 into the squares field (0x4fd9e0c..0x4fd9e44);
- for each x below length 0 - 1 and y below length 1 - 1: reads the squares field (0x4fd9edc), then a new Square of
  the control nodes at [x, y + 1], [x + 1, y + 1], [x + 1, y], and [x, y] (0x4fd9ecc..0x4fd9f04) stored at [x, y]
  (0x4fd9f38).
The recovered C# kept placeholders for both allocations, the map read, the stores, and the control node reads, which
throw at run time, so the constructor threw at once. The constructor's body is written out as above (our own loops;
the arithmetic, its order, the compare, and the argument order are the machine code's). Found by shape: the
constructor SquareGrid(float[,], float) whose body holds the GenArrayNew placeholder.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 752
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Habrador_Computational_Geometry/Marching_Squares/SquareGrid.cs'
if not os.path.exists(path(P)):
    print(f'{N}: SquareGrid not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
eol = '\r\n' if '\r\n' in s else '\n'
m = re.search(r'(?m)^(?P<i>\t+)public SquareGrid\(float\[,\] (?P<map>\w+), float (?P<sq>\w+)\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: SquareGrid(float[,], float) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
if s[a:b].count('__GenArrayNew') != 2 or 'squares = __Rewind.Reference<Square[,]>' not in s[a:b]:
    raise SystemExit(f'{N}: the constructor does not have the expected placeholders')
i = m['i']
mp, sq = m['map'], m['sq']
d1, d2, d3, d4 = (i + '\t' * k for k in (1, 2, 3, 4))
T = f' {TAG}'
L = [
    f'{d1}int length = {mp}.GetLength(0);{T}: the constructor written out from 0x4fd9bf0',
    f'{d1}int length2 = {mp}.GetLength(1);{T}',
    f'{d1}ControlNode[,] controlNodes = new ControlNode[length, length2];{T}: 0x4fd9ccc',
    f'{d1}float half = {sq} * 0.5f;{T}',
    f'{d1}float offsetX = (float)length * {sq} * 0.5f;{T}',
    f'{d1}float offsetY = (float)length2 * {sq} * 0.5f;{T}',
    f'{d1}for (int x = 0; x < length; x++){T}',
    f'{d1}{{{T}',
    f'{d2}float posX = half + ((float)x * {sq} - offsetX);{T}',
    f'{d2}for (int y = 0; y < length2; y++){T}',
    f'{d2}{{{T}',
    f'{d3}float value = {mp}[x, y];{T}: 0x4fd9d88',
    f'{d3}MyVector2 pos = new MyVector2(posX, half + ((float)y * {sq} - offsetY));{T}',
    f'{d3}controlNodes[x, y] = new ControlNode(pos, 1f - Mathf.Epsilon <= value, {sq}, value);{T}: 0x4fd9d90 cset ge, 0x4fd9dec store',
    f'{d2}}}{T}',
    f'{d1}}}{T}',
    f'{d1}squares = new Square[length - 1, length2 - 1];{T}: 0x4fd9e38, stored at 0x4fd9e44',
    f'{d1}for (int x = 0; x < length - 1; x++){T}',
    f'{d1}{{{T}',
    f'{d2}for (int y = 0; y < length2 - 1; y++){T}',
    f'{d2}{{{T}',
    f'{d3}squares[x, y] = new Square(controlNodes[x, y + 1], controlNodes[x + 1, y + 1], controlNodes[x + 1, y], controlNodes[x, y]);{T}: 0x4fd9f04, 0x4fd9f38',
    f'{d2}}}{T}',
    f'{d1}}}{T}',
]
new = '{' + eol + eol.join(L) + eol + i + '}'
s = s[:a] + new + s[b:]
write(P, s)
print(f'{N}: SquareGrid builds its control node and square grids (1 constructor)')
