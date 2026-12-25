"""ResponsiveButtonGroupAttribute.CombineValuesWith returns early only for a null other (see port/REPAIRS.md #802).

The machine code (v200609, CombineValuesWith 0x8bfe718) returns early only when the parameter itself is null
(0x8bfe748). For a non-null parameter it runs the `as` type test (0x8bfe754..0x8bfe77c) and, when that fails, goes
straight to the NullReferenceException thrower (0x8bfe7d0): the cast result is read without a null test of its own.
Repair 140 wrote the early return on the `as` result, so a non-null attribute of another group type returned silently
where the game throws. PropertyGroupAttribute.Combine only calls this method with an attribute of the same type, and
the attribute is editor-only, so no player could see it; the test is put back on the parameter. Repair 140's merge
rules are unchanged. Found by shape: in this CombineValuesWith, the `as` local and the null test right after it.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 802
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Sirenix.OdinInspector.Attributes/Sirenix/OdinInspector/ResponsiveButtonGroupAttribute.cs'
if not os.path.exists(path(P)):
    print(f'{N}: ResponsiveButtonGroupAttribute not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'protected override void CombineValuesWith\(PropertyGroupAttribute (?P<o>\w+)\)[^\n]*\n\s*\{', s)
if not m:
    raise SystemExit(f'{N}: CombineValuesWith not found')
o = m['o']
b0, b1 = m.end() - 1, _block_end(s, m.end() - 1)
body = s[b0:b1]
rx = re.compile(r'(?m)^(?P<i>\t+)ResponsiveButtonGroupAttribute (?P<a>\w+) = ' + o + r' as ResponsiveButtonGroupAttribute;(?P<e1>\r?\n)'
                r'(?P=i)if \((?P=a) == null\)(?P<eol>\r?\n)')
ms = list(rx.finditer(body))
if len(ms) != 1:
    raise SystemExit(f'{N}: the null test x{len(ms)} (expected 1)')
g = ms[0]
new = (f"{g['i']}ResponsiveButtonGroupAttribute {g['a']} = {o} as ResponsiveButtonGroupAttribute;{g['e1']}"
       f"{g['i']}if ({o} == null) {TAG}: only a null parameter returns early{g['eol']}")
body = body[:g.start()] + new + body[g.end():]
s = s[:b0] + body + s[b1:]
write(P, s)
print(f'{N}: ResponsiveButtonGroupAttribute.CombineValuesWith tests the parameter for null (1 site)')
