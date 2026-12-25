"""ProjectileCbHitSend.Distribute: the default impact effect's spawn sits in its empty catch again (see port/REPAIRS.md #638).

The machine code (v200609, Distribute 0x5019c28) covers the call sites [0x501a118, 0x501a150) with the landing pad
0x501a340: the VfxManager metadata set-up, the second read of the default impact effect, and the call of
SpawnProjectileImpactEffects (0x501a14c), taken when the hit collider has no hit receivers. The null test of the default
effect (0x501a104) lies before the range. The pad tests the exception's class against System.Exception (0x501a364),
rethrows anything else (0x501a760), and otherwise ends the catch (0x501a384) and goes on at 0x501a150, the AI impact
sound and the rest of the hit and exit passes: an empty catch. The recovered C# had no try, so an exception from the
impact effect spawn left Distribute and lost, for that frame, this hit's AI sound, the hit callbacks of every later
collider, and the whole exit pass. The call is wrapped in try { } catch (Exception) { } with nothing in the handler,
exactly the covered statement. Found by shape inside Distribute: the one call of SpawnProjectileImpactEffects with the
default impact effect, guarded by its null test.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 638
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/Ballistics/ProjectileCbHitSend.cs'
if not os.path.exists(path(P)):
    print(f'{N}: ProjectileCbHitSend not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
ms = list(re.finditer(r'public (?:unsafe )?static (?:unsafe )?void Distribute\([^)]*\)\s*\{', s))
if len(ms) != 1:
    raise SystemExit(f'{N}: Distribute(...) x{len(ms)} (expected 1)')
a = ms[0].end() - 1
b = _block_end(s, a)
rx = re.compile(r'(?m)^(?P<g>\t+)else if \(VfxManager\.DefaultImpactEffectDef != null\)\n(?P=g)\{\n'
                r'(?P<i>\t+)(?P<call>VfxManager\.SpawnProjectileImpactEffects\(VfxManager\.DefaultImpactEffectDef, in \w+\);)\n'
                r'(?P=g)\}\n')
cs = list(rx.finditer(s, a, b))
if len(cs) != 1:
    raise SystemExit(f'{N}: the default impact effect spawn in Distribute x{len(cs)} (expected 1)')
x = cs[0]
i = x['i']
new = (f"{i}try {TAG}: landing pad 0x501a340 covers [0x501a118, 0x501a150)\n"
       f"{i}{{\n"
       f"{i}\t{x['call']}\n"
       f"{i}}}\n"
       f"{i}catch (Exception) {TAG}: System.Exception, an empty handler; goes on at 0x501a150\n"
       f"{i}{{\n"
       f"{i}}}\n")
cs0 = x.start('call') - len(i)
ce = x.end('call') + 1
s = s[:cs0] + new + s[ce:]
write(P, s)
print(f'{N}: ProjectileCbHitSend.Distribute - the default impact effect spawn caught as in the game (1 site)')
