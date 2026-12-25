"""FacilityMenuPage.SetLoadout: the loadouts array is dereferenced first, as in the machine code (see port/REPAIRS.md #667).

The machine code (v200609, SetLoadout 0x5013268) starts by loading _loadouts (0x501326c, +0xc0) and its Loadouts
array (0x5013274, +0x18), each null-checked with a branch to the NullReferenceException thrower (0x5013270,
0x5013278); the value is not used afterwards (a read of the array whose length load the compiler dropped). Only then
does it switch on the offset and select or deselect the panels. The recovered C# had no such read, so with a missing
loadouts asset or array it selected panels where the Quest throws and changes nothing. A read of the array's length is
put first. Found by shape: the first statement of SetLoadout(int), the offset test.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
sys.path.append(os.path.join(os.getcwd(), 'port', 'patches'))
from _lib import read, write, path, _block_end

N = 667
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/HubMenu/FacilityMenuPage.cs'
if not os.path.exists(path(P)):
    print(f'{N}: FacilityMenuPage not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
if not re.search(r'private FacilityLoadouts _loadouts;', s):
    raise SystemExit(f'{N}: the _loadouts field not found')
m = re.search(r'private void SetLoadout\(int (?P<o>\w+) = 0\)\s*\{(?P<eol>\r?\n)(?P<i>\t+)if \((?P=o) != 2\)', s)
if not m:
    raise SystemExit(f'{N}: SetLoadout(int) with the offset test first not found')
at = m.start('i')
s = s[:at] + f"{m['i']}_ = _loadouts.Loadouts.Length; {TAG}: dereferenced first, as on Quest (0x501326c..0x5013278){m['eol']}" + s[at:]
write(P, s)
print(f'{N}: FacilityMenuPage.SetLoadout dereferences the loadouts array first (1)')
