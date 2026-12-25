"""AILinkedComponent.Get<T>: the linked component is cast, not taken with 'as' (see port/REPAIRS.md #627).

The machine code of the shared Get<T> body (v200609, 0x5dbb564, reached from SosigHoldableComp.GetSosigHoldable
0x501c0d8) turns the object reference into the component (0x5dbb5a8), returns null for a null reference
(0x5dbb5d0), runs the IsInst helper against T (0x5dbb5dc), returns the result when it is not null (0x5dbb5e0), and
otherwise calls the InvalidCastException thrower (0x5dbb5ec): a castclass. The recovered C# used 'as', which returned
null for a live component of another type, so the caller went on with null where the Quest throws. The 'as' becomes a
cast. Found by shape: the one 'as T' return in Get<T>.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 627
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'FootlongAI/Footlong/AI/AILinkedComponent.cs'
if not os.path.exists(path(P)):
    print(f'{N}: AILinkedComponent not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public T Get<T>\(\) where T : Component\s*\{', s)
if not m:
    raise SystemExit(f'{N}: Get<T>() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)return (?P<v>\w+) as T;(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the as T return x{len(ms)} (expected 1)')
x = ms[0]
new = f"{x['i']}return (T){x['v']}; {TAG}: a cast, not 'as'{x['eol']}"
write(P, s[:x.start()] + new + s[x.end():])
print(f'{N}: AILinkedComponent.Get<T> casts the component (1 site)')
