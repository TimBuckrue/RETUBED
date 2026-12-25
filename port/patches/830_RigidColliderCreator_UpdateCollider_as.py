"""RigidColliderCreator.UpdateCollider: the found collider is tested with `as`, not cast (see port/REPAIRS.md #830).

The machine code (v200609, UpdateCollider 0x91b63b8) takes the collider FindExistingCollider returns and runs the
inline class hierarchy test against BoxCollider (box hulls, 0x91b6590..0x91b65b0), MeshCollider (convex hull hulls,
0x91b66b8..0x91b66d8, and face hulls, 0x91b664c..0x91b666c), or CapsuleCollider (capsule hulls, 0x91b64bc..0x91b64dc);
a null or a failed test goes to the null reference thrower (0x91b69e4, 0x48acf3c). The method never reaches the invalid
cast thrower a cast uses, so the original is `as` followed by the setter calls. The recovered C# casts, so a mapped
collider of another type threw InvalidCastException where the game throws NullReferenceException at the same point
(authoring code the game does not call; only the exception type differs). Each cast of a found collider becomes
`(collider as T)`. Found by shape: the casts to BoxCollider, MeshCollider, and CapsuleCollider inside UpdateCollider
(exactly 11).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 830
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'TechniePhysicsCreator/Technie/PhysicsCreator/RigidColliderCreator.cs'
if not os.path.exists(path(P)):
    print(f'{N}: RigidColliderCreator not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private void UpdateCollider\(Hull \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: UpdateCollider(Hull) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
cast = re.compile(r'\(\((?P<t>BoxCollider|MeshCollider|CapsuleCollider)\)(?P<c>\w+)\)')
line = re.compile(r'(?m)^(?P<l>[^\r\n]*\(\((?:BoxCollider|MeshCollider|CapsuleCollider)\)\w+\)[^\r\n]*?)(?P<eol>\r?\n)')
ms = list(line.finditer(s, a, b))
count = sum(len(cast.findall(x['l'])) for x in ms)
if count != 11:
    raise SystemExit(f'{N}: casts of a found collider in UpdateCollider x{count} (expected 11)')
for x in reversed(ms):
    new = cast.sub(lambda g: f"({g['c']} as {g['t']})", x['l']) + f' {TAG}: as, not a cast' + x['eol']
    s = s[:x.start()] + new + s[x.end():]
write(P, s)
print(f'{N}: RigidColliderCreator.UpdateCollider uses as for the found collider ({count} sites on {len(ms)} lines)')
