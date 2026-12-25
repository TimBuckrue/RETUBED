"""SelfLoadingFirearmChamberIndicator.Update: the bolt position is read before the range test (see port/REPAIRS.md #709).

The machine code (v200609, Update 0x4eb8cc4) loads the breech's bolt and null-checks it (0x4eb8d00..0x4eb8d04, to the
NullReferenceException thrower) before it compares the two ends of boltPositionRange (0x4eb8d0c..0x4eb8d10); only the
load of the bolt's normalized position is sunk into the unequal path (0x4eb8d14). The original evaluates the bolt
position first, as the argument of an inverse lerp is, so a missing bolt throws on both paths. The recovered C# read it
only when the two ends differ, so with a null bolt and equal ends it set the indicator to 0 where the game throws.
The position is read into a local before the test, and the division uses it. Found by shape inside Update(): the one
`if (y != x)` whose first statement divides the bolt local's PosNrm minus y by x minus y.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 709
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/SelfLoadingFirearmChamberIndicator.cs'
if not os.path.exists(path(P)):
    print(f'{N}: SelfLoadingFirearmChamberIndicator not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private void Update\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: Update() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
t = s[a:b]
rx = re.compile(r'(?m)^(?P<i>\t+)if \((?P<y>\w+) != (?P<x>\w+)\)\r?\n\t+\{\r?\n(?P<j>\t+)float (?P<n>\w+) = \((?P<bolt>\w+)\.PosNrm - (?P=y)\) / \((?P=x) - (?P=y)\);(?P<eol>\r?\n)')
ms = list(rx.finditer(t))
if len(ms) != 1:
    raise SystemExit(f'{N}: the bolt range test x{len(ms)} (expected 1)')
g = ms[0]
var = f'portBoltPos{N}'
head = t[g.start():g.start('j')]
new = (f'{g["i"]}float {var} = {g["bolt"]}.PosNrm; {TAG}: read (and null-checked) before the range test{g["eol"]}'
       + head + f'{g["j"]}float {g["n"]} = ({var} - {g["y"]}) / ({g["x"]} - {g["y"]}); {TAG}: the position read above{g["eol"]}')
t = t[:g.start()] + new + t[g.end():]
s = s[:a] + t + s[b:]
write(P, s)
print(f'{N}: SelfLoadingFirearmChamberIndicator.Update reads the bolt position before the range test (1 site)')
