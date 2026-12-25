"""WeakListFormatter.DeserializeImplementation: the created list is cast to IList (see port/REPAIRS.md #819).

The machine code (v200609, DeserializeImplementation 0x8c30b2c) passes the non-null created value to the instance-of
helper with the IList class (0x8c30d60) and sends a null answer to the invalid cast thrower (0x8c30d68 to 0x8c312c0):
a cast, inside the try (the array is still exited in the finally). The recovered C# used a type test, which would go
on with a null list. The formatter is only built for types derived from List<T>, which are all lists, so no player
could see it. The test becomes the cast; found by shape inside DeserializeImplementation: the one IList local set from
a type test of the created object.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 819
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Sirenix.Serialization/Sirenix/Serialization/WeakListFormatter.cs'
if not os.path.exists(path(P)):
    print(f'{N}: WeakListFormatter not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'protected override void DeserializeImplementation\(ref object \w+, IDataReader \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: DeserializeImplementation not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)IList (?P<l>\w+) = (?P<o>\w+) as IList;(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the type test of the created list x{len(ms)} (expected 1)')
x = ms[0]
new = f"{x['i']}IList {x['l']} = (IList){x['o']}; {TAG}: a cast, as in the game{x['eol']}"
write(P, s[:x.start()] + new + s[x.end():])
print(f'{N}: WeakListFormatter.DeserializeImplementation casts the created list (1 site)')
