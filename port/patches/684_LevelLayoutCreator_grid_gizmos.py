"""LevelLayoutCreator.DrawLevelGridGizmos: hallway cells at their own row, and the room box depth without a placeholder (see port/REPAIRS.md #684).

The machine code (v200609, DrawLevelGridGizmos 0x4fea424) draws every grid cell's cube at z = cellSize * the current
row: the hallway and empty path converts the inner loop's row (w23) at 0x4fea604, the same as the room path does at
0x4fea5e0, before the shared multiply at 0x4fea610. The recovered C# set the z local only on the room and room border
path, so hallway and empty cubes were drawn at the row of the last room cell (or 0). For the room boxes the machine
code loads Vector2Int.one (statics +8, 0x4fea6f8) and adds its high half to the packed max - min difference
(0x4fea714..0x4fea738) before converting it for the size's z (0x4fea74c, 0x4fea768): size.z is cellSize * (one.y +
max.y - min.y), mirroring size.x. The recovered C# had a placeholder there, which throws, so the gizmo pass threw at
the first room. Editor gizmos only; no effect in the player. The patch sets the z local from the row on the hallway
path too, replaces the placeholder with the packed bits of the local holding Vector2Int.one, and drops the method's
"not recovered" note. Found by shape inside DrawLevelGridGizmos: the room path's row store before its cellSize read,
the hallway path's two cellSize copies before its jump, the one placeholder, and the method's note.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 684
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/PCG/LevelLayoutCreator.cs'
if not os.path.exists(path(P)):
    print(f'{N}: LevelLayoutCreator not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public static void DrawLevelGridGizmos\(LevelLayout \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: DrawLevelGridGizmos(LevelLayout) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]

# 1. the room path's row store gives the z local and the row local
room = list(re.finditer(r'(?m)^\t+(?P<z>\w+) = (?P<y>\w+);\r?\n\t+float \w+ = \w+\.profile\.cellSize;\r?\n\t+\w+ = \w+ \* 0\.1f;', body))
if len(room) != 1:
    raise SystemExit(f'{N}: the room path row store x{len(room)} (expected 1)')
z, y = room[0]['z'], room[0]['y']

# 2. the hallway path: insert the same store before its jump
hall = list(re.finditer(r'(?m)^(?P<i>\t+)float (?P<c>\w+) = \w+\.profile\.cellSize;(?P<eol>\r?\n)(?P=i)\w+ = (?P=c);\r?\n(?P=i)\w+ = (?P=c);\r?\n(?P=i)(?P<g>goto IL_\w+;)', body))
if len(hall) != 1:
    raise SystemExit(f'{N}: the hallway path cellSize copies x{len(hall)} (expected 1)')
h = hall[0]
ins = f"{h['i']}{z} = {y}; {TAG}: hallway and empty cubes at the current row{h['eol']}"
body = body[:h.start('g') - len(h['i'])] + ins + body[h.start('g') - len(h['i']):]

# 3. the placeholder for the packed bits of Vector2Int.one
one = re.findall(r'(?m)^\t+Vector2Int (\w+) = Vector2Int\.one;', body)
if len(one) != 1:
    raise SystemExit(f'{N}: the Vector2Int.one local x{len(one)} (expected 1)')
ph = list(re.finditer(r'__Rewind\.Opaque<long>\("__struct_bits\(\w+\)"\)', body))
if len(ph) != 1:
    raise SystemExit(f'{N}: the struct bits placeholder x{len(ph)} (expected 1)')
o = one[0]
body = body[:ph[0].start()] + f'((long)(uint){o}.x | ((long)(uint){o}.y << 32))' + body[ph[0].end():]
eol_at = body.find('\n', ph[0].start())
cr = '\r' if body[eol_at - 1] == '\r' else ''
body = body[:eol_at - len(cr)] + f' {TAG}: the packed bits of {o}' + body[eol_at - len(cr):]

# 4. the note: no placeholder is left in the method
note = list(re.finditer(r'(?m)^\t+__Rewind\.Note\("1 part\(s\) of this method were not recovered: UnityEngine\.Vector2Int used as a number"\);\r?\n', body))
if len(note) != 1 or '__Rewind.Opaque' in body or '__Rewind.Effect' in body:
    raise SystemExit(f'{N}: the method note x{len(note)} or a placeholder is left')
body = body[:note[0].start()] + body[note[0].end():]

s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: LevelLayoutCreator.DrawLevelGridGizmos (hallway row, room box depth, note removed)')
