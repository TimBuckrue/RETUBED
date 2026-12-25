"""ArchitectureInfo.SetRuntimePlatform computes the platform bit for platforms up to 19 too (see port/REPAIRS.md #803).

The machine code (v200609, SetRuntimePlatform 0x8c3a77c) has two whitelist tests: platforms above 19 (up to 30) shift
1 by the platform and test it against 0x4A000000 (0x8c3a83c..0x8c3a848), and platforms 0 to 19 other than 1 and 2 shift
1 by the platform (0x8c3a860 / 0x8c3a868) and test it against 0xE2600 (0x8c3a870 / 0x8c3a874); a set bit runs the
unaligned memory read test and can enable both unaligned read flags. The recovered C# set only the mask in the second
branch and left the shifted bit at its initial zero, so platforms 9, 10, 13, 17, 18, and 19 always took the
non-white-listed path (both flags false and the non-white-listed log line). The Windows player (2) takes the separate
1-or-2 test and was not affected; a Linux player build would be. The shift is put back. Found by shape: in
SetRuntimePlatform, the shift of 1 by the platform in the first branch and the 19 test whose block only sets the mask.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 803
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Sirenix.Serialization/Sirenix/Serialization/ArchitectureInfo.cs'
if not os.path.exists(path(P)):
    print(f'{N}: ArchitectureInfo not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'static void SetRuntimePlatform\(RuntimePlatform (?P<p>\w+)\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: SetRuntimePlatform not found')
p = m['p']
b0, b1 = m.end() - 1, _block_end(s, m.end() - 1)
body = s[b0:b1]
shifts = list(re.finditer(r'(?P<n>\w+) = 1 << \(int\)' + p + r';', body))
if len(shifts) != 1:
    raise SystemExit(f'{N}: the platform shift x{len(shifts)} (expected 1)')
n = shifts[0]['n']
rx = re.compile(r'(?m)^(?P<i>\t+)if \(19u >= \(uint\)' + p + r'\)\r?\n(?P=i)\{(?P<eol>\r?\n)(?P<j>\t+)(?P<n2>\w+) = 927232;\r?\n')
ms = list(rx.finditer(body))
if len(ms) != 1:
    raise SystemExit(f'{N}: the 19 test x{len(ms)} (expected 1)')
g = ms[0]
if n == g['n2']:
    raise SystemExit(f'{N}: the shift and the mask share a local')
ins = f"{g['j']}{n} = 1 << (int){p}; {TAG}: the platform bit tested against 0xE2600{g['eol']}"
at = g.start('j')
body = body[:at] + ins + body[at:]
s = s[:b0] + body + s[b1:]
write(P, s)
print(f'{N}: ArchitectureInfo.SetRuntimePlatform shifts the platform bit for platforms up to 19 (1 site)')
