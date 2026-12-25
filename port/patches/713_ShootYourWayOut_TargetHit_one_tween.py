"""ShootYourWayOut.TargetHit: the right door gets one tween, and the callback goes on that tween (see port/REPAIRS.md #713).

The machine code (v200609, TargetHit 0x4edd29c) calls DOMove on the right door once (0x4edd344, 14 s) and SetEase once
(0x4edd350), keeps the tween (0x4edd360), reads its onComplete (0x4edd36c), combines it with the new callback
(0x4edd398), casts the result (0x4edd3a4..0x4edd3c8), and stores it back into the same tween (0x4edd3b4, or null at
0x4edd3cc): `tween.onComplete += callback`. The recovered C# evaluated the DOMove/SetEase chain again for the store,
so every hit started a second 14 s tween on the right door, the first without a callback and the second with it. The
tween is kept in a local, its onComplete is read from it, and the combined delegate is stored into it. Found by shape
inside TargetHit(): the one `X onComplete = d.DOMove(p, 14f).SetEase(e).onComplete;` read and the two stores of the
same chain's onComplete that follow it.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 713
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/ShootYourWayOut.cs'
if not os.path.exists(path(P)):
    print(f'{N}: ShootYourWayOut not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public void TargetHit\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: TargetHit() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
t = s[a:b]
rd = list(re.finditer(r'(?m)^(?P<i>\t+)(?P<ty>\w+) (?P<oc>\w+) = (?P<chain>\w+\.DOMove\(\w+, 14f\)\.SetEase\(Ease\.\w+\))\.onComplete;(?P<eol>\r?\n)', t))
if len(rd) != 1:
    raise SystemExit(f'{N}: the onComplete read of the 14 s door tween x{len(rd)} (expected 1)')
g = rd[0]
chain = re.escape(g['chain'])
stores = list(re.finditer(r'(?m)' + chain + r'\.onComplete = (?P<v>[^;\n]+);', t))
if len(stores) != 2 or stores[0].start() < g.end():
    raise SystemExit(f'{N}: stores into a second evaluation of the chain x{len(stores)} (expected 2 after the read)')
var = f'portDoorTween{N}'
for st in reversed(stores):
    t = t[:st.start()] + f'{var}.onComplete = {st["v"]}; {TAG}: into the same tween' + t[st.end():]
i, eol = g['i'], g['eol']
t = (t[:g.start()] + f'{i}var {var} = {g["chain"]}; {TAG}: one tween, kept{eol}'
     + f'{i}{g["ty"]} {g["oc"]} = {var}.onComplete; {TAG}: read from the kept tween{eol}' + t[g.end():])
s = s[:a] + t + s[b:]
write(P, s)
print(f'{N}: ShootYourWayOut.TargetHit keeps one right door tween (1 read, 2 stores)')
