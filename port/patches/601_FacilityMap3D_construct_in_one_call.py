"""FacilityMap3D.ConstructMap: the time-sliced next-frame call is made, not awaited (see port/REPAIRS.md #601).

The machine code (v200609, the async state machine's MoveNext 0x509ce3c) calls an inlined copy of
Awaitable.NextFrameAsync (0x4c0a9c4) when timeSlice is set, after each hall chunk (0x509d5a4) and each room (0x509d82c),
and drops the result: MoveNext has no awaiter, no completion test, and no resume by state, and always ends in SetResult
or SetException. The whole map is built in one call. Repair #069's re-lift (v200584) awaited both calls, so on PC the
map was spread over one frame per hall chunk and per room. Both awaits become the plain call. Found by shape inside
ConstructMap: the two `if (timeSlice)` blocks holding an awaited NextFrameAsync.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 601
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/FacilityMap3D.cs'
if not os.path.exists(path(P)):
    print(f'{N}: FacilityMap3D not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private async Awaitable ConstructMap\(bool (?P<t>\w+)\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: ConstructMap(bool) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)if \(' + m['t'] + r'\)\r?\n(?P=i)\{\r?\n(?P<j>\t+)await (?P<call>Awaitable\.NextFrameAsync\(\));(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 2:
    raise SystemExit(f'{N}: awaited next-frame calls under the time-slice test x{len(ms)} (expected 2)')
for x in reversed(ms):
    k = x.start('j')
    line_end = x.end()
    s = s[:k] + f"{x['j']}{x['call']}; {TAG}: called, not awaited{x['eol']}" + s[line_end:]
write(P, s)
print(f'{N}: FacilityMap3D.ConstructMap calls NextFrameAsync without awaiting it (2 sites)')
