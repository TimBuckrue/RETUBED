"""LinearDecoder.SetTimeToLengthTables: the first waypoint is read before the count test (see port/REPAIRS.md #624).

The machine code (v200609, SetTimeToLengthTables 0x4b698f0) allocates the lengths array (0x4b6995c), reloads p.wps,
and bounds-checks element 0 (0x4b69960..0x4b6996c, cbz to the IndexOutOfRange thrower) before it tests the count
(0x4b69974 cmp, 0x4b69978 b.le): the previous point is read from wps[0] unconditionally, so an empty waypoint array
throws. The recovered C# read wps[0] only inside the count test and, for an empty array, stored length 0 and empty
tables instead. The path plugin always builds at least one waypoint, so no player sees a difference; the three reads
of wps[0] now stand before the test. Found by shape: the three consecutive locals read from element 0 of the wps
local as the first statements inside the count test of SetTimeToLengthTables.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 624
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'DOTween/DG/Tweening/Plugins/Core/PathCore/LinearDecoder.cs'
if not os.path.exists(path(P)):
    print(f'{N}: LinearDecoder not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'internal void SetTimeToLengthTables\(Path \w+, int \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: SetTimeToLengthTables(Path, int) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)if \((?P<n>\w+) > 0\)(?P<eol>\r?\n)(?P=i)\{\r?\n'
                r'(?P<reads>(?:(?P=i)\tfloat \w+ = (?P<w>\w+)\[0\]\.[xyz];\r?\n){3})')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the count test with the three wps[0] reads x{len(ms)} (expected 1)')
x = ms[0]
i, eol = x['i'], x['eol']
reads = re.findall(r'float \w+ = \w+\[0\]\.[xyz];', x['reads'])
moved = ''.join(f'{i}{r} {TAG}: read before the count test{eol}' for r in reads)
new = moved + f"{i}if ({x['n']} > 0){eol}{i}{{{eol}"
write(P, s[:x.start()] + new + s[x.end():])
print(f'{N}: LinearDecoder.SetTimeToLengthTables reads the first waypoint before the count test ({len(reads)} reads moved)')
