"""SosigGun.TryToFire: the bounds-check failure throws IndexOutOfRangeException, not a placeholder (see port/REPAIRS.md #714).

In the machine code (v200609, TryToFire 0x4ddf81c) the bounds checks of the projectile's collider loop (0x4ddfe58,
0x4ddfe94, 0x4ddfea0) branch to 0x4de0044, which compares the stack guard and then calls the IndexOutOfRange thrower
(0x4de0054). The recovered C# had decompiler placeholders at that label (an opaque load compared with the guard value,
then two placeholder effects), which throw Rewind's own exception. The label now throws IndexOutOfRangeException, and
the method's "not recovered" note, which named those placeholders, is removed. The loop conditions already keep every
index in range, so no game state reaches the label. Found by shape inside TryToFire(): the one label whose first
statement compares a __Rewind.Opaque<long> load with a constant, up to the `return;` after the placeholder effects.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 714
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/SosigGun.cs'
if not os.path.exists(path(P)):
    print(f'{N}: SosigGun not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public void TryToFire\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: TryToFire() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
t = s[a:b]
rx = re.compile(r'(?m)^(?P<lab>\t+\w+:\r?\n)(?P<i>\t+)if \(__Rewind\.Opaque<long>\("[^"\n]*"\) == -?\d+L\)\r?\n\t+\{\r?\n'
                r'\t+throw new IndexOutOfRangeException\(\);\r?\n\t+\}\r?\n(?:\t+__Rewind\.Effect\("[^"\n]*"\);\r?\n)+\t+return;(?P<eol>\r?\n)')
ms = list(rx.finditer(t))
if len(ms) != 1:
    raise SystemExit(f'{N}: the placeholder bounds-failure label x{len(ms)} (expected 1)')
g = ms[0]
t = t[:g.start()] + g['lab'] + f'{g["i"]}throw new IndexOutOfRangeException(); {TAG}: what the label does{g["eol"]}' + t[g.end():]
if '__Rewind.' in t.replace('__Rewind.Note(', ''):
    raise SystemExit(f'{N}: another placeholder is left in TryToFire')
t, k = re.subn(r'(?m)^\t+__Rewind\.Note\("[^"\n]*not recovered[^"\n]*"\);\r?\n', '', t)
if k != 1:
    raise SystemExit(f'{N}: the not-recovered note x{k} (expected 1)')
s = s[:a] + t + s[b:]
write(P, s)
print(f'{N}: SosigGun.TryToFire bounds-failure label throws IndexOutOfRangeException (1 site, note removed)')
