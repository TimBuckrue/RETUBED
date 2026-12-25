"""WeakGenericCollectionFormatter.SerializeImplementation: the value is cast to IEnumerable (see port/REPAIRS.md #818).

The machine code (v200609, SerializeImplementation 0x8c2f16c) passes the non-null value to the instance-of helper with
the IEnumerable class (0x8c2f2b4) and sends a null answer to the invalid cast thrower (0x8c2f560..0x8c2f568) before it
asks for the enumerator: a cast. The recovered C# used a type test, so a value that is not enumerable would throw a
NullReferenceException at the enumerator call where the game throws an InvalidCastException. The formatter is only
built for generic collection types, which are all enumerable, so no player could see it. The test becomes the cast;
found by shape inside SerializeImplementation: the one IEnumerable local set from a type test of the value.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 818
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Sirenix.Serialization/Sirenix/Serialization/WeakGenericCollectionFormatter.cs'
if not os.path.exists(path(P)):
    print(f'{N}: WeakGenericCollectionFormatter not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'protected override void SerializeImplementation\(ref object (?P<v>\w+), IDataWriter \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: SerializeImplementation not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)IEnumerable (?P<e>\w+) = (?P<o>\w+) as IEnumerable;(?P<eol>\r?\n)')
ms = [x for x in rx.finditer(s, a, b) if x['o'] == m['v']]
if len(ms) != 1:
    raise SystemExit(f'{N}: the type test of the value x{len(ms)} (expected 1)')
x = ms[0]
new = f"{x['i']}IEnumerable {x['e']} = (IEnumerable){x['o']}; {TAG}: a cast, as in the game{x['eol']}"
write(P, s[:x.start()] + new + s[x.end():])
print(f'{N}: WeakGenericCollectionFormatter.SerializeImplementation casts the value (1 site)')
