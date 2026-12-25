"""WeakQueueFormatter.DeserializeImplementation: the value is cast to ICollection before it is registered (see port/REPAIRS.md #820).

The machine code (v200609, DeserializeImplementation 0x8c34a20) passes the non-null created value to the instance-of
helper with the ICollection class (0x8c34c78) and sends a null answer to the invalid cast thrower (0x8c34c7c to
0x8c351d8) before RegisterReferenceID (0x8c34c94): a cast, inside the try. The recovered C# dropped the cast and
registered any object. The formatter is only built for Queue<T>-derived types, which are all collections, so no player
could see it. The conditional's non-null arm gets the cast; found by shape inside DeserializeImplementation: the one
local set from a null test of the value that gives null or the value itself.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 820
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Sirenix.Serialization/Sirenix/Serialization/WeakQueueFormatter.cs'
if not os.path.exists(path(P)):
    print(f'{N}: WeakQueueFormatter not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'protected override void DeserializeImplementation\(ref object (?P<v>\w+), IDataReader \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: DeserializeImplementation not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)object (?P<l>\w+) = \(\((?P<o>\w+) == null\) \? null : (?P=o)\);(?P<eol>\r?\n)')
ms = [x for x in rx.finditer(s, a, b) if x['o'] == m['v']]
if len(ms) != 1:
    raise SystemExit(f'{N}: the null test of the value x{len(ms)} (expected 1)')
x = ms[0]
new = f"{x['i']}object {x['l']} = (({x['o']} == null) ? null : (ICollection){x['o']}); {TAG}: a cast, as in the game{x['eol']}"
write(P, s[:x.start()] + new + s[x.end():])
print(f'{N}: WeakQueueFormatter.DeserializeImplementation casts the value to ICollection (1 site)')
