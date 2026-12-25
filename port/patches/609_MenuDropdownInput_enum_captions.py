"""MenuDropdownInput.Setup: each enum setting's caption is its value's own name (see port/REPAIRS.md #609).

The machine code (v200609, Setup 0x4c65034) boxes each setting's value with its own type before System.Enum.ToString
(0x4c65374): the unit system, turn mode, teleport mode, and smooth move mode cases load four different type slots
(0xa406ef0, 0xa406ee8, 0xa406ee0, 0xa406ed8) with the setting's matching field. The recovered C# converts the unit
system, turn, and teleport values to the smooth move enum first, so their dropdowns showed the smooth move enum's names
for those numbers. Each of the three cases calls ToString on its own value; found by shape (a local of the smooth move
enum type assigned from a cast of another value, then its ToString), exactly three.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 609
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/MenuDropdownInput.cs'
if not os.path.exists(path(P)):
    print(f'{N}: MenuDropdownInput not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
rx = re.compile(r'(?m)^(?P<i>\t+)LocomotionController\.SmoothMoveMode (?P<v>\w+) = \(LocomotionController\.SmoothMoveMode\)(?P<src>\w+);\r?\n'
                r'(?P=i)string (?P<t>\w+) = (?P=v)\.ToString\(\);(?P<eol>\r?\n)')
ms = list(rx.finditer(s))
if len(ms) != 3:
    raise SystemExit(f'{N}: enum values converted to the smooth move enum x{len(ms)} (expected 3)')
for m in reversed(ms):
    new = f"{m['i']}string {m['t']} = {m['src']}.ToString(); {TAG}: the value's own enum name{m['eol']}"
    s = s[:m.start()] + new + s[m.end():]
write(P, s)
print(f'{N}: MenuDropdownInput.Setup names 3 enum values by their own types')
