"""IMenuLinkableObject.EnumData.Init: the enum values are cast to int[], as in the machine code (see port/REPAIRS.md #668).

The machine code (v200609, EnumData.Init 0x4d7693c) passes a null GetEnumValues result through as null (0x4d76984),
and sends any other result through IsInst with the int[] class (0x4d7699c); a failed test branches to the
InvalidCastException thrower (0x4d769a0 -> 0x4d76a1c): a cast. The recovered C# used a type test that stores null
instead, so an enum whose underlying type is not int stored null and went on to the names where the Quest throws.
The test becomes a cast. Found by shape inside Init(): the one int[] type test of the GetEnumValues result.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
sys.path.append(os.path.join(os.getcwd(), 'port', 'patches'))
from _lib import read, write, path, _block_end

N = 668
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/IMenuLinkableObject.cs'
if not os.path.exists(path(P)):
    print(f'{N}: IMenuLinkableObject not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public class EnumData : Data\s*\{', s)
if not m:
    raise SystemExit(f'{N}: EnumData not found')
ca, cb = m.end() - 1, _block_end(s, m.end() - 1)
m = re.search(r'public void Init\(\)\s*\{', s[ca:cb])
if not m:
    raise SystemExit(f'{N}: EnumData.Init() not found')
a = ca + m.end() - 1
b = _block_end(s, a)
body = s[a:b]
rx = re.compile(r'(?m)^(?P<i>\t+)(?P<f>_enumValues) = (?P<v>\w+) as int\[\];(?P<eol>\r?\n)')
ms = list(rx.finditer(body))
if len(ms) != 1 or not re.search(r'Array ' + re.escape(ms[0]['v']) + r' = \w+\.GetEnumValues\(\);', body):
    raise SystemExit(f'{N}: the int[] type test of the enum values x{len(ms)} (expected 1)')
g = ms[0]
body = body[:g.start()] + f"{g['i']}{g['f']} = (int[]){g['v']}; {TAG}: a cast, as on Quest (0x4d769a0){g['eol']}" + body[g.end():]
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: IMenuLinkableObject.EnumData.Init casts the enum values (1)')
