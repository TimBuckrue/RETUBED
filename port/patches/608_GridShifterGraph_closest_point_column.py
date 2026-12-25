"""GridShifterGraph.ClosestPointOnEnabledGraphLocal: the column advances past a disabled right edge (see
port/REPAIRS.md #608).

The machine code (v200609, 0x4c2936c) adds one to the column in both branches of the right-edge test (0x4c293f4 on the
enabled path, 0x4c29474 on the disabled one) before the end-of-row test (0x4c29478..0x4c29484). The recovered C#
computes the next column only inside the enabled branch, so a disabled right edge kept the old column: the row loop
stood on the same edge forever (the shifter's constraint hung the game) or ended the row early. The next column is
computed before the edge test; the assignment inside the enabled branch goes. Found by shape: the one row loop whose
first statement tests GetRightEdge and whose enabled branch sets the next column from the current one plus one.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 608
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/GridShifterGraph.cs'
if not os.path.exists(path(P)):
    print(f'{N}: GridShifterGraph not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private Vector3 ClosestPointOnEnabledGraphLocal\(Vector3 \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: ClosestPointOnEnabledGraphLocal(Vector3) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)if \(GetRightEdge\((?P<c>\w+), \w+\)\)(?P<eol>\r?\n)(?P=i)\{\r?\n')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the right-edge test x{len(ms)} (expected 1)')
x = ms[0]
ob = s.index('{', x.end() - 3)
cb = _block_end(s, ob)
inner = re.compile(r'(?m)^\t+(?P<n>\w+) = ' + x['c'] + r' \+ 1;\r?\n')
ins = list(inner.finditer(s, ob, cb))
if len(ins) != 1:
    raise SystemExit(f'{N}: the next column inside the enabled branch x{len(ins)} (expected 1)')
y = ins[0]
eol = x['eol']
s = s[:y.start()] + s[y.end():]
s = s[:x.start()] + f"{x['i']}{y['n']} = {x['c']} + 1; {TAG}: the column advances whether or not the edge is enabled{eol}" + s[x.start():]
write(P, s)
print(f'{N}: GridShifterGraph.ClosestPointOnEnabledGraphLocal advances the column past disabled edges')
