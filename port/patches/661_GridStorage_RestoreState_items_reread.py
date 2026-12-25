"""GridStorage.RestoreState: the saved items list is read again after every item (see port/REPAIRS.md #661).

The machine code (v200609, RestoreState 0x4cca934) ends every path of an item at 0x4ccaaf4: the null item, the
outside-grid and overlap warnings, the missing contents, the destroyed storable, the stored item, and the catch
(0x4ccadbc). There it reads state.items again, throws a null reference when it is null (0x4ccaafc, 0x4ccade8, outside
the try), and takes the next count and item from that list (0x4ccaa58, 0x4ccaa6c). The recovered C# read it again only
on the outside-grid path and after the catch; the other paths continued with the list read before. They differ only
when the list is replaced during the restore. The read moves into the loop's step, so every path takes it, and the
read after the try / catch goes. Found by shape inside RestoreState: the for loop over the list local and the one
read of state.items into that local at the end of the loop body.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 661
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/GridStorage.cs'
if not os.path.exists(path(P)):
    print(f'{N}: GridStorage not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public void RestoreState\(SavedState (?P<st>\w+)\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: RestoreState(SavedState) not found')
st = m['st']
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
fr = re.compile(r'(?m)^(?P<i>\t+)for \(int (?P<k>\w+) = 0; (?P<l>\w+)\.Count > (?P=k); (?P=k)\+\+\)(?P<eol>\r?\n)')
fs = list(fr.finditer(body))
if len(fs) != 1:
    raise SystemExit(f'{N}: the item loop x{len(fs)} (expected 1)')
f = fs[0]
o = body.index('{', f.end())
e = _block_end(body, o)
rr = re.compile(r'(?m)^\t+' + f['l'] + r' = ' + st + r'\.items;\r?\n')
rs = list(rr.finditer(body, o, e))
if len(rs) != 1 or rs[0].end() != body.rfind('\n', o, e - 1) + 1:
    raise SystemExit(f'{N}: the list read at the end of the loop body x{len(rs)} (expected 1, last)')
i, k, l, eol = f['i'], f['k'], f['l'], f['eol']
body = body[:rs[0].start()] + body[rs[0].end():]
body = (body[:f.start()] + f'{i}for (int {k} = 0; {l}.Count > {k}; {k}++, {l} = {st}.items) {TAG}: the list read again after every item{eol}'
        + body[f.end():])
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: GridStorage.RestoreState reads the saved items again after every item')
