"""ColorBlockFormatterLocator.TryGetFormatter casts the created formatter to IFormatter (see port/REPAIRS.md #805).

The machine code (v200609, TryGetFormatter 0x8c5c7c0) sends a non-null Activator.CreateInstance result (0x8c5c8f4)
through the IsInst helper (0x8c5c914) and a null answer to the InvalidCastException thrower (0x8c5c940), inside the
try: a castclass, where the recovered C# used `as` (which would store null and return true). The created type,
ColorBlockFormatter<T>, always implements IFormatter, so no player could see it; the cast is put back so the code
matches. Found by shape: in this TryGetFormatter, the one `as IFormatter` store to the out parameter.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 805
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Sirenix.Serialization/Sirenix/Serialization/ColorBlockFormatterLocator.cs'
if not os.path.exists(path(P)):
    print(f'{N}: ColorBlockFormatterLocator not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public bool TryGetFormatter\(Type \w+, FormatterLocationStep \w+, ISerializationPolicy \w+, bool \w+, out IFormatter (?P<f>\w+)\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: TryGetFormatter not found')
f = m['f']
b0, b1 = m.end() - 1, _block_end(s, m.end() - 1)
body = s[b0:b1]
casts = re.compile(r'(?m)^(?P<i>\t+)' + f + r' = (?P<o>\w+) as IFormatter;')
nc = len(casts.findall(body))
if nc != 1:
    raise SystemExit(f'{N}: the `as IFormatter` store x{nc} (expected 1)')
body = casts.sub(lambda g: f"{g['i']}{f} = (IFormatter){g['o']}; {TAG}: castclass", body)
s = s[:b0] + body + s[b1:]
write(P, s)
print(f'{N}: ColorBlockFormatterLocator.TryGetFormatter casts the created formatter (1 site)')
