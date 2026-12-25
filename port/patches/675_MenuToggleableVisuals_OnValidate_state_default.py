"""MenuToggleableVisuals.ToggleableObject.OnValidate: new states with no state to copy are State.Default (see port/REPAIRS.md #675).

The machine code (v200609, ToggleableObject.OnValidate 0x4ce39a4), when the states array grows and the old array is
empty (0x4ce3b50 cmp, 0x4ce3b54 b.lt), runs the State class's static constructor check and copies the 64 bytes at the
start of its statics block, the static Default field (0x4ce3be4, then 0x4ce3b74/0x4ce3b7c), into each new element.
The static constructor sets Default's RendererEnabled to true. Repair 069's rewrite of the copy loop used the zero
value instead, so the new states had RendererEnabled false. Only the Unity editor runs OnValidate (a mod maker's
project); the game is not affected. The fallback becomes State.Default. Found by shape inside ToggleableObject's
OnValidate: the zero State in the copy of the last state or nothing.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
sys.path.append(os.path.join(os.getcwd(), 'port', 'patches'))
from _lib import read, write, path, _block_end

N = 675
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/MenuToggleableVisuals.cs'
if not os.path.exists(path(P)):
    print(f'{N}: MenuToggleableVisuals not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
if not re.search(r'public static State Default;', s):
    raise SystemExit(f'{N}: State.Default not found')
rx = re.compile(r'(?m)^(?P<pre>\t+\w+\[\w+\] = \(\w+ < (?P<a>\w+)\.Length\) \? (?P=a)\[\w+\] : \(\((?P=a)\.Length >= 1\) \? (?P=a)\[(?P=a)\.Length - 1\] : )default\(State\)(?P<post>\);)(?P<eol>\r?\n)')
ms = list(rx.finditer(s))
if len(ms) != 1:
    raise SystemExit(f'{N}: the state copy with a zero fallback x{len(ms)} (expected 1)')
g = ms[0]
s = s[:g.start()] + f"{g['pre']}State.Default{g['post']} {TAG}: the static Default, as on Quest (0x4ce3be4){g['eol']}" + s[g.end():]
write(P, s)
print(f'{N}: MenuToggleableVisuals.ToggleableObject.OnValidate fills new states with State.Default (1)')
