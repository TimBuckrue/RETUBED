"""MagazineCarrierLifter.RestoreState: each round's asset is cast before the null test, as in the machine code (see port/REPAIRS.md #671).

The machine code (v200609, RestoreState 0x4e75b24) gets the round's asset (0x4e75c34), and for any non-null reference
compares its class with ItemDef (sealed, an exact compare at 0x4e75c40..0x4e75c4c, failure to the InvalidCastException
thrower) before the Unity null test (0x4e75c6c op_Inequality) and the RoundData constructor. The recovered C# tested
the asset for null first and cast inside, so a destroyed asset of another type was skipped where the Quest throws. The
asset local is typed ItemDef and cast where it is read. Found by shape inside RestoreState: the ReferencableAsset local
from a round carrier's RoundItemDef.GetAsset().
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
sys.path.append(os.path.join(os.getcwd(), 'port', 'patches'))
from _lib import read, write, path, _block_end

N = 671
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/MagazineCarrierLifter.cs'
if not os.path.exists(path(P)):
    print(f'{N}: MagazineCarrierLifter not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'void ISavableState\.RestoreState\(SaveStateContext \w+, SavedStateBase \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: RestoreState not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
rx = re.compile(r'(?m)^(?P<i>\t+)ReferencableAsset (?P<v>\w+) = (?P<src>\w+\[\w+\]\.RoundItemDef\.GetAsset\(\));(?P<eol>\r?\n)'
                r'(?=(?P=i)if \((?P=v) != null\)\r?\n(?P=i)\{\r?\n(?P=i)\tRoundData \w+ = new RoundData\(\(ItemDef\)(?P=v)\);)')
ms = list(rx.finditer(body))
if len(ms) != 1:
    raise SystemExit(f'{N}: the round asset local x{len(ms)} (expected 1)')
g = ms[0]
body = body[:g.start()] + f"{g['i']}ItemDef {g['v']} = (ItemDef){g['src']}; {TAG}: cast before the Unity null test, as on Quest (0x4e75c40){g['eol']}" + body[g.end():]
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: MagazineCarrierLifter.RestoreState casts each round asset before its null test (1)')
