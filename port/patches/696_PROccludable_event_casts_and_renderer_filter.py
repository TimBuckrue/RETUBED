"""PROccludable: the visibility event's casts, and the child renderer filter without a null guard (see port/REPAIRS.md #696).

1. add_OnVisibilityChanged (v200609, 0x50052a0) and remove_OnVisibilityChanged (0x5005350) cast the result of
   Delegate.Combine / Delegate.Remove with a cast that throws (IsInst at 0x5005304 / 0x50053b4, a null result on a
   non-null object goes to the InvalidCastException thrower at 0x500534c / 0x50053fc). The recovered C# used `as`,
   which would store null instead. Both delegates are Action<bool>, so the result is always one or null and no run
   can tell them apart; the casts are put back as the machine code has them.
2. The renderer filter lambda of GetRenderersFromChildren (<>c__DisplayClass20_0.<GetRenderersFromChildren>b__1,
   0x50059d4) tests a null renderer only as part of the ParticleSystemRenderer test (0x5005a70): with includeInactive
   false a null renderer goes to the NullReferenceException thrower (0x5005aac -> 0x5005b10), with it true to the
   child occludable test. The recovered C# added a reference guard that sent a null renderer to the child test in both
   cases. The guard is removed. The filter only sees the GetComponentsInChildren array, which holds no null
   references, so the game cannot tell either.

Found by shape: the one `obj as Action<bool>` in each accessor of the OnVisibilityChanged event, and in
GetRenderersFromChildren the one test of a Renderer local against null joined to the ParticleSystemRenderer test.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 696
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/PROcclusion/PROccludable.cs'
if not os.path.exists(path(P)):
    print(f'{N}: PROccludable not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)

# 1. the event accessors' casts
m = re.search(r'public event Action<bool> OnVisibilityChanged\s*\{', s)
if not m:
    raise SystemExit(f'{N}: the OnVisibilityChanged event not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)Action<bool> (?P<v>\w+) = (?P<o>\w+) as Action<bool>;(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 2:
    raise SystemExit(f'{N}: the casts of the combined delegate x{len(ms)} (expected 2, add and remove)')
for g in reversed(ms):
    s = s[:g.start()] + f"{g['i']}Action<bool> {g['v']} = (Action<bool>){g['o']}; {TAG}: a cast that throws, not `as`{g['eol']}" + s[g.end():]

# 2. the renderer filter's null guard
m = re.search(r'public void GetRenderersFromChildren\(bool \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: GetRenderersFromChildren(bool) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)if \(\(object\)(?P<r>\w+) != null && \((?P=r) is ParticleSystemRenderer \|\| \(!(?P<inc>\w+) && !(?P=r)\.enabled\)\)\)(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the guarded renderer test x{len(ms)} (expected 1)')
g = ms[0]
s = s[:g.start()] + f"{g['i']}if ({g['r']} is ParticleSystemRenderer || (!{g['inc']} && !{g['r']}.enabled)) {TAG}: no null guard, as the machine code{g['eol']}" + s[g.end():]
write(P, s)
print(f'{N}: PROccludable: event casts and renderer filter as the machine code (3 sites)')
