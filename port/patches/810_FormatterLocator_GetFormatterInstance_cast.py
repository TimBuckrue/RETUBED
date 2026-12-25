"""FormatterLocator.GetFormatterInstance: the created formatter is cast, not tested (see port/REPAIRS.md #810).

The machine code (v200609, GetFormatterInstance 0x8c264e8) passes a non-null Activator.CreateInstance result to the
instance-of helper with the IFormatter class (0x8c265b4) and sends a null answer to the invalid cast thrower
(0x8c265c8): a cast. The throw lies inside the try, so the catch logs "Exception was thrown while instantiating
formatter" and nothing is cached (the cache add at 0x8c26608 is skipped), so a later call tries again. The recovered
C# used a type test, which gives null silently and caches the null. Every type that reaches this method comes from
FormatterInfos, which only admits IFormatter<T> implementations, so no player could see it. The test becomes the cast;
found by shape inside GetFormatterInstance(Type): the one IFormatter local set from a type test of the created object.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 810
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Sirenix.Serialization/Sirenix/Serialization/FormatterLocator.cs'
if not os.path.exists(path(P)):
    print(f'{N}: FormatterLocator not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private static IFormatter GetFormatterInstance\(Type \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: GetFormatterInstance(Type) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)IFormatter (?P<f>\w+) = (?P<o>\w+) as IFormatter;(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the type test of the created formatter x{len(ms)} (expected 1)')
x = ms[0]
new = f"{x['i']}IFormatter {x['f']} = (IFormatter){x['o']}; {TAG}: a cast, as in the game{x['eol']}"
write(P, s[:x.start()] + new + s[x.end():])
print(f'{N}: FormatterLocator.GetFormatterInstance casts the created formatter (1 site)')
