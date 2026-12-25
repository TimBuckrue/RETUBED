"""SosigHands.Init: the combined onTakeDamage delegate is cast, not `as` (see port/REPAIRS.md #715).

The machine code (v200609, Init 0x4dd5c5c) stores the Delegate.Combine result for the body's onTakeDamage through a
castclass (IsInst at 0x4dd5e58, InvalidCastException at 0x4dd5e84; a null result stores null at 0x4dd5e88). The
recovered C# used `as`. The store now casts, as the OnDie store above it already does. Combine of two delegates of one
type cannot produce another type, so no reachable state changes. Found by shape inside Init: the one onTakeDamage
store with `as Action<DamageCalculator.SosigDamage>`.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 715
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/SosigHands.cs'
if not os.path.exists(path(P)):
    print(f'{N}: SosigHands not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
ms = list(re.finditer(r'(?P<lhs>\w+\.onTakeDamage) = (?P<v>\w+) as (?P<ty>Action<DamageCalculator\.SosigDamage>);', s))
if len(ms) != 1:
    raise SystemExit(f'{N}: onTakeDamage store with as x{len(ms)} (expected 1)')
g = ms[0]
if not re.search(r'void Init\(', s[:g.start()]):
    raise SystemExit(f'{N}: the store is not after Init')
s = s[:g.start()] + f'{g["lhs"]} = ({g["ty"]}){g["v"]}; {TAG}: castclass' + s[g.end():]
write(P, s)
print(f'{N}: SosigHands.Init casts the combined onTakeDamage (1 site)')
