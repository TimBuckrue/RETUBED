"""VendOS Extensions: the static constructor's enum arrays are cast, and GetMetadata's spawner def null check is back
(see port/REPAIRS.md #726).

Static constructor (v200609, Extensions..cctor 0x4f3b564): for each of the five Enum.GetValues results the machine code
passes null through (for example 0x4f3b664) and otherwise calls IsInst with the enum's array class and sends a null
answer to the InvalidCastException thrower (0x4f3b67c/0x4f3b680, 0x4f3b708/0x4f3b70c, 0x4f3b784/0x4f3b788,
0x4f3b800/0x4f3b804, 0x4f3b87c/0x4f3b880 -> 0x4f3b8d8): castclass. The recovered C# used 'as'. Enum.GetValues of an
enum type always returns an array of that type, so no run differs; the casts say what the machine code does.

GetMetadata (0x4f377b8): both ends of the body that runs when the item has a spawner def, no wearable def (0x4f3b15c)
and the end of the wearable loop (0x4f3b1b0), reach 0x4f3b2dc, which loads the spawner def local (sp+0xa8, the out slot
of TryGetProperty<ItemSpawnerDef>) and sends a null reference to the NullReferenceException thrower (0x4f3b2e0) before
the list is returned (0x4f3b2e4); the path without a spawner def skips it. The member use behind that check was dropped
by the decompiler and left no other effect. The recovered C# returned without the check; it differs only when the
property lookup answers true with a null value, which the item def code never stores. The reference check is put back
before the jump to the return at the end of that body. Found by shape: the 'as' of each GetValues local in the static
constructor (exactly five), and the jump to the return label right after the wearable def block that follows the
label the spawner body jumps to.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 726
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/VendOS/Extensions.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Extensions not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)

# 1. the static constructor's five castclass stores
m = re.search(r'static Extensions\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: the static constructor not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
rx = re.compile(r'(?m)^(?P<pre>\t+\w+ = )(?P<v>values\d*) as (?P<t>Tag\w+\[\]);[ \t]*$')
ms = list(rx.finditer(body))
if len(ms) != 5:
    raise SystemExit(f'{N}: the Tag array as x{len(ms)} in the static constructor (expected 5)')
body = rx.sub(lambda g: f"{g['pre']}({g['t']}){g['v']}; {TAG}: castclass (IsInst, then the InvalidCastException thrower)", body)
s = s[:a] + body + s[b:]

# 2. GetMetadata: the spawner def null check at the end of the spawner body
m = re.search(r'GetMetadata\([^)]*\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: GetMetadata(...) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
sp = list(re.finditer(r'if \(\(bool\)(?P<p>\w+) \|\| \w+\.TryGetProperty<ItemSpawnerDef>\(out (?P=p)\)\)', body))
if len(sp) != 1:
    raise SystemExit(f'{N}: the spawner def test x{len(sp)} (expected 1)')
p = sp[0]['p']
wear = list(re.finditer(r'(?m)^(?P<i>\t+)if \(\w+\.TryGetProperty<ItemWearableDef>\(out \w+\)\)[ \t]*\r?\n(?P=i)\{', body))
if len(wear) != 1:
    raise SystemExit(f'{N}: the wearable def block x{len(wear)} (expected 1)')
w = wear[0]
w_end = _block_end(body, w.end() - 1)
nxt = re.match(r'[ \t]*(?P<eol>\r?\n)(?P<i>\t+)goto (?P<l>IL_\w+);[ \t]*\r?\n', body[w_end:])
if not nxt:
    raise SystemExit(f'{N}: no jump right after the wearable def block')
label = nxt['l']
if len(re.findall(r'(?m)^\t+goto ' + label + r';', body)) != 2 or not re.search(r'(?m)^\t+' + label + r':\s*\r?\n\t+return \w+;', body):
    raise SystemExit(f'{N}: the jump after the wearable block does not go to the return label as expected')
at = w_end + nxt.end('eol')
ins = (f"{nxt['i']}if ((object){p} == null) {TAG}: the spawner def is dereferenced before the return (0x4f3b2dc..0x4f3b2e0){nxt['eol']}"
       f"{nxt['i']}{{{nxt['eol']}"
       f"{nxt['i']}\tthrow new global::System.NullReferenceException(); {TAG}{nxt['eol']}"
       f"{nxt['i']}}}{nxt['eol']}")
body = body[:at] + ins + body[at:]
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: Extensions..cctor casts 5 enum arrays; GetMetadata checks the spawner def before its return (1 site)')
