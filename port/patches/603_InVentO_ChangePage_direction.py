"""InVentO.ChangePage: the page change's direction is -1 for an earlier page (see port/REPAIRS.md #603).

The machine code (v200609, ChangePage 0x4cebf40) compares the displayed page with the new one after both -1 guards:
1 when the new page is higher, -1 when it is lower (`csetm ..., gt` at 0x4cebfe4), 0 when equal or either is -1, and
stores that into the page change state's direction. The recovered C# gives 1 for a lower page too, so the scroll back
to an earlier page slid the grid the same way as a step forward (UpdateChangingPage picks its scroll-right / scroll-left
positions on the direction's sign). The direction's expression becomes the three-way one; found by shape (the local
fed by the two -1 guards and a "higher or lower" test, inside ChangePage), exactly one.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 603
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/InVentO.cs'
if not os.path.exists(path(P)):
    print(f'{N}: InVentO not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private void ChangePage\(int (?P<p>\w+), bool \w+(?: = \w+)?\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: ChangePage(int, bool) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)int (?P<d>\w+) = \(\((?P<n>\w+) != -1 && (?P<c>\w+) != -1 && \((?P=n) > (?P=c) \|\| (?P=n) < (?P=c)\)\) \? 1 : 0\);(?P<eol>\r?\n)')
ms = [x for x in rx.finditer(s, a, b) if x['n'] == m['p']]
if len(ms) != 1:
    raise SystemExit(f'{N}: the direction expression in ChangePage x{len(ms)} (expected 1)')
x = ms[0]
new = (f"{x['i']}int {x['d']} = (({x['n']} != -1 && {x['c']} != -1) ? (({x['c']} < {x['n']}) ? 1 : (({x['n']} < {x['c']}) ? -1 : 0)) : 0); "
       f"{TAG}: -1 for an earlier page{x['eol']}")
write(P, s[:x.start()] + new + s[x.end():])
print(f'{N}: InVentO.ChangePage gives direction -1 for an earlier page')
