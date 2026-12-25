"""FireControlGroup.UpdateCyclic: the open bolt disconnector reads the bolt's position before its range test (see port/REPAIRS.md #659).

The machine code (v200609, UpdateCyclic 0x4f240c8) calls GetCyclicBolt for each bolt to engage (0x4f25170) and
null-checks the result (0x4f25174 to the null-reference thrower) before it compares the two ends of the disconnector's
bolt position range (0x4f25178, equal ends give 0 at 0x4f251a4): the shape of an inlined InverseLerp whose third
argument, the bolt's PosNrm, is evaluated first. The recovered C# read PosNrm only inside the unequal branch, so with
equal range ends and a null bolt it went on with 0 where the game throws and leaves UpdateCyclic. PosNrm is read into
a local before the test and the branch uses it. Found by shape inside UpdateCyclic: the one inequality test of the two
range ends whose branch divides the bolt's PosNrm by their difference.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 659
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/FirearmModules/FireControlGroup.cs'
if not os.path.exists(path(P)):
    print(f'{N}: FireControlGroup not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public float UpdateCyclic\(float \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: UpdateCyclic not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
rx = re.compile(r'(?m)^(?P<i>\t+)if \((?P<x>\w+) != (?P<y>\w+)\)(?P<eol>\r?\n)(?P=i)\{\r?\n'
                r'(?P<j>\t+)float (?P<n>\w+) = \((?P<bolt>\w+)\.PosNrm - (?P=x)\) / \((?P=y) - (?P=x)\);\r?\n')
ms = list(rx.finditer(body))
if len(ms) != 1:
    raise SystemExit(f'{N}: the range test x{len(ms)} (expected 1)')
g = ms[0]
i, j, eol = g['i'], g['j'], g['eol']
v = f'portBoltPosNrm{N}'
new = (f"{i}float {v} = {g['bolt']}.PosNrm; {TAG}: the bolt is read before the range test{eol}"
       f"{i}if ({g['x']} != {g['y']}){eol}{i}{{{eol}"
       f"{j}float {g['n']} = ({v} - {g['x']}) / ({g['y']} - {g['x']}); {TAG}{eol}")
body = body[:g.start()] + new + body[g.end():]
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: FireControlGroup.UpdateCyclic reads the bolt position before the range test')
