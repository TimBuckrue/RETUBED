"""LevelLayoutCreatorSimpleBranch.PreBakeHallLighting: layer 0 of the level is read first (see port/REPAIRS.md #692).

The machine code (v200609, <PreBakeHallLighting>d__34.MoveNext 0x4fc7750) reads the state machine's level field right
after the DeterministicRandom constructor (0x4fc77e0), then its layers array (0x4fc77e8, GeneratedLevel +0x28), and
tests the array's length against index 0 (0x4fc77f0..0x4fc77f4, the IndexOutOfRange thrower at 0x4fc7924). The element
itself is never used, so only the null and bounds checks are left: a null level, a null layers array, or an empty one
throws there, inside the method's try, and the returned Awaitable faults before any hall contents are spawned. The
recovered C# had no such read and went on to spawn the hall contents in those states. A discarded read of the first
layer is put back after the random. Normal levels always have a layer 0, so only malformed levels behave differently.
Found by shape: the one DeterministicRandom construction inside the PreBakeHallLighting state machine's MoveNext.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 692
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/PCG/LevelLayoutCreatorSimpleBranch.cs'
if not os.path.exists(path(P)):
    print(f'{N}: LevelLayoutCreatorSimpleBranch not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private struct CG_PreBakeHallLighting_d__\d+ : IAsyncStateMachine\s*\{', s)
if not m:
    raise SystemExit(f'{N}: the PreBakeHallLighting state machine not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
mv = re.compile(r'private void MoveNext\(\)\s*\{').search(s, a, b)
if not mv:
    raise SystemExit(f'{N}: MoveNext not found in the state machine')
ma, mb = mv.end() - 1, _block_end(s, mv.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)DeterministicRandom \w+ = new DeterministicRandom\(\w+\);(?P<eol>\r?\n)')
ms = [x for x in rx.finditer(s, ma, mb)]
if len(ms) != 1:
    raise SystemExit(f'{N}: the DeterministicRandom construction x{len(ms)} (expected 1)')
g = ms[0]
s = s[:g.end()] + f"{g['i']}_ = level.layers[0]; {TAG}: layer 0 read for its null and bounds checks{g['eol']}" + s[g.end():]
write(P, s)
print(f'{N}: LevelLayoutCreatorSimpleBranch.PreBakeHallLighting reads layer 0 first (1 line)')
