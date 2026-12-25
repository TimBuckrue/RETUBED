"""ScenePaletteResources.PopulateLookupMap: the enum values are cast, not taken with 'as' (see port/REPAIRS.md #621).

The machine code (v200609, PopulateLookupMap 0x49a223c) calls Enum.GetValues (0x49a2358), runs the IsInst helper
against the IconType[] class (0x49a2374), and on a null result passes the object and the class to the
InvalidCastException thrower (0x49a2378 -> 0x49a24c4): a castclass. The recovered C# used 'as', which would give null
and a NullReferenceException at the array's Length instead. Enum.GetValues of IconType always returns an IconType[],
so nothing a player sees changes; the expression now matches. Found by shape: the one 'as IconType[]' of an
Enum.GetValues result in PopulateLookupMap.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 621
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Assembly-CSharp/Technie/ScenePalette/ScenePaletteResources.cs'
if not os.path.exists(path(P)):
    print(f'{N}: ScenePaletteResources not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private void PopulateLookupMap\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: PopulateLookupMap() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)IconType\[\] (?P<v>\w+) = Enum\.GetValues\(typeof\(IconType\)\) as IconType\[\];(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the GetValues as IconType[] x{len(ms)} (expected 1)')
x = ms[0]
new = f"{x['i']}IconType[] {x['v']} = (IconType[])Enum.GetValues(typeof(IconType)); {TAG}: a cast, not 'as'{x['eol']}"
write(P, s[:x.start()] + new + s[x.end():])
print(f'{N}: ScenePaletteResources.PopulateLookupMap casts the enum values (1 site)')
