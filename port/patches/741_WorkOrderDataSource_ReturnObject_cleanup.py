"""WorkOrderDataSource.ReturnObject: a cached item found for the cell is cleaned up (see port/REPAIRS.md #741).

The machine code (v200609, ReturnObject 0x500e200) tests the result of the view cache's TryGetValue (0x500e274,
`tbz w0` at 0x500e278) and, when the cell's item is found, null-checks it (0x500e280): that check is what is left of
the call to WorkOrderUIItem.Cleanup, whose body (0x500e2e0) is empty, so IL2CPP inlined it to its null check. The
recovered C# discarded the TryGetValue result and never called Cleanup, so a null cached item (a cell whose prefab
lacks the item component) let the cell be hidden and pooled where the Quest throws before SetActive(false), and a body
given to Cleanup later would never run. The TryGetValue becomes the condition of the Cleanup call. Found by shape
inside ReturnObject: the one discarded TryGetValue on the view cache with an out local.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 741
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/WorkOrders/WorkOrderDataSource.cs'
if not os.path.exists(path(P)):
    print(f'{N}: WorkOrderDataSource not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public void ReturnObject\(Transform \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: ReturnObject(Transform) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)(?P<call>_viewCache\.TryGetValue\(\w+\.GetInstanceID\(\), out (?P<v>\w+)\));(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the discarded TryGetValue in ReturnObject x{len(ms)} (expected 1)')
x = ms[0]
i, eol = x['i'], x['eol']
new = f"{i}if ({x['call']}) {{ {x['v']}.Cleanup(); }} {TAG}: the found item is cleaned up{eol}"
write(P, s[:x.start()] + new + s[x.end():])
print(f'{N}: WorkOrderDataSource.ReturnObject cleans up the found item (1 site)')
