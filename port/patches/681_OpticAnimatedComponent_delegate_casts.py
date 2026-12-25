"""OpticAnimatedComponent.Awake and OnDestroy: each combined delegate is cast before it is stored (see port/REPAIRS.md #681).

The machine code (v200609, Awake 0x4e9630c, OnDestroy 0x4e96c24) casts every Delegate.Combine and Delegate.Remove
result to Action<int> with a checked cast: a non-null result goes through the class test (Awake 0x4e9646c, 0x4e964ec,
0x4e9656c, 0x4e965ec, 0x4e96694; OnDestroy 0x4e96cf8, 0x4e96da0, 0x4e96e34, 0x4e96ed4, 0x4e96f5c) and, when it fails,
to the InvalidCastException thrower (0x48ad2bc) before the event field is written. The recovered C# stored the result
through a soft cast first (null on a failed test) and only then threw on three of the five events, and on the
reflex sight's color event and the last intensity event it stored null with no throw at all. No player could see it:
combining or removing two Action<int> values always gives an Action<int> or null. Each soft cast in the two methods
becomes a checked cast, so a failed test throws before the store, as compiled; the leftover class tests after the
stores stay (they can no longer fail). Found by shape inside Awake and OnDestroy: each store of a Delegate result
local through a soft cast to Action<int>, five per method.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 681
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/OpticAnimatedComponent.cs'
if not os.path.exists(path(P)):
    print(f'{N}: OpticAnimatedComponent not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
rx = re.compile(r'(?m)^(?P<pre>\t+[\w.]+ = )(?P<o>obj\d*) as Action<int>;(?P<post>[^\r\n]*)$')
total = 0
for sig in (r'private void Awake\(\)\s*\{', r'private void OnDestroy\(\)\s*\{'):
    m = re.search(sig, s)
    if not m:
        raise SystemExit(f'{N}: {sig} not found')
    a, b = m.end() - 1, _block_end(s, m.end() - 1)
    body = s[a:b]
    ms = list(rx.finditer(body))
    if len(ms) != 5:
        raise SystemExit(f'{N}: soft casts of a Delegate result x{len(ms)} in {sig} (expected 5)')
    body = rx.sub(lambda g: f"{g['pre']}(Action<int>){g['o']};{g['post']} {TAG}: checked cast before the store", body)
    s = s[:a] + body + s[b:]
    total += len(ms)
write(P, s)
print(f'{N}: OpticAnimatedComponent.Awake and OnDestroy cast {total} delegate results before storing them')
