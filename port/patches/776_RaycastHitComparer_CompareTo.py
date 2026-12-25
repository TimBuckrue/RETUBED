"""RaycastHitComparer.Compare: the two rounded distances are compared with float.CompareTo (see port/REPAIRS.md #776).

The machine code (v200609, Compare 0x4bc5868) stores the first squared distance as a float (0x4bc58c0), passes its
address as the receiver (0x4bc58d4) with the second distance in s0, and returns System.Single.CompareTo (0x4bc5900).
CompareTo (0x892e880) gives -1, 1, or 0 for ordered values and orders NaN first: -1 when only the receiver is NaN, 1
when only the other is, 0 when both are. Repair 561 rounded both distances into float locals (needed on Mono) and also
replaced CompareTo by explicit less and greater tests, which return 0 when exactly one distance is NaN, so a hit with a
NaN point sorted differently. Physics hit points are practically never NaN. The return becomes CompareTo on the two
rounded locals, which keeps repair 561's rounding. Found by shape inside Compare(RaycastHit, RaycastHit): the one
return of -1 / 1 / 0 from two locals compared with less and greater.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 776
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong.Ballistics/Footlong/Ballistics/RaycastHitComparer.cs'
if not os.path.exists(path(P)):
    print(f'{N}: RaycastHitComparer not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public int Compare\(RaycastHit \w+, RaycastHit \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: Compare(RaycastHit, RaycastHit) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
ms = list(re.finditer(r'return (?P<x>\w+) < (?P<y>\w+) \? -1 : \((?P=x) > (?P=y) \? 1 : 0\);(?P<eol>\r?\n)', s[a:b]))
if len(ms) != 1:
    raise SystemExit(f'{N}: the -1 / 1 / 0 return x{len(ms)} (expected 1)')
g = ms[0]
if not re.search(r'float ' + g['x'] + r' = ', s[a:b]) or not re.search(r'float ' + g['y'] + r' = ', s[a:b]):
    raise SystemExit(f'{N}: the compared values are not float locals')
rep = f"return {g['x']}.CompareTo({g['y']}); {TAG}: float.CompareTo, which orders NaN first{g['eol']}"
s = s[:a + g.start()] + rep + s[a + g.end():]
write(P, s)
print(f'{N}: RaycastHitComparer.Compare returns float.CompareTo of the rounded distances (1 site)')
