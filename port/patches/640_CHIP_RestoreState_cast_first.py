"""CHIP.RestoreState: the saved state is cast before the stored items are cleared (see port/REPAIRS.md #640).

The machine code (v200609, CHIP.RestoreState 0x4ceed44) first casts the saved state to CHIP.SavedState: a null state
passes (0x4ceedc8), any other object is compared with the class through its hierarchy (0x4ceeddc..0x4ceedfc) and a
mismatch goes to the InvalidCastException thrower (0x4ceef78). Only then is StoredItems cleared inline (0x4ceee00..
0x4ceee28), and the state's StoredItems read after it (0x4ceee2c, null-checked). The recovered C# cleared StoredItems
first and cast afterwards, so a save state of another type emptied the CHIP's stored items before the exception where
the game keeps them. The cast moves to the start of the method into a local, and the later read uses it; a null state
still clears and then throws on the read, as in the game. Found by shape inside RestoreState(SaveStateContext,
SavedStateBase): the cast of the parameter followed by .StoredItems; exactly one.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 640
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/CHIP.cs'
if not os.path.exists(path(P)):
    print(f'{N}: CHIP not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
ms = list(re.finditer(r'public void RestoreState\(SaveStateContext \w+, SavedStateBase (?P<o>\w+)\)\n(?P<i>\t+)\{\n', s))
if len(ms) != 1:
    raise SystemExit(f'{N}: RestoreState(SaveStateContext, SavedStateBase) x{len(ms)} (expected 1)')
m = ms[0]
o = m['o']
a = m.end() - 2
b = _block_end(s, a)
if re.search(r'\bsavedState\b', s[a:b]):
    raise SystemExit(f'{N}: RestoreState already has a local named savedState')
reads = list(re.finditer(r'\(\(SavedState\)' + o + r'\)\.StoredItems', s[a:b]))
if len(reads) != 1:
    raise SystemExit(f'{N}: the cast read of StoredItems x{len(reads)} (expected 1)')
clr = re.search(r'\.Clear\(\);', s[a:a + reads[0].start()])
if not clr:
    raise SystemExit(f'{N}: the clear of StoredItems before the cast was not found')
r0 = reads[0]
line_end = s.index('\n', a + r0.end())
s = s[:a + r0.start()] + 'savedState.StoredItems' + s[a + r0.end():line_end] + f' {TAG}: the cast is made first' + s[line_end:]
ind = m['i'] + '\t'
s = s[:m.end()] + f'{ind}SavedState savedState = (SavedState){o}; {TAG}: cast before the clear (0x4ceeddc..0x4ceedfc)\n' + s[m.end():]
write(P, s)
print(f'{N}: CHIP.RestoreState - the saved state is cast before StoredItems is cleared (1 site)')
