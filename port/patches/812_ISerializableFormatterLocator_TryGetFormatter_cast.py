"""ISerializableFormatterLocator.TryGetFormatter: the created formatter is cast, not tested (see port/REPAIRS.md #812).

The machine code (v200609, TryGetFormatter 0x8c27acc) passes a non-null Activator.CreateInstance result to the
instance-of helper with the IFormatter class (0x8c27c3c) and sends a null answer to the invalid cast thrower
(0x8c27c60..0x8c27c68): a cast, inside the try, so a failure reaches the catch and is rethrown (it is not an
ExecutionEngineException). The recovered C# used a type test, which would set the formatter to null and report
success. The created type is always the serializable formatter, which implements IFormatter, so no player could see
it. The test becomes the cast; found by shape inside TryGetFormatter: the one formatter store from a type test of the
created object.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 812
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Sirenix.Serialization/Sirenix/Serialization/ISerializableFormatterLocator.cs'
if not os.path.exists(path(P)):
    print(f'{N}: ISerializableFormatterLocator not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public bool TryGetFormatter\(Type \w+, FormatterLocationStep \w+, ISerializationPolicy \w+, bool \w+, out IFormatter (?P<f>\w+)\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: TryGetFormatter not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)(?P<f>\w+) = (?P<o>\w+) as IFormatter;(?P<eol>\r?\n)')
ms = [x for x in rx.finditer(s, a, b) if x['f'] == m['f']]
if len(ms) != 1:
    raise SystemExit(f'{N}: the type test of the created formatter x{len(ms)} (expected 1)')
x = ms[0]
new = f"{x['i']}{x['f']} = (IFormatter){x['o']}; {TAG}: a cast, as in the game{x['eol']}"
write(P, s[:x.start()] + new + s[x.end():])
print(f'{N}: ISerializableFormatterLocator.TryGetFormatter casts the created formatter (1 site)')
