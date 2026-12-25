"""LevelLayoutCreatorBigRandom.PreBakeHallLighting: the first layer is read before the hall assets (see port/REPAIRS.md #685).

The machine code (v200609, <PreBakeHallLighting>d__30.MoveNext 0x4fafc50) reads level.layers[0] right after the
DeterministicRandom is built and before the three GetAsset calls: 0x4fafcf4 loads the level field, 0x4fafcfc its
layers, 0x4fafd04 the array length, with the null and index throwers behind them (0x4fafee4, 0x4fafee8, 0x4fafeec).
The element itself is never used, so it is an unused local of the original source, the same read the C# keeps in
PostGenerateLevel. The recovered C# dropped it: with a null level, null layers, or no layers the Quest faults the task
before any hall static is spawned, where the C# went on to GetAsset and SpawnStatic. Only a malformed level reaches
it. The read is put back as a discard after the DeterministicRandom. Found by shape inside the d__30 state machine:
its one DeterministicRandom built from the seed local.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 685
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/PCG/LevelLayoutCreatorBigRandom.cs'
if not os.path.exists(path(P)):
    print(f'{N}: LevelLayoutCreatorBigRandom not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private struct CG_PreBakeHallLighting_d__30 : IAsyncStateMachine\s*\{', s)
if not m:
    raise SystemExit(f'{N}: the PreBakeHallLighting state machine not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
ms = [x for x in re.finditer(r'(?m)^(?P<i>\t+)DeterministicRandom \w+ = new DeterministicRandom\(\w+\);(?P<eol>\r?\n)', s) if a < x.start() < b]
if len(ms) != 1:
    raise SystemExit(f'{N}: the DeterministicRandom in d__30 x{len(ms)} (expected 1)')
g = ms[0]
if 'layers' in s[a:b]:
    raise SystemExit(f'{N}: d__30 already reads the layers')
s = s[:g.end()] + f"{g['i']}_ = level.layers[0]; {TAG}: the first layer read (null and index checks) before the hall assets{g['eol']}" + s[g.end():]
write(P, s)
print(f'{N}: LevelLayoutCreatorBigRandom.PreBakeHallLighting reads the first layer before the hall assets')
