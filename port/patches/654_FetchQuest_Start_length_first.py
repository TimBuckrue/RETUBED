"""FetchQuest.Start: the objectives array's length is taken before the work order asset is read (see port/REPAIRS.md #654).

The machine code (v200609, Start 0x4ed8898) loads the objectives field and null-checks it (0x4ed88e8, 0x4ed88ec to the
null-reference thrower) before it calls ExternalReference<T>.GetAsset on the work order reference (0x4ed8900); a
throwing null check cannot move above an opaque call, so the original takes the array's length first and compares it
with the work order's objective count. The recovered C# called GetAsset first (which can load and cache the asset)
and read the length afterwards. They differ only when the array is null, which Unity's serialization never leaves;
the compare's operands are swapped so the length is evaluated first, as the machine code has it. Found by shape inside
Start: the one compare of the work order's objective count with the array local's length.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 654
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/FetchQuest.cs'
if not os.path.exists(path(P)):
    print(f'{N}: FetchQuest not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private new void Start\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: Start() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
rx = re.compile(r'(?m)^(?P<i>\t+)if \((?P<cnt>woRef\.GetAsset\(\)\.workOrderData\.objectives\.Count) != (?P<len>\w+\.Length)\)(?P<eol>\r?\n)')
ms = list(rx.finditer(body))
if len(ms) != 1:
    raise SystemExit(f'{N}: the count compare x{len(ms)} (expected 1)')
g = ms[0]
new = f"{g['i']}if ({g['len']} != {g['cnt']}) {TAG}: the length (its null check) before GetAsset{g['eol']}"
body = body[:g.start()] + new + body[g.end():]
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: FetchQuest.Start takes the objectives length before GetAsset')
