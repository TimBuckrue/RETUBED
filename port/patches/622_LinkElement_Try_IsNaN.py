"""LinkElement.Try: the result is "the first measured width is not NaN" (see port/REPAIRS.md #622).

The machine code (v200609, Try 0x4a905a0) keeps the bits of the absolute first MeasureTextSize width in w23
(0x4a9063c..0x4a90644) and returns them compared unsigned below 0x7f800001 (0x4a90914..0x4a90930, cset lo): true
exactly when the width is not NaN. The recovered C# returned the negation of a compare with a NaN constant, which is
always true, so Action() never rescheduled itself when the text could not be measured yet (for example before the
element is in a panel) and the link overlay kept its unpositioned left and top until the line's next geometry change.
The return becomes the NaN test of the same local. Found by shape: the one return in Try that compares its local
with 0f / 0f.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 622
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'BrewedInk.MarkdownSupport/BrewedInk/MarkdownSupport/LinkElement.cs'
if not os.path.exists(path(P)):
    print(f'{N}: LinkElement not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private bool Try\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: Try() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)return !\((?P<v>\w+) >= 0f / 0f\);(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the return compared with NaN x{len(ms)} (expected 1)')
x = ms[0]
new = f"{x['i']}return !float.IsNaN({x['v']}); {TAG}: true unless the width is NaN{x['eol']}"
write(P, s[:x.start()] + new + s[x.end():])
print(f'{N}: LinkElement.Try returns the NaN test of the first width (1 site)')
