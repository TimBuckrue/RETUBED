"""FacilityScore.GetBonusScore: the weather asset is cast before its null test (see port/REPAIRS.md #652).

The machine code (v200609, GetBonusScore 0x50a4904) calls ExternalReference.GetAsset (0x50a4960) and, for any non-null
reference, casts it to FacilityWeatherDef with an inline castclass (0x50a4978..0x50a499c, failure to the
InvalidCastException thrower); only then does it make the Unity null test on the cast value (Object.op_Inequality at
0x50a49c4). The recovered C# made the Unity null test on the uncast asset and cast it inside the branch, so a destroyed
asset of another type skipped the weather bonus where the game throws. The asset local is declared as
FacilityWeatherDef and cast at the GetAsset call, as the machine code has it. Found by shape inside GetBonusScore: the
one ReferencableAsset local set from the weather reference's GetAsset.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 652
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/FacilityScore.cs'
if not os.path.exists(path(P)):
    print(f'{N}: FacilityScore not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public void GetBonusScore\(int \w+, out int \w+, out int \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: GetBonusScore not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
rx = re.compile(r'(?m)^(?P<i>\t+)ReferencableAsset (?P<v>\w+) = (?P<r>weather\.GetAsset\(\));(?P<eol>\r?\n)')
ms = list(rx.finditer(body))
if len(ms) != 1:
    raise SystemExit(f'{N}: the weather asset local x{len(ms)} (expected 1)')
g = ms[0]
if len(re.findall(r'\(\(FacilityWeatherDef\)' + g['v'] + r'\)', body)) != 2:
    raise SystemExit(f'{N}: the casts inside the branch do not have the expected shape')
new = f"{g['i']}FacilityWeatherDef {g['v']} = (FacilityWeatherDef){g['r']}; {TAG}: castclass before the Unity null test{g['eol']}"
body = body[:g.start()] + new + body[g.end():]
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: FacilityScore.GetBonusScore casts the weather asset before its null test')
