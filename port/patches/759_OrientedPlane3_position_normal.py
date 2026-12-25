"""OrientedPlane3: Position and Normal return the plane transform's position and up vector (see port/REPAIRS.md #759).

The machine code (v200609) of get_Position 0x4fd5018 and get_Normal 0x4fd5030 loads planeTrans (+0x10), checks it
against null by reference (cbz to the NullReferenceException thrower), and tail-calls Transform.get_position
(0x4fd5024) or Transform.get_up (0x4fd503c); the Vector3 in s0..s2 is returned as the MyVector3. The recovered C#
could not rebuild a MyVector3 from a Vector3 and left a placeholder in each getter, so both threw, and Plane3, which
reads both, threw too (its only user is the mesh cut with a plane in the geometry library). Each placeholder becomes
the transform's vector copied component by component into a new MyVector3; the "not recovered" notes go. Found by
shape: the two getters by name, each holding exactly one placeholder that reads planeTrans.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 759
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Habrador_Computational_Geometry/OrientedPlane3.cs'
if not os.path.exists(path(P)):
    print(f'{N}: OrientedPlane3 not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
eol = '\r\n' if '\r\n' in s else '\n'
OPQ = '__Rewind.Opaque<MyVector3>('
WHAT = {'Position': 'position', 'Normal': 'up'}
gs = list(re.finditer(r'public MyVector3 (?P<n>Position|Normal)\s*\{\s*get\s*\{', s))
if len(gs) != 2:
    raise SystemExit(f'{N}: Position/Normal getters x{len(gs)} (expected 2)')
for g in sorted(gs, key=lambda m: -m.start()):
    a = g.end() - 1
    b = _block_end(s, a)
    inner = s[a + 1:b - 1]
    if inner.count(OPQ) != 1 or 'planeTrans' not in inner:
        raise SystemExit(f'{N}: the {g["n"]} getter does not hold one placeholder on planeTrans')
    ind = re.search(r'(?m)^(\t*)get\s*\{', s[g.start():a + 1]).group(1) + '\t'
    close = s[:b - 1].rsplit('\n', 1)[-1]
    w = WHAT[g['n']]
    v = f'portVec{N}'
    lines = [f'Vector3 {v} = planeTrans.{w}; {TAG}: the plane transform\'s {w}',
             f'return new MyVector3({v}.x, {v}.y, {v}.z); {TAG}: copied into a MyVector3']
    s = s[:a] + '{' + eol + ''.join(f'{ind}{ln}{eol}' for ln in lines) + close + '}' + s[b:]
if OPQ in s or '__Rewind.Note(' in s:
    raise SystemExit(f'{N}: a placeholder or note is left')
write(P, s)
print(f'{N}: OrientedPlane3.Position and Normal return the transform\'s vectors (2 getters)')
