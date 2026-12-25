"""StringObfucator.XoREncode reads the password's length before the empty-input test (see port/REPAIRS.md #799).

The machine code (v200609, XoREncode 0x86ecee8) loads StringObfuscatorPassword (0x86ecf40), converts the input
(0x86ecf44) and null-checks the password (0x86ecf4c, the NullReferenceException thrower) on every path, before it
tests the input's length (0x86ecf58 / 0x86ecf5c skip the loop for an empty input); the password's length is the loop's
divisor (0x86ecf60). The recovered C# read the password's length only inside the non-empty branch, so a null password
with an empty input returned an empty string where the game throws inside the try and returns null. The static is set
by the class constructor and never cleared, so no player could see it; the order is put back so the code matches.
The length read moves ahead of the input length test. Found by shape: in XoREncode, the input length local, its
`>= 1` test, and the password length local that opens that branch.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 799
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'I2.Runtime/I2/Loc/StringObfucator.cs'
if not os.path.exists(path(P)):
    print(f'{N}: StringObfucator not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private static string XoREncode\(string \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: XoREncode not found')
b0, b1 = m.end() - 1, _block_end(s, m.end() - 1)
body = s[b0:b1]
rx = re.compile(r'(?m)^(?P<i>\t+)int (?P<n>\w+) = (?P<a>\w+)\.Length;(?P<e1>\r?\n)'
                r'(?P=i)if \((?P=n) >= 1\)\r?\n(?P=i)\{\r?\n'
                r'\t+ulong (?P<p>\w+) = \(uint\)(?P<pw>\w+)\.Length;\r?\n')
ms = list(rx.finditer(body))
if len(ms) != 1:
    raise SystemExit(f'{N}: the length test x{len(ms)} (expected 1)')
g = ms[0]
e = g['e1']
new = (f"{g['i']}ulong {g['p']} = (uint){g['pw']}.Length; {TAG}: the password is read before the empty-input test{e}"
       f"{g['i']}int {g['n']} = {g['a']}.Length;{e}"
       f"{g['i']}if ({g['n']} >= 1){e}{g['i']}{{{e}")
body = body[:g.start()] + new + body[g.end():]
s = s[:b0] + body + s[b1:]
write(P, s)
print(f'{N}: StringObfucator.XoREncode reads the password length before the empty-input test (1 site)')
