"""Habrador Heap<T>.SortUp rebuilt from its shared machine code (see port/REPAIRS.md #863).

The machine code (v200609): MeshSimplification_QEM.Simplify calls the shared Heap<T> code (ctor 0x686a130, Add 0x686a188,
RemoveFirst 0x686a28c, UpdateItem 0x686a48c), and Add calls SortUp through the generic context (0x686a264) at 0x686a7cc.
SortUp tests the item for null, then loops: it reads the item's heap index (interface slot 0 of IHeapItem<T>,
0x686a80c..0x686a860), loads the items array and the element at (index - 1) / 2 (a signed division by two:
0x686a86c..0x686a894, with a bounds check), calls the item's CompareTo with that element (0x686a8b4..0x686a908), returns
when the result is below 1 (0x686a90c), and otherwise calls Swap with the item and that element (0x686a92c) and loops.
The interface lookups and class initialization checks around the calls are runtime plumbing. Rewind left the lookups as
placeholders, so SortUp threw on every call (and Add, UpdateItem with it). Only the QEM mesh simplification of the 3D
convex hull uses the heap, and no game code calls that hull (_ConvexHull.Iterative_3D has no callers), so a player saw
nothing. The body becomes the loop as the machine code has it, with the heap index read before the array (as in the
machine code); this replaces the line repair 062 had changed in it. Found by the SortUp(T) signature.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 863
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Habrador_Computational_Geometry/Heap_1.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Heap not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'(?m)^(?P<i>\t+)private (?:unsafe )?void SortUp\(T (?P<p>\w+)\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: SortUp(T) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
if '__Rewind.' not in body or not re.search(r'\bSwap\(' + re.escape(m['p']) + r', \w+\);', body):
    raise SystemExit(f'{N}: SortUp does not have the expected shape')
if not re.search(r'private void Swap\(T \w+, T \w+\)', s) or not re.search(r'private T\[\] items;', s):
    raise SystemExit(f'{N}: Swap(T, T) or the items field not found')
nl = '\r\n' if '\r\n' in s else '\n'
i, it = m['i'], m['p']
j, k = i + '\t', i + '\t\t'
new = (f'{{{nl}'
       f'{j}while (true) {TAG}: the shared machine code at 0x686a7cc{nl}'
       f'{j}{{{nl}'
       f'{k}int parentIndex = ({it}.HeapIndex - 1) / 2; {TAG}: read before the array{nl}'
       f'{k}T parentItem = items[parentIndex]; {TAG}{nl}'
       f'{k}if ({it}.CompareTo(parentItem) < 1) {TAG}{nl}'
       f'{k}{{{nl}'
       f'{k}\treturn; {TAG}{nl}'
       f'{k}}}{nl}'
       f'{k}Swap({it}, parentItem); {TAG}{nl}'
       f'{j}}}{nl}'
       f'{i}}}')
s = s[:a] + new + s[b:]
write(P, s)
print(f'{N}: Heap<T>.SortUp rebuilt (its placeholders replaced by the loop)')
