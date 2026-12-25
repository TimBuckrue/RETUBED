"""WeakSelfFormatterFormatter: both methods cast the value to ISelfFormatter (see port/REPAIRS.md #821).

The machine code (v200609, DeserializeImplementation 0x8c36590 and SerializeImplementation 0x8c36688) passes the
non-null value to the instance-of helper with the ISelfFormatter class (0x8c365e0, 0x8c366d8) and sends a null answer
to the invalid cast thrower (0x8c36670, 0x8c36764) before the interface call: a cast. The recovered C# used a type
test, so a value of another type would throw a NullReferenceException where the game throws an InvalidCastException.
The formatter is only built for ISelfFormatter types, so no player could see it. Each test becomes the cast; found by
shape inside each of the two methods: the one ISelfFormatter local set from a type test of the value.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 821
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Sirenix.Serialization/Sirenix/Serialization/WeakSelfFormatterFormatter.cs'
if not os.path.exists(path(P)):
    print(f'{N}: WeakSelfFormatterFormatter not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
rx = re.compile(r'(?m)^(?P<i>\t+)ISelfFormatter (?P<l>\w+) = (?P<o>\w+) as ISelfFormatter;(?P<eol>\r?\n)')
done = 0
for meth, io in (('DeserializeImplementation', 'IDataReader'), ('SerializeImplementation', 'IDataWriter')):
    m = re.search(r'protected override void ' + meth + r'\(ref object (?P<v>\w+), ' + io + r' \w+\)\s*\{', s)
    if not m:
        raise SystemExit(f'{N}: {meth} not found')
    a, b = m.end() - 1, _block_end(s, m.end() - 1)
    ms = [x for x in rx.finditer(s, a, b) if x['o'] == m['v']]
    if len(ms) != 1:
        raise SystemExit(f'{N}: the type test of the value in {meth} x{len(ms)} (expected 1)')
    x = ms[0]
    new = f"{x['i']}ISelfFormatter {x['l']} = (ISelfFormatter){x['o']}; {TAG}: a cast, as in the game{x['eol']}"
    s = s[:x.start()] + new + s[x.end():]
    done += 1
write(P, s)
print(f'{N}: WeakSelfFormatterFormatter casts the value to ISelfFormatter ({done} sites)')
