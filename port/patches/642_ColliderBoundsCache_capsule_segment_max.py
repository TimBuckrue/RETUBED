"""ColliderBoundsCache.CalculateCapsule: the half segment keeps NaN and -0 as the game does (see port/REPAIRS.md #642).

The machine code (v200609, CalculateCapsule 0x4d58aa8) computes height - (radius + radius) (0x4d58c18 / 0x4d58c28),
then 0x4d58c30 fcmp with 0 and 0x4d58c34 fcsel ..., mi: it takes 0 only when the value is less than 0 and keeps it
otherwise, NaN and -0 included. That is Mathf.Max(0f, x) (0 > x ? 0 : x). The C# line, from repair #069's rewrite of
the method (a restoration, not a PC change), had Mathf.Max(x, 0f) (x > 0 ? x : 0), which gives 0 for NaN and +0 for -0:
a capsule with a NaN height got a finite sphere-sized box on PC where the game's bounds go NaN. The operands swap
places. Found by shape inside CalculateCapsule(CapsuleCollider, Matrix4x4): the one Mathf.Max of the height minus twice
the radius with 0f.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 642
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/ColliderBoundsCache.cs'
if not os.path.exists(path(P)):
    print(f'{N}: ColliderBoundsCache not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
ms = list(re.finditer(r'private static Bounds CalculateCapsule\(CapsuleCollider \w+, Matrix4x4 \w+\)\s*\{', s))
if len(ms) != 1:
    raise SystemExit(f'{N}: CalculateCapsule(CapsuleCollider, Matrix4x4) x{len(ms)} (expected 1)')
a = ms[0].end() - 1
b = _block_end(s, a)
rx = re.compile(r'(?m)^(?P<i>\t+)float (?P<h>\w+) = Mathf\.Max\((?P<x>\w+\.height - \((?P<r>\w+) \+ (?P=r)\)), 0f\) \* 0\.5f;\n')
cs = list(rx.finditer(s, a, b))
if len(cs) != 1:
    raise SystemExit(f'{N}: the half segment line x{len(cs)} (expected 1)')
x = cs[0]
new = f"{x['i']}float {x['h']} = Mathf.Max(0f, {x['x']}) * 0.5f; {TAG}: 0 only below 0, NaN and -0 kept (fcsel mi, 0x4d58c34)\n"
s = s[:x.start()] + new + s[x.end():]
write(P, s)
print(f'{N}: ColliderBoundsCache.CalculateCapsule - Mathf.Max operand order as in the game (1 site)')
