"""GoogleLanguages.GetPluralType: plural rule 8 tests n % 100 for 12 to 14 again (see port/REPAIRS.md #787).

The machine code (v200609, GetPluralType 0x86c3ae0) reaches rule 8 through its jump table at 0x86c3f04: when n % 10 is
2 to 4 it computes n % 100 - 15 (0x86c3f50..0x86c3f70) and enters the shared test (0x86c3f74 cmn #3, 0x86c3f80 csel),
which gives Few unless n % 100 is 12, 13, or 14 (Plural). Rule 6 sets the same value before the same test. The
recovered C# jumped to the shared test in rule 8 without setting the tested local, which stays 0, so it returned Few
for 12 to 14 too (Polish uses rule 8: the wrong plural form of a localized term). The local is now set to n % 100 - 15
before the jump. Found by shape: the switch case 8 of GetPluralType, whose one goto to the shared label follows a
last-digit test, and the label's test of the local that case 6 assigns.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 787
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'I2.Runtime/I2/Loc/GoogleLanguages.cs'
if not os.path.exists(path(P)):
    print(f'{N}: GoogleLanguages not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public static ePluralType GetPluralType\(string \w+, int (?P<n>\w+)\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: GetPluralType not found')
n = m['n']
b0 = m.end() - 1
b1 = _block_end(s, b0)
body = s[b0:b1]
lab = list(re.finditer(r'(?m)^[ \t]*(?P<L>IL_\w+):\r?\n[ \t]*\w+ = \(uint\)(?P<v>\w+) < 4294967293u;', body))
if len(lab) != 1:
    raise SystemExit(f'{N}: the shared plural test x{len(lab)} (expected 1)')
L, v = lab[0]['L'], lab[0]['v']
case6 = list(re.finditer(r'(?m)^[ \t]*' + re.escape(v) + r' = \w+ \+ -15;\r?\n[ \t]*goto ' + re.escape(L) + ';', body))
if len(case6) != 1:
    raise SystemExit(f'{N}: rule 6 assignment before {L} x{len(case6)} (expected 1)')
c8 = list(re.finditer(r'(?m)^[ \t]*case 8:\r?\n[ \t]*\{\r?\n[ \t]*long \w+ = ' + re.escape(n) + r' \* 1717986919L;\r?\n'
                      r'[ \t]*if \([^\n]*\)\r?\n[ \t]*\{\r?\n(?P<i>[ \t]*)goto ' + re.escape(L) + r';(?P<eol>\r?\n)', body))
if len(c8) != 1:
    raise SystemExit(f'{N}: case 8 goto {L} x{len(c8)} (expected 1)')
c = c8[0]
ins = f"{c['i']}{v} = {n} % 100 - 15; {TAG}: rule 8 tests n % 100 for 12 to 14{c['eol']}"
gs = c.start('i')
body = body[:gs] + ins + body[gs:]
s = s[:b0] + body + s[b1:]
write(P, s)
print(f'{N}: GoogleLanguages.GetPluralType rule 8 sets {v} before {L} (1 line)')
