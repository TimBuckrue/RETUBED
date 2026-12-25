"""MagazinePalming: the compound body delegates are cast, and the hand is read before the handedness test (see port/REPAIRS.md #672).

The machine code (v200609):
- Awake (0x4e7821c) and OnDestroy (0x4e7859c) send each non-null Delegate.Combine or Delegate.Remove result through
  IsInst with the Action<CompoundRigidbody> class, and a failed test branches to the InvalidCastException thrower
  before the field store (Awake 0x4e78310, 0x4e783a0, 0x4e78430 before the stores at 0x4e78318, 0x4e783a8, 0x4e78438;
  OnDestroy 0x4e786c4, 0x4e78754, 0x4e787e4 before 0x4e786cc, 0x4e7875c, 0x4e787ec): casts, for all three delegates.
  The recovered C# stored a type test's result (null on a failure) before throwing, and for OnCompoundBodyChanged
  never threw. Each store becomes a cast; the later type tests stay (they no longer change anything). Unreachable in
  play: Combine and Remove of delegates of one type return that type or null.
- CheckForPalmableMagazine (0x4e7ac80) null-checks the hand (0x4e7ae24) right after the interaction index's bounds
  check and before the interaction's handedness is tested (0x4e7ae3c/0x4e7ae40): the inlined compatible-hand test
  evaluates the hand's XR hand first. The C# read it only for a handedness other than None. The read moves before the
  handedness local (unreachable today: the only caller passes a hand it has already dereferenced).

Found by shape: inside Awake() and OnDestroy(), the Action<CompoundRigidbody> type test stored into a field of the
magazine's VirtualRigidbody; inside CheckForPalmableMagazine, the hand's xrHand local inside the handedness None test.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
sys.path.append(os.path.join(os.getcwd(), 'port', 'patches'))
from _lib import read, write, path, _block_end

N = 672
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/MagazinePalming.cs'
if not os.path.exists(path(P)):
    print(f'{N}: MagazinePalming not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)

# 1. the delegate casts
casts = 0
for meth in ('Awake', 'OnDestroy'):
    m = re.search(r'private void ' + meth + r'\(\)\s*\{', s)
    if not m:
        raise SystemExit(f'{N}: {meth}() not found')
    a, b = m.end() - 1, _block_end(s, m.end() - 1)
    body = s[a:b]
    rx = re.compile(r'(?m)^(?P<i>\t+)(?P<f>_magazine\.VirtualRigidbody\.\w+) = (?P<v>\w+) as Action<CompoundRigidbody>;(?P<eol>\r?\n)')
    ms = list(rx.finditer(body))
    if len(ms) != 3:
        raise SystemExit(f'{N}: {meth}: the compound body delegate type tests x{len(ms)} (expected 3)')
    for g in reversed(ms):
        body = body[:g.start()] + f"{g['i']}{g['f']} = (Action<CompoundRigidbody>){g['v']}; {TAG}: a cast, as on Quest{g['eol']}" + body[g.end():]
    s = s[:a] + body + s[b:]
    casts += len(ms)

# 2. CheckForPalmableMagazine: the hand's XR hand read before the handedness test
m = re.search(r'private bool CheckForPalmableMagazine\(HashSet<MagazinePalming> \w+, InteractionHand (?P<h>\w+), [^)]*\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: CheckForPalmableMagazine not found')
hand = m['h']
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
rx = re.compile(r'(?m)^(?P<i>\t+)(?P<il>MagPalmInteraction (?P<mi>\w+) = _magPalmingInteractions\[\w+\];)\r?\n'
                r'(?P=i)Player\.Handedness (?P<hd>\w+) = (?P=mi)\._handedness;\r?\n'
                r'(?P=i)if \((?P=hd) != Player\.Handedness\.None\)\r?\n(?P=i)\{\r?\n'
                r'(?P<xl>(?P=i)\tInput\.XRHand (?P<x>\w+) = ' + re.escape(hand) + r'\.xrHand;\r?\n)')
ms = list(rx.finditer(body))
if len(ms) != 1:
    raise SystemExit(f'{N}: the xrHand read inside the handedness test x{len(ms)} (expected 1)')
g = ms[0]
if len(re.findall(r'XRHand \w+ =', body)) != 1:
    raise SystemExit(f'{N}: another XRHand local in CheckForPalmableMagazine')
i = g['i']
eol = '\r\n' if g['xl'].endswith('\r\n') else '\n'
body = body[:g.start('xl')] + body[g.end('xl'):]
ins = g.end('il') + len(eol)
body = body[:ins] + f"{i}Input.XRHand {g['x']} = {hand}.xrHand; {TAG}: read before the handedness test, as on Quest (0x4e7ae24){eol}" + body[ins:]
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: MagazinePalming casts the compound body delegates ({casts}), reads the hand before the handedness test (1)')
