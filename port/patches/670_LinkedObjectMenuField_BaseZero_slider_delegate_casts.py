"""LinkedObjectMenuField_BaseZero: the slider delegates are cast, as in the machine code (see port/REPAIRS.md #670).

The machine code (v200609) sends each non-null Delegate.Combine result in Awake (0x4d6a7e0) and each Delegate.Remove
result in OnDestroy (0x4d6ad44) through IsInst with the Action<int> class, and a failed test branches to the
InvalidCastException thrower before the field store (Awake 0x4d6a88c/0x4d6a890 before the store at 0x4d6a898,
0x4d6a914/0x4d6a918, 0x4d6a99c/0x4d6a9a0; OnDestroy 0x4d6ae80/0x4d6ae84, 0x4d6af38/0x4d6af3c, 0x4d6aff0/0x4d6aff4):
casts, for all three sliders. The recovered C# stored a type test's result (null on a failure) before throwing, and
for the round slider never threw. Each store becomes a cast; the later type tests stay (they no longer change
anything). Unreachable in play: Combine and Remove of Action<int> values return that type or null. Found by shape
inside Awake() and OnDestroy(): the Action<int> type test stored into a slider's OnIndexChanged.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
sys.path.append(os.path.join(os.getcwd(), 'port', 'patches'))
from _lib import read, write, path, _block_end

N = 670
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/LinkedObjectMenuField_BaseZero.cs'
if not os.path.exists(path(P)):
    print(f'{N}: LinkedObjectMenuField_BaseZero not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
total = 0
for meth in ('Awake', 'OnDestroy'):
    m = re.search(r'private void ' + meth + r'\(\)\s*\{', s)
    if not m:
        raise SystemExit(f'{N}: {meth}() not found')
    a, b = m.end() - 1, _block_end(s, m.end() - 1)
    body = s[a:b]
    rx = re.compile(r'(?m)^(?P<i>\t+)(?P<f>_(?:range|gun|round)Slider\.OnIndexChanged) = (?P<v>\w+) as Action<int>;(?P<eol>\r?\n)')
    ms = list(rx.finditer(body))
    if len(ms) != 3:
        raise SystemExit(f'{N}: {meth}: the slider delegate type tests x{len(ms)} (expected 3)')
    for g in reversed(ms):
        body = body[:g.start()] + f"{g['i']}{g['f']} = (Action<int>){g['v']}; {TAG}: a cast, as on Quest{g['eol']}" + body[g.end():]
    s = s[:a] + body + s[b:]
    total += len(ms)
write(P, s)
print(f'{N}: LinkedObjectMenuField_BaseZero casts the slider delegates ({total})')
