"""Math.GetTrajectoryWithAngle: the fallback runs when either speed term is NaN, as in the machine code (see port/REPAIRS.md #673).

The machine code (v200609, GetTrajectoryWithAngle 0x4e14f78) masks the sign off both computed terms and compares the
first with the infinity bit pattern (0x4e15064..0x4e15070, unsigned lower or same) and the second, through a
conditional compare, with the pattern just above infinity (0x4e15074..0x4e15080); it keeps the computed values only
when neither is NaN (0x4e15084) and otherwise loads the 4.2 fallback into both (0x4e15088..0x4e15090). The recovered
C# compared the second term with a NaN constant, a test that is always true, so it fell back only on a NaN first term:
with an angle of exactly 0 and an infinite first term (a zero or tiny height term), the Quest returned the fallback and
the PC an infinite or NaN trajectory. The test is written as two NaN tests. Found by shape inside the overload with a
prediction velocity: the fallback test of the two terms before the 4.2 assignments.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
sys.path.append(os.path.join(os.getcwd(), 'port', 'patches'))
from _lib import read, write, path, _block_end

N = 673
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/Math.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Math not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public static void GetTrajectoryWithAngle\(Vector3 \w+, Vector3 \w+, float \w+, Vector3 \w+, out Vector3 \w+, Vector3 \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: GetTrajectoryWithAngle with a prediction velocity not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
rx = re.compile(r'(?m)^(?P<i>\t+)if \(!\(\((?:System\.)?Math(?:F)?\.Abs\((?P<x>\w+)\) <= 1f / 0f\) & !\((?:System\.)?Math(?:F)?\.Abs\((?P<y>\w+)\) >= 0f / 0f\)\)\)(?P<eol>\r?\n)'
                r'(?=(?P=i)\{\r?\n(?P=i)\t\w+ = 4\.2f;)')
ms = list(rx.finditer(body))
if len(ms) != 1:
    raise SystemExit(f'{N}: the fallback test x{len(ms)} (expected 1)')
g = ms[0]
body = body[:g.start()] + f"{g['i']}if (float.IsNaN({g['x']}) || float.IsNaN({g['y']})) {TAG}: either term NaN, as on Quest (0x4e15064..0x4e15084){g['eol']}" + body[g.end():]
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: Math.GetTrajectoryWithAngle falls back when either term is NaN (1)')
