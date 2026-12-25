"""Example_LocalizedString.Start: the last two logs run, no placeholder throws (see port/REPAIRS.md #786).

The machine code (v200609, Start 0x86bdabc) builds the fifth LocalizedString ("Term3" with mRTL_MaxLineLength 20 and
mRTL_ConvertNumbers set, 0x86bdd08..0x86bdd54), logs it (0x86bdd68), and logs a plain copy of it (0x86bdd6c..0x86bdda0).
The bytes it moves on the way are the struct's padding and m_DontLocalizeParameters; nothing reads bits 24 to 55 of
the recovered packing local. The recovered C# filled those bits from a throwing placeholder, so Start threw before the
last two logs (the example component's debug output only). The placeholder statement and the method's note line are
removed; the packing of m_DontLocalizeParameters that the copy uses stays. Found by shape: the one placeholder in Start
that ORs an undefined value shifted by 24 into a long.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 786
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'I2.Runtime/I2/Loc/Example_LocalizedString.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Example_LocalizedString not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public void Start\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: Start not found')
b0 = m.end() - 1
b1 = _block_end(s, b0)
body = s[b0:b1]
op = list(re.finditer(r'(?m)^[ \t]*(?P<n>\w+) = \((?P=n) & -?\d+L\) \| \(long\)\(\(\(ulong\)\(uint\)__Rewind\.Opaque<int>\("__undefined\(\)"\) & 0xFFFFFFFFuL\) << 24\);[ \t]*\r?\n'
                      r'(?P<next>[ \t]*(?P=n) = [^\n]*;)(?=[ \t]*\r?\n)', body))
if len(op) != 1:
    raise SystemExit(f'{N}: the placeholder statement x{len(op)} (expected 1)')
o = op[0]
body = body[:o.start()] + o['next'] + f' {TAG}: the placeholder before this line removed' + body[o.end():]
if '__Rewind.Opaque' in body or '__Rewind.Effect' in body or '__Rewind.Reference' in body:
    raise SystemExit(f'{N}: another placeholder is left in Start')
notes = list(re.finditer(r'(?m)^[ \t]*__Rewind\.Note\("[^"\n]*"\);[ \t]*\r?\n', body))
if len(notes) != 1:
    raise SystemExit(f'{N}: the note line x{len(notes)} (expected 1)')
body = body[:notes[0].start()] + body[notes[0].end():]
s = s[:b0] + body + s[b1:]
write(P, s)
print(f'{N}: Example_LocalizedString.Start: 1 placeholder and its note removed')
