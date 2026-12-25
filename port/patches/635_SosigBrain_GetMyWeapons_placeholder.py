"""SosigBrain.GetMyWeapons: the dead placeholder after the weapon scan is gone (see port/REPAIRS.md #635).

The machine code (v200609, GetMyWeapons 0x506979c) sets the loop's exit state to 6 on the only normal way out of the
scan (0x5069a98, after MoveNext returns false); the catch-all landing pad (0x5069b5c) sets it to 0 with the exception
held, and 0x5069b08 rethrows that exception before the state is tested (0x5069b0c / 0x5069b10). So the state is always
6 when the test runs and the method returns myWeapons (0x5069b18); the other arm of the test is never taken. The
recovered C# kept that arm as a placeholder that would throw if reached (a test of the exit state for neither 0 nor 6).
No player could reach it; it is removed together with the exit-state local that only it read, so the method returns
myWeapons after the scan as the machine code does. Found by shape inside GetMyWeapons(): the exit-state local declared
before the try, its one assignment of 6, and the test with the placeholder return; exactly one each.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 635
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/AI/SosigBrain.cs'
if not os.path.exists(path(P)):
    print(f'{N}: SosigBrain not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
ms = list(re.finditer(r'public List<SosigHoldable> GetMyWeapons\(\)\s*\{', s))
if len(ms) != 1:
    raise SystemExit(f'{N}: GetMyWeapons() x{len(ms)} (expected 1)')
a = ms[0].end() - 1
b = _block_end(s, a)
m = s[a:b]
test = list(re.finditer(r'(?m)^(?P<i>\t+)if \((?P<v>\w+) != 0 && (?P=v) != 6\)\n(?P=i)\{\n(?P=i)\treturn __Rewind\.Reference<List<SosigHoldable>>\(\w+\);\n(?P=i)\}\n', m))
if len(test) != 1:
    raise SystemExit(f'{N}: the placeholder test x{len(test)} (expected 1)')
t = test[0]
v = t['v']
decl = list(re.finditer(r'(?m)^\t+int ' + v + r';\n', m))
assign = list(re.finditer(r'(?m)^(?P<i>\t+)' + v + r' = 6;\n', m))
if len(decl) != 1 or len(assign) != 1 or len(re.findall(r'\b' + v + r'\b', m)) != 4:
    raise SystemExit(f'{N}: the exit-state local {v} does not have the expected shape')
d, asg = decl[0], assign[0]
# rebuild the body from the end so earlier offsets stay valid
parts = sorted([(d.start(), d.end(), ''),
                (asg.start(), asg.end(), ''),
                (t.start(), t.end(), f"{t['i']}{TAG}: the scan's exit state is always 6 here (0x5069b08..0x5069b18); the placeholder arm is gone\n")],
               reverse=True)
for st, en, rep in parts:
    m = m[:st] + rep + m[en:]
s = s[:a] + m + s[b:]
write(P, s)
print(f'{N}: SosigBrain.GetMyWeapons - placeholder arm and its exit-state local removed (1 site)')
