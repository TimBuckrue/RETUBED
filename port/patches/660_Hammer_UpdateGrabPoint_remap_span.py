"""Hammer.UpdateGrabPoint: both inlined position remaps take their span on both paths (see port/REPAIRS.md #660).

The machine code (v200609, UpdateGrabPoint 0x4f2e6e0) inlines the hammer's position remap twice; each computes the
span (the upper position minus the lower) on both sides of its equality test: 0x4f2eca4 and 0x4f2ecd4 for the
safe-to-half-cock remap, 0x4f2ed20 and 0x4f2ed50 for the second one, used at 0x4f2ed04 and 0x4f2ed80. The recovered C#
set each span only when the two ends differed and otherwise used the local's initial 0, which differs when both ends
are the same infinity (the game gets NaN). Each span is set before its test. Found by shape inside UpdateGrabPoint:
the two span assignments that open the branch of an inequality test of the same two locals, for locals declared
with 0 at the method's start.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 660
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/FirearmModules/Hammer.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Hammer not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private float UpdateGrabPoint\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: UpdateGrabPoint() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
rx = re.compile(r'(?m)^(?P<i>\t+)if \((?P<p>\w+) != (?P<q>\w+)\)(?P<eol>\r?\n)(?P=i)\{\r?\n(?P<j>\t+)(?P<v>\w+) = (?P=q) - (?P=p);\r?\n')
ms = [g for g in rx.finditer(body) if re.search(r'(?m)^\t+float ' + g['v'] + r' = 0f;', body)]
if len(ms) != 2 or len({g['v'] for g in ms}) != 2:
    raise SystemExit(f'{N}: the span assignments x{len(ms)} (expected 2, of two locals)')
for g in reversed(ms):
    i, eol = g['i'], g['eol']
    new = (f"{i}{g['v']} = {g['q']} - {g['p']}; {TAG}: the span on both paths{eol}"
           f"{i}if ({g['p']} != {g['q']}){eol}{i}{{{eol}")
    body = body[:g.start()] + new + body[g.end():]
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: Hammer.UpdateGrabPoint takes both remap spans on both paths (2 sites)')
