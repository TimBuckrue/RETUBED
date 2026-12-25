"""ProjectileMaterialStack.Collider: the object for the id is returned without a type check (see port/REPAIRS.md #775).

The machine code (v200609, get_Collider 0x4bb44a8) loads the collider id (0x4bb44d4) and tail-calls
Resources.EntityIdToObject (0x4bb44e4); its object is returned as is: no IsInst, no class compare, and no
InvalidCastException thrower. The only metadata item it initializes (slot 0xa3ff7c0, the same one as
ProjectileEvent.InsideCollider) is a generic method instance next to the identity reinterpretation UnityEngine uses,
so the original is an unchecked reinterpretation of the object as a Collider. The recovered C# used a checked cast,
which throws InvalidCastException where the Quest returns the object when the id names a live object that is not a
Collider. Every writer stores a collider's id, so no difference a player can reach; the cast becomes
Unsafe.As<Collider>. Found by shape: the one Collider property whose body casts EntityIdToObject.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 775
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong.Ballistics/Footlong/Ballistics/ProjectileMaterialStack.cs'
if not os.path.exists(path(P)):
    print(f'{N}: ProjectileMaterialStack not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
ms = list(re.finditer(r'public Collider Collider => \(Collider\)(?P<call>Resources\.EntityIdToObject\(\w+\));(?P<eol>\r?\n)', s))
if len(ms) != 1:
    raise SystemExit(f'{N}: the Collider property x{len(ms)} (expected 1)')
g = ms[0]
rep = (f"public Collider Collider => global::System.Runtime.CompilerServices.Unsafe.As<Collider>({g['call']}); "
       f"{TAG}: returned unchecked, as the machine code{g['eol']}")
s = s[:g.start()] + rep + s[g.end():]
write(P, s)
print(f'{N}: ProjectileMaterialStack.Collider returns the object unchecked (1 site)')
