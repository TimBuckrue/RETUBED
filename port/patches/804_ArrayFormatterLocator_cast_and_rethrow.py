"""ArrayFormatterLocator.TryGetFormatter casts the created formatter and rethrows with `throw;` (see port/REPAIRS.md #804).

The machine code (v200609, TryGetFormatter 0x8c21c48) has three tries, one per formatter kind (primitive array, array,
multi-dimensional array). In each, a non-null Activator.CreateInstance result goes through the IsInst helper
(0x8c21e00 / 0x8c21f30 / 0x8c22010) and a null answer goes to the InvalidCastException thrower (0x8c21e2c / 0x8c21f5c /
0x8c2203c): a castclass to IFormatter, where the recovered C# used `as`. Each catch (0x8c22104 / 0x8c221e0 / 0x8c222c4)
that does not take the weak fallback passes the exception on with the rethrow helper (0x8c2239c / 0x8c223a0,
Exception::Rethrow, the C# `throw;` that keeps the stack trace); the recovered C# jumped out of the catch to one
`throw` of the saved exception, which raises it anew and resets its stack trace. The formatter types always implement
IFormatter, so the cast cannot fail in the game; the rethrow only changed the stack trace text of a formatter creation
failure. Both are put back: the three casts, and `throw;` inside each catch in place of the jump (the shared throw at
the end of the method goes). Found by shape: in this TryGetFormatter, the three `as IFormatter` stores, the one label
whose only statement throws a saved exception, and the three jumps to it.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 804
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Sirenix.Serialization/Sirenix/Serialization/ArrayFormatterLocator.cs'
if not os.path.exists(path(P)):
    print(f'{N}: ArrayFormatterLocator not in this tree - nothing to do'); sys.exit(0)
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
if nc != 3:
    raise SystemExit(f'{N}: the `as IFormatter` stores x{nc} (expected 3)')
body = casts.sub(lambda g: f"{g['i']}{f} = (IFormatter){g['o']}; {TAG}: castclass", body)

lab = list(re.finditer(r'(?m)^(?P<i>\t+)(?P<L>IL_\w+):\r?\n(?P=i)throw (?P<e>\w+);\r?\n', body))
if len(lab) != 1:
    raise SystemExit(f'{N}: the shared throw label x{len(lab)} (expected 1)')
L = lab[0]['L']
body = body[:lab[0].start()] + body[lab[0].end():]
if re.search(r'\b' + L + r'\b(?!;)', body.replace(f'goto {L};', '')):
    raise SystemExit(f'{N}: {L} is used other than by its jumps')
jumps = re.compile(r'(?m)^(?P<i>\t+)goto ' + L + r';')
nj = len(jumps.findall(body))
if nj != 3:
    raise SystemExit(f'{N}: jumps to {L} x{nj} (expected 3)')
body = jumps.sub(lambda g: f"{g['i']}throw; {TAG}: rethrow inside the catch", body)
s = s[:b0] + body + s[b1:]
write(P, s)
print(f'{N}: ArrayFormatterLocator.TryGetFormatter {nc} casts and {nj} rethrows inside their catch')
