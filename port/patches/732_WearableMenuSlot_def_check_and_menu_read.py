"""WearableMenuSlot: UpdateVisuals checks the stored item's def again, and Clicked reads the menu after the removal
(see port/REPAIRS.md #732).

UpdateVisuals (v200609, 0x4cda150): after the proxy block the machine code copies the slot's storage (+0x48) and asks
Occupied (0x4cda45c); when it is true it loads the storage's storable (0x4cda46c) and that storable's Def (+0x20,
0x4cda474), each with a reference null check that throws NullReferenceException (0x4cda470, 0x4cda478), and uses the
value for nothing else: a member use of Def whose inlined body left only its null check (the method's own note says one
call on an object the code did not keep was not recovered). The recovered C# kept only a discarded Occupied read, so
for an occupied slot whose storable has no Def the PC build went on to switch the filled and empty displays where the
Quest throws before them. The discarded read becomes the Occupied test with the reference check of the storable's Def.

Clicked (0x4cda748): the machine code calls WearableSlot.RemoveFromSlot (0x4cda7b4), null checks its result
(0x4cda7b8), and only then reads this.menu (0x4cda7bc) as the receiver of GrabbedFromSlot; the recovered C# read menu
before the removal. Only SetParentMenu writes menu, so no run differs; the removed wearable is now kept in a local and
menu is read after it. Found by shape: the one discarded Occupied read in UpdateVisuals, and the one GrabbedFromSlot
call on menu with a RemoveFromSlot argument in Clicked.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 732
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/WearableMenuSlot.cs'
if not os.path.exists(path(P)):
    print(f'{N}: WearableMenuSlot not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)

# 1. UpdateVisuals: the def null check behind the discarded Occupied read
m = re.search(r'private void UpdateVisuals\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: UpdateVisuals() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)_ = (?P<occ>\(\(Footlong\.IWearableMenuSlot\)this\)\.Occupied);[ \t]*(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the discarded Occupied read x{len(ms)} (expected 1)')
g = ms[0]
i, e = g['i'], g['eol']
new = (f"{i}if ({g['occ']}) {TAG}: Occupied, then the storable's Def null checked (0x4cda45c..0x4cda478){e}"
       f"{i}{{{e}"
       f"{i}\tif ((object)playerSlot.Storage.storable.Def == null) {TAG}: the inlined use of Def left only this check{e}"
       f"{i}\t{{{e}"
       f"{i}\t\tthrow new global::System.NullReferenceException(); {TAG}{e}"
       f"{i}\t}}{e}"
       f"{i}}}{e}")
s = s[:g.start()] + new + s[g.end():]

# 2. Clicked: menu read after RemoveFromSlot
m = re.search(r'private void Clicked\(InteractionHand \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: Clicked(InteractionHand) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)menu\.GrabbedFromSlot\((?P<rm>\w+\.RemoveFromSlot\(\w+, transform\))\.storable, this, (?P<h>\w+)\);[ \t]*(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the GrabbedFromSlot call x{len(ms)} (expected 1)')
g = ms[0]
i, e = g['i'], g['eol']
var = f'portRemoved{N}'
new = (f"{i}Wearable {var} = {g['rm']}; {TAG}: removed first (0x4cda7b4){e}"
       f"{i}menu.GrabbedFromSlot({var}.storable, this, {g['h']}); {TAG}: menu read after the removal (0x4cda7bc){e}")
s = s[:g.start()] + new + s[g.end():]
write(P, s)
print(f'{N}: WearableMenuSlot.UpdateVisuals checks the stored def (1 site); Clicked reads menu after RemoveFromSlot (1 site)')
