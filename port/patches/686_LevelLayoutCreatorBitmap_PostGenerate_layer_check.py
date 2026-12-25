"""LevelLayoutCreatorBitmap.PostGenerateLevel: the first layer is read before the hall contents (see port/REPAIRS.md #686).

The machine code (v200609, <PostGenerateLevel>d__13.MoveNext 0x4fb132c) reads level.layers[0] after the first
progress report (the virtual Report call at 0x4fb1408) and before hallContents.GetAsset (0x4fb1438): 0x4fb140c loads
the level field, 0x4fb1414 its layers, 0x4fb141c the array length, with the null and index throwers behind them
(0x4fb14f8, 0x4fb14fc, 0x4fb1500). The element is never used, so it is an unused local of the original source, the
same read the C# keeps in PreBakeHallLighting. The recovered C# dropped it: with a null level, null layers, or no
layers the Quest faults the task before any ambient enemy is spawned and before the last report, where the C# went on
to SpawnAmbientEnemies or reported 1. Only a malformed level reaches it. The read is put back as a discard after the
first report. Found by shape inside the d__13 state machine: the Report call just before the hallContents GetAsset.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 686
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/PCG/LevelLayoutCreatorBitmap.cs'
if not os.path.exists(path(P)):
    print(f'{N}: LevelLayoutCreatorBitmap not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private struct CG_PostGenerateLevel_d__13 : IAsyncStateMachine\s*\{', s)
if not m:
    raise SystemExit(f'{N}: the PostGenerateLevel state machine not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
ms = [x for x in re.finditer(r'(?m)^(?P<i>\t+)\w+\.Report\(0\.1f\);(?P<eol>\r?\n)(?P=i)HallwayContents \w+ = \w+\.hallContents\.GetAsset\(\);', s) if a < x.start() < b]
if len(ms) != 1:
    raise SystemExit(f'{N}: the first report before the hallContents GetAsset in d__13 x{len(ms)} (expected 1)')
g = ms[0]
if 'layers' in s[a:b]:
    raise SystemExit(f'{N}: d__13 already reads the layers')
at = s.index(g['eol'], g.start()) + len(g['eol'])
s = s[:at] + f"{g['i']}_ = level.layers[0]; {TAG}: the first layer read (null and index checks) before the hall contents{g['eol']}" + s[at:]
write(P, s)
print(f'{N}: LevelLayoutCreatorBitmap.PostGenerateLevel reads the first layer before the hall contents')
