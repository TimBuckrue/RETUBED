"""LevelLayoutUtils.InjectRoom: the room's first entrance is read before the first layer (see port/REPAIRS.md #851).
The machine code (0x4d8e650) reads room.entrances[0] (null and bounds checks at 0x4d8e824..0x4d8e830, value unused)
right after CreateRoomPlan and before layout.layers[0]. The C# had no such read. Found by shape (machine code
comparison sweep, third pass).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 851
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/LevelLayoutUtils.cs'
if not os.path.exists(path(P)):
    print(f'{N}: LevelLayoutUtils not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)


def one(rx, what, a=0, b=None):
    ms = list(re.compile(rx, re.M).finditer(s, a, len(s) if b is None else b))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {what} x{len(ms)} (expected 1)')
    return ms[0]


def body(sig, what):
    m = one(sig + r'\s*\{', what)
    return m.end() - 1, _block_end(s, m.end() - 1)


m = one(r'^(?P<i>\t+)RoomPlan \w+ = CreateRoomPlan\((?P<r>\w+), Vector2\.zero, \w+\.profile, 0, 0\);(?P<e>\r?\n)(?P=i)\w+\.layer = \w+\.layers\[0\];', 'the plan and the first layer')
s = s[:m.end('e')] + f"{m['i']}_ = {m['r']}.entrances[0]; {TAG}: read (null and bounds checks), value unused, as compiled{m['e']}" + s[m.end('e'):]
write(P, s)
print(f'{N}: LevelLayoutUtils.InjectRoom reads the first entrance before the first layer')
