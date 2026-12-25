"""VaultSceneSavePanel.ScanLoadout: the object count line prints the list's count, not a nullable's value (see
port/REPAIRS.md #728).

The machine code (v200609, <ScanLoadout>d__8.MoveNext 0x4f69a34), inside the block for a scene with at least one
object, reads the saved state's ObjectsInScene list again (0x4f69dac) and its count (0x4f69dc0), stores the 32-bit
count into the stack slot the nullable used before (0x4f69dcc), boxes it as an Int32 (0x4f69dd0), and formats the
objects line with it (0x4f69dec); there is no Nullable value read and no throw. The decompiler read that slot reuse as a
write of the nullable's has-value byte, so the C# cleared it whenever the count was a multiple of 256 and then threw
InvalidOperationException reading the value: with 256, 512, ... objects the scan stopped before it enabled the save
button, hid the error text, and wrote the panel text. The two lines become one objects line formatted from the list's
count. Found by shape inside the ScanLoadout state machine: the raw has-value store of the nullable local and the
objects line that reads it right after.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 728
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/VendOS/ItemSpawner/VaultSceneSavePanel.cs'
if not os.path.exists(path(P)):
    print(f'{N}: VaultSceneSavePanel not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
rx = re.compile(r'(?m)^(?P<i>\t+)global::Footlong\.PortCompat\.PortRaw_Footlong\.Of\(ref (?P<n>\w+)\)\.hasValue = \(byte\)(?P<st>\w+)\.ObjectsInScene\.Count != 0;[ \t]*\r?\n'
                r'(?P=i)(?P<sb>\w+)\.AppendLine\(\$"(?P<lit>[^"{}\n]*)\{\(int\)(?P=n)\}(?P<tail>[^"{}\n]*)"\);[ \t]*(?P<eol>\r?\n)')
ms = list(rx.finditer(s))
if len(ms) != 1:
    raise SystemExit(f'{N}: the has-value store and the objects line x{len(ms)} (expected 1)')
g = ms[0]
new = (f"{g['i']}{g['sb']}.AppendLine($\"{g['lit']}{{{g['st']}.ObjectsInScene.Count}}{g['tail']}\"); "
       f"{TAG}: the count boxed as an int (0x4f69dac..0x4f69dec), no nullable value read{g['eol']}")
s = s[:g.start()] + new + s[g.end():]
write(P, s)
print(f'{N}: VaultSceneSavePanel.ScanLoadout prints the object count from the list (1 site)')
