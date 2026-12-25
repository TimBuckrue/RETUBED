"""ProjectileEvent.InsideCollider: the object for the id is returned without a type check (see port/REPAIRS.md #774).

The machine code (v200609, get_InsideCollider 0x4bb4920) returns null when the id equals the zero id (0x4bb4958..
0x4bb4974), and otherwise tail-calls Resources.EntityIdToObject (0x4bb4990) and returns its object as is: no IsInst,
no class compare, and no InvalidCastException thrower. The only metadata item it initializes (slot 0xa3ff7c0) is a
generic method instance whose neighbours are the identity reinterpretation UnityEngine uses (its body is a bare `ret`),
so the original is an unchecked reinterpretation of the object as a Collider. The recovered C# used a checked cast,
which throws InvalidCastException where the Quest returns the object when the id names a live object that is not a
Collider. Every writer stores a collider's id, so no difference a player can reach; the cast becomes
Unsafe.As<Collider>. Found by shape in the InsideCollider getter: the one Collider cast of EntityIdToObject.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 774
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong.Ballistics/Footlong/Ballistics/ProjectileEvent.cs'
if not os.path.exists(path(P)):
    print(f'{N}: ProjectileEvent not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public Collider InsideCollider\s*\{', s)
if not m:
    raise SystemExit(f'{N}: the InsideCollider property not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
ms = list(re.finditer(r'return \(Collider\)(?P<call>Resources\.EntityIdToObject\(\w+\));(?P<eol>\r?\n)', s[a:b]))
if len(ms) != 1:
    raise SystemExit(f'{N}: the Collider cast of EntityIdToObject x{len(ms)} (expected 1)')
g = ms[0]
rep = (f"return global::System.Runtime.CompilerServices.Unsafe.As<Collider>({g['call']}); "
       f"{TAG}: returned unchecked, as the machine code{g['eol']}")
s = s[:a + g.start()] + rep + s[a + g.end():]
write(P, s)
print(f'{N}: ProjectileEvent.InsideCollider returns the object unchecked (1 site)')
