"""Pocket.RestoreState: the saved state is cast right after the null test (see port/REPAIRS.md #701).

The machine code (v200609, RestoreState 0x4cd2dd0) returns on a null state (0x4cd2e3c), then casts it to
Pocket.SavedState at once (0x4cd2e40..0x4cd2e70, a class hierarchy test, a mismatch goes to the InvalidCastException
thrower at 0x4cd325c), and only then tests virtualPocket (0x4cd2e74) and destroys the stored item and the proxy
renderer (0x4cd2ec4..0x4cd2f2c); the contents are read from the cast object (0x4cd2f30). The recovered C# cast only
when it read the contents, after the virtual pocket test and after the destruction: with a state of another type a
virtual pocket logged and returned where the Quest throws, and a normal pocket lost its stored item before the throw
where the Quest leaves the pocket untouched. The cast is now a local right after the null test, and the contents are
read from it. Valid saves behave the same.

Found by shape: in RestoreState(SaveStateContext, SavedStateBase), the `if (<obj> == null) return;` at the start and
the one read of `((SavedState)<obj>).contents`.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 701
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/Pocket.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Pocket not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public void RestoreState\(SaveStateContext \w+, SavedStateBase (?P<o>\w+)\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: RestoreState not found')
o = m['o']
a, b = m.end() - 1, _block_end(s, m.end() - 1)
nr = re.compile(r'\{\r?\n(?P<i>\t+)if \(' + o + r' == null\)\r?\n(?P=i)\{\r?\n(?P=i)\treturn;\r?\n(?P=i)\}(?P<eol>\r?\n)').match(s, a)
if not nr:
    raise SystemExit(f'{N}: the null test is not the first statement')
rx = re.compile(r'\(\(SavedState\)' + o + r'\)\.contents;')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the contents read x{len(ms)} (expected 1)')
g = ms[0]
v = f'portSavedState{N}'
eol = nr['eol']
le = s.find('\n', g.end())
s = s[:g.start()] + f'{v}.contents;' + s[g.end():le].rstrip('\r') + f' {TAG}: read from the cast made first' + s[le - (1 if s[le - 1] == '\r' else 0):]
s = s[:nr.end()] + f"{nr['i']}SavedState {v} = (SavedState){o}; {TAG}: cast right after the null test{eol}" + s[nr.end():]
write(P, s)
print(f'{N}: Pocket.RestoreState casts the state right after the null test (2 lines)')
