"""RoomProfile.Entrance: GetCoordOutsideEntrance's sum, and one vertex array per corner in CalculateHoleTriangles (see port/REPAIRS.md #695).

1. GetCoordOutsideEntrance (v200609, 0x5001d4c) loads the entrance's position (0x5001d50, +0x20), calls
   get_DirectionVec, and adds the two vectors component by component (0x5001d5c the x words, 0x5001d58..0x5001d64 the
   y words, 0x5001d68 packs them). The recovered C# still had two unrecovered placeholders that throw at run time (and
   it took y from the x sum). It now returns the component-wise sum. No caller in the game reaches it.
2. CalculateHoleTriangles (0x50004a4) calls Mesh.vertices once per triangle corner (0x5000818, 0x5000854,
   0x5000894) and reads the whole Vector3 from each array (0x500084c/0x5000850 and the like). The recovered C# called
   it once per component, nine times per triangle; the values are the same (each call returns a fresh copy), but the
   C# copied the vertex array three times as often. Each corner is now read once into a local, in the same order.

Found by shape: GetCoordOutsideEntrance's body (its two locals and the return with the placeholders), and inside
CalculateHoleTriangles the run of component reads from sharedMesh.vertices indexed by the triangle list.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 695
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/PCG/RoomProfile.cs'
if not os.path.exists(path(P)):
    print(f'{N}: RoomProfile not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)

# 1. GetCoordOutsideEntrance
m = re.search(r'public Vector2Int GetCoordOutsideEntrance\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: GetCoordOutsideEntrance not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
rx = re.compile(r'(?s)\{(?P<eol>\r?\n)(?P<i>\t+)__Rewind\.Note\([^\n]*\);\r?\n'
                r'(?P=i)Vector2Int (?P<p>\w+) = position;\r?\n'
                r'(?P=i)Vector2Int (?P<d>\w+) = DirectionVec;\r?\n'
                r'(?P=i)return new Vector2Int\([^\n]*__Rewind\.Opaque[^\n]*\);\r?\n(?P<close>\t+\})$')
g = rx.match(body)
if not g:
    raise SystemExit(f'{N}: GetCoordOutsideEntrance does not have the expected shape')
i, eol, pv, dv = g['i'], g['eol'], g['p'], g['d']
new = ('{' + eol
       + f'{i}Vector2Int {pv} = position;{eol}'
       + f'{i}Vector2Int {dv} = DirectionVec;{eol}'
       + f'{i}return new Vector2Int({dv}.x + {pv}.x, {dv}.y + {pv}.y); {TAG}: position plus DirectionVec, component by component{eol}'
       + g['close'])
s = s[:a] + new + s[b:]

# 2. CalculateHoleTriangles
m = re.search(r'public int\[\]\[\] CalculateHoleTriangles\(MeshFilter \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: CalculateHoleTriangles not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
comp = r'(?P=mesh)\.vertices\[(?P=tri)\[(?P=k)%s\]\]\.%s'
rx = re.compile(
    r'(?m)^(?P<i>\t+)float (?P<x0>\w+) = (?P<mesh>\w+)\.vertices\[(?P<tri>\w+)\[(?P<k>\w+)\]\]\.x;(?P<eol>\r?\n)'
    r'(?P=i)float (?P<y0>\w+) = ' + comp % ('', 'y') + r';\r?\n'
    r'(?P=i)float (?P<z0>\w+) = ' + comp % ('', 'z') + r';\r?\n'
    r'(?P=i)float (?P<x1>\w+) = ' + comp % (r' \+ 1', 'x') + r';\r?\n'
    r'(?P=i)float (?P<y1>\w+) = ' + comp % (r' \+ 1', 'y') + r';\r?\n'
    r'(?P=i)float (?P<z1>\w+) = ' + comp % (r' \+ 1', 'z') + r';\r?\n'
    r'(?P=i)float (?P<x2>\w+) = ' + comp % (r' \+ 2', 'x') + r';\r?\n'
    r'(?P=i)float (?P<y2>\w+) = ' + comp % (r' \+ 2', 'y') + r';\r?\n')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the per-component vertex reads x{len(ms)} (expected 1)')
g = ms[0]
zr = re.compile(r'(?P<pre>[^\n]*)' + re.escape(g['mesh']) + r'\.vertices\[' + re.escape(g['tri']) + r'\[' + re.escape(g['k']) + r' \+ 2\]\]\.z(?P<post>[^\n]*?)(?P<eol>\r?\n)')
zs = list(zr.finditer(s, g.end(), b))
if not zs or s.count('\n', g.end(), zs[0].start()) > 3:
    raise SystemExit(f'{N}: the third corner\'s z read is not just after the reads')
z = zs[0]
i, eol, mesh, tri, k = g['i'], g['eol'], g['mesh'], g['tri'], g['k']
v = [f'portCorner{N}_{j}' for j in range(3)]
new = (f'{i}Vector3 {v[0]} = {mesh}.vertices[{tri}[{k}]]; {TAG}: one vertex array per corner{eol}'
       f"{i}float {g['x0']} = {v[0]}.x; {TAG}{eol}"
       f"{i}float {g['y0']} = {v[0]}.y; {TAG}{eol}"
       f"{i}float {g['z0']} = {v[0]}.z; {TAG}{eol}"
       f'{i}Vector3 {v[1]} = {mesh}.vertices[{tri}[{k} + 1]]; {TAG}: one vertex array per corner{eol}'
       f"{i}float {g['x1']} = {v[1]}.x; {TAG}{eol}"
       f"{i}float {g['y1']} = {v[1]}.y; {TAG}{eol}"
       f"{i}float {g['z1']} = {v[1]}.z; {TAG}{eol}"
       f'{i}Vector3 {v[2]} = {mesh}.vertices[{tri}[{k} + 2]]; {TAG}: one vertex array per corner{eol}'
       f"{i}float {g['x2']} = {v[2]}.x; {TAG}{eol}"
       f"{i}float {g['y2']} = {v[2]}.y; {TAG}{eol}")
mid = s[g.end():z.start()]
zline = f"{z['pre']}{v[2]}.z{z['post']} {TAG}: the third corner's z from its local{z['eol']}"
s = s[:g.start()] + new + mid + zline + s[z.end():]
write(P, s)
print(f'{N}: RoomProfile.Entrance: GetCoordOutsideEntrance returns the sum, CalculateHoleTriangles reads each corner once (2 sites)')
