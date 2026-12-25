"""WeakColorBlockFormatter.SerializeImplementation: each color property is read once (see port/REPAIRS.md #817).

The machine code (v200609, SerializeImplementation 0x8c5cefc) makes one reflection GetValue call per color property
(PropertyInfo slot 30 at 0x8c5cfa0, 0x8c5d018, 0x8c5d080, 0x8c5d0e8), unboxes that one result, and writes its four
components (0x8c5cfd8..0x8c5cfec). The recovered C# rebuilt each color from four separate GetValue calls, one per
component: 16 reflection calls and boxed colors where the game makes 4. The written values are the same for the
ColorBlock's plain getters, so only the extra work differs. Each rebuilt color becomes the one unboxed read; found by
shape inside SerializeImplementation: a Color built from the r, g, b, and a of four reads of the same property, four
times.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 817
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Sirenix.Serialization/Sirenix/Serialization/WeakColorBlockFormatter.cs'
if not os.path.exists(path(P)):
    print(f'{N}: WeakColorBlockFormatter not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'protected override void SerializeImplementation\(ref object (?P<v>\w+), IDataWriter \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: SerializeImplementation not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
read_ = r'\(\(Color\)(?P=p)\.GetValue\((?P=v), null\)\)'
rx = re.compile(r'(?m)^(?P<i>\t+)Color (?P<c>\w+) = new Color\(\(\(Color\)(?P<p>\w+)\.GetValue\((?P<v>\w+), null\)\)\.r, '
                + read_ + r'\.g, ' + read_ + r'\.b, ' + read_ + r'\.a\);(?P<eol>\r?\n)')
ms = [x for x in rx.finditer(s, a, b) if x['v'] == m['v']]
if len(ms) != 4:
    raise SystemExit(f'{N}: the rebuilt colors x{len(ms)} (expected 4)')
for x in reversed(ms):
    new = f"{x['i']}Color {x['c']} = (Color){x['p']}.GetValue({x['v']}, null); {TAG}: one read per color, as in the game{x['eol']}"
    s = s[:x.start()] + new + s[x.end():]
write(P, s)
print(f'{N}: WeakColorBlockFormatter.SerializeImplementation reads each color once ({len(ms)} sites)')
