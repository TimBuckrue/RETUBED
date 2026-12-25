"""MyQuaternion: Forward, Right, Up, and both RotateVector overloads return the rotated vector (see port/REPAIRS.md #758).

The machine code (v200609) of each of the five members is a tail call of Quaternion * Vector3 whose three floats are
returned as the MyVector3: get_Forward 0x4fd4c8c, get_Right 0x4fd4cfc, and get_Up 0x4fd4d6c load unityQuaternion and
the Vector3 statics forwardVector (+0x48), rightVector (+0x3c), and upVector (+0x18) and branch to op_Multiply
(0x4fd4cf8, 0x4fd4d68, 0x4fd4dd8); the static RotateVector 0x4fd4c60 passes quat and vec straight through
(0x4fd4c64), and the instance RotateVector 0x4fd4c68 passes this.unityQuaternion and vec (0x4fd4c88). The recovered
C# could not rebuild a MyVector3 from a Vector3 and left a placeholder in each, so every call threw on PC (callers:
InterpolationTransform and the mesh extrusion inside the geometry library). Each placeholder becomes the product,
copied component by component into a new MyVector3; the method's "not recovered" note goes. Found by shape: the
three getters by name and the two RotateVector signatures, each holding exactly one placeholder.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 758
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Habrador_Computational_Geometry/MyQuaternion.cs'
if not os.path.exists(path(P)):
    print(f'{N}: MyQuaternion not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
eol = '\r\n' if '\r\n' in s else '\n'
OPQ = '__Rewind.Opaque<MyVector3>('


def body_of(m):
    a = m.end() - 1
    return a, _block_end(s, a)


def replace_body(a, b, lines, indent):
    global s
    inner = s[a + 1:b - 1]
    if inner.count(OPQ) != 1:
        raise SystemExit(f'{N}: expected one placeholder in the body at {a}')
    close = s[:b - 1].rsplit('\n', 1)[-1]
    new = '{' + eol + ''.join(f'{indent}{ln}{eol}' for ln in lines) + close + '}'
    s = s[:a] + new + s[b:]


count = 0
# Getters, last first so the earlier offsets stay valid
getters = list(re.finditer(r'public MyVector3 (?P<n>Forward|Right|Up)\s*\{\s*get\s*\{', s))
if len(getters) != 3:
    raise SystemExit(f'{N}: Forward/Right/Up getters x{len(getters)} (expected 3)')
statics = {'Forward': 'forward', 'Right': 'right', 'Up': 'up'}
# Instance RotateVector
inst = list(re.finditer(r'public MyVector3 RotateVector\(MyVector3 (?P<v>\w+)\)\s*\{', s))
stat = list(re.finditer(r'public static MyVector3 RotateVector\(MyQuaternion (?P<q>\w+), MyVector3 (?P<v>\w+)\)\s*\{', s))
if len(inst) != 1 or len(stat) != 1:
    raise SystemExit(f'{N}: RotateVector overloads x{len(inst)}/{len(stat)} (expected 1/1)')

jobs = []
for g in getters:
    a, b = body_of(g)
    ind = re.search(r'(?m)^(\t*)get\s*\{', s[g.start():a + 1]).group(1) + '\t'
    v = f'portRotated{N}'
    jobs.append((a, b, [f'Vector3 {v} = unityQuaternion * Vector3.{statics[g["n"]]}; {TAG}: the rotated {statics[g["n"]]} vector',
                        f'return new MyVector3({v}.x, {v}.y, {v}.z); {TAG}: copied into a MyVector3'], ind))
for m, recv in ((inst[0], 'unityQuaternion'), (stat[0], None)):
    a, b = body_of(m)
    inner = s[a + 1:b - 1]
    vm = re.findall(r'(?m)^\t*Vector3 (\w+) = new Vector3\((\w+)\.x, \2\.y, \2\.z\);$', inner)
    if len(vm) != 1 or vm[0][1] != m['v']:
        raise SystemExit(f'{N}: the Vector3 built from the argument in RotateVector at {a} not found')
    loc = vm[0][0]
    r = recv or f"{m['q']}.unityQuaternion"
    ind = re.search(r'(?m)^(\t*)\S', inner.lstrip('\r\n')).group(1)
    v = f'portRotated{N}'
    jobs.append((a, b, [f"Vector3 {loc} = new Vector3({m['v']}.x, {m['v']}.y, {m['v']}.z); {TAG}: the argument as a Vector3",
                        f'Vector3 {v} = {r} * {loc}; {TAG}: rotated by the quaternion',
                        f'return new MyVector3({v}.x, {v}.y, {v}.z); {TAG}: copied into a MyVector3'], ind))
for a, b, lines, ind in sorted(jobs, key=lambda j: -j[0]):
    replace_body(a, b, lines, ind)
    count += 1
if OPQ in s or '__Rewind.Note(' in s:
    raise SystemExit(f'{N}: a placeholder or note is left')
write(P, s)
print(f'{N}: MyQuaternion returns the rotated vector in {count} members (Forward, Right, Up, two RotateVector)')
