"""ColumnSize.ToString returns the base ValueType text for an unknown column type (see port/REPAIRS.md #801).

The machine code (v200609, ToString 0x8bfb420) tests ColumnType against Pixel, Percent, and Auto (0x8bfb474..0x8bfb484);
any other value goes to 0x8bfb508, which boxes the struct (0x8bfb520) and makes a direct, non-virtual call to
System.ValueType::ToString (0x8bfb528): base.ToString(), the type's name. The recovered C# boxed the struct and called
ToString through the virtual slot, which dispatches back to ColumnSize.ToString itself, so an out-of-range ColumnType
recursed until the stack overflowed where the game returns the type name. Editor-side Odin attribute data; the base
call is put back. Found by shape: in ColumnSize.ToString, the copy of this into a local followed by the ToString call
on that local cast to ValueType.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 801
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Sirenix.OdinInspector.Attributes/Sirenix/OdinInspector/ColumnSize.cs'
if not os.path.exists(path(P)):
    print(f'{N}: ColumnSize not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public override string ToString\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: ToString not found')
b0, b1 = m.end() - 1, _block_end(s, m.end() - 1)
body = s[b0:b1]
rx = re.compile(r'(?m)^(?P<i>\t+)ColumnSize (?P<c>\w+) = this;\r?\n(?P=i)return \(\(ValueType\)(?P=c)\)\.ToString\(\);(?P<eol>\r?\n)')
ms = list(rx.finditer(body))
if len(ms) != 1:
    raise SystemExit(f'{N}: the boxed ToString call x{len(ms)} (expected 1)')
g = ms[0]
body = body[:g.start()] + f"{g['i']}return base.ToString(); {TAG}: non-virtual ValueType.ToString{g['eol']}" + body[g.end():]
s = s[:b0] + body + s[b1:]
write(P, s)
print(f'{N}: ColumnSize.ToString calls base.ToString for an unknown column type (1 site)')
