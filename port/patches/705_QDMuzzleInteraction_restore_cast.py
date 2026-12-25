"""QDMuzzleInteraction: RestoreState casts the saved state first, Awake casts the combined OnShot (see port/REPAIRS.md #705).

RestoreState (v200609, ISavableState.RestoreState 0x4cbff2c) casts the saved state to the suppressor's SavedState
before anything else: a non-null state goes through the inline class test at 0x4cbff6c..0x4cbff90, whose failure
raises InvalidCastException (0x4cbffe4), and only then is hasThreadedComponent read (0x4cbff94). A null state with
hasThreadedComponent set reaches the NullReferenceException thrower (0x4cbffcc..0x4cbffe8), because the turns are read
from the null state. The recovered C# tested the state for null together with hasThreadedComponent and cast only inside
the branch, so a missing or mismatched saved state was skipped silently where the game throws. The cast now comes
first, then the hasThreadedComponent test, and the turns are read from the cast state.

Awake (0x4cbf00c) stores the Delegate.Combine result of the device's OnShot and this handler through a castclass
(IsInst at 0x4cbf0bc, InvalidCastException at 0x4cbf0e8); the recovered C# used `as`. The store now casts. Combine of
two delegates of one type cannot produce another type, so this second repair changes no reachable state.

Found by shape: inside RestoreState(SaveStateContext, SavedStateBase), the one null test of the state paired with
hasThreadedComponent and the one cast of the state that reads its turns; inside Awake, the one OnShot store with `as`.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 705
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/QDMuzzleInteraction.cs'
if not os.path.exists(path(P)):
    print(f'{N}: QDMuzzleInteraction not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)


def body(sig):
    ms = list(re.finditer(sig, s))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {sig} x{len(ms)} (expected 1)')
    a = ms[0].end() - 1
    return ms[0], a, _block_end(s, a)


# RestoreState: the cast first, then the hasThreadedComponent test
m, a, b = body(r'void ISavableState\.RestoreState\(SaveStateContext \w+, SavedStateBase (?P<o>\w+)\)\s*\{')
o = m['o']
t = s[a:b]
ifs = list(re.finditer(r'(?m)^(?P<i>\t+)if \(' + o + r' != null && (?P<f>hasThreadedComponent)\)(?P<eol>\r?\n)', t))
casts = list(re.finditer(r'\(\((?P<ty>\w+)\)' + o + r'\)\.ThreadedTurns', t))
if len(ifs) != 1 or len(casts) != 1 or casts[0].start() < ifs[0].end():
    raise SystemExit(f'{N}: RestoreState: null test x{len(ifs)}, cast x{len(casts)} (expected 1 each, cast inside)')
i, eol, ty = ifs[0]['i'], ifs[0]['eol'], casts[0]['ty']
var = f'portState{N}'
c = casts[0]
line_end = t.index('\n', c.end())
line_end = line_end - 1 if t[line_end - 1] == '\r' else line_end
t = t[:c.start()] + var + '.ThreadedTurns' + t[c.end():line_end] + f' {TAG}: read from the cast state' + t[line_end:]
f = ifs[0]
t = (t[:f.start()] + f'{i}{ty} {var} = ({ty}){o}; {TAG}: cast before the hasThreadedComponent test{eol}'
     f'{i}if ({f["f"]}) {TAG}: a null state throws on the turns read{eol}' + t[f.end():])
s = s[:a] + t + s[b:]

# Awake: the combined OnShot delegate is cast, not `as`
m, a, b = body(r'private void Awake\(\)\s*\{')
t = s[a:b]
st = list(re.finditer(r'(?P<lhs>\w+\.OnShot) = (?P<v>\w+) as (?P<ty>Action<Barrel>);', t))
if len(st) != 1:
    raise SystemExit(f'{N}: Awake: OnShot store with as x{len(st)} (expected 1)')
g = st[0]
t = t[:g.start()] + f'{g["lhs"]} = ({g["ty"]}){g["v"]}; {TAG}: castclass' + t[g.end():]
s = s[:a] + t + s[b:]
write(P, s)
print(f'{N}: QDMuzzleInteraction.RestoreState casts first (1 site), Awake casts the combined OnShot (1 site)')
