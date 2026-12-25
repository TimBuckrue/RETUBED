"""HallwayContents: a prop's item reference caches its asset in place, and an invisible light's color is read before its stores (see port/REPAIRS.md #662).

Prop.GetItem (v200609, 0x4d8c1fc) calls ExternalReference<T>.GetAsset (tail call 0x4d8c2c4 to 0x65e17fc) on the
address of the chosen array element (0x4d8c2a4, 0x4d8c2a8) or of the item field itself (0x4d8c2b4), so the asset that
GetAsset resolves is cached in the prop's own data and later calls return it. The recovered C# copied the reference
struct into a local first, so the cache went to the copy and every call resolved the asset again. GetAsset is now
called on the element or the field in place.

SpawnInvisibleLights (0x4d8beac): the color is read from the array, with its bounds check (0x4d8c130..0x4d8c140),
before the intensity and softness store (0x4d8c144) and the color store (0x4d8c148). The recovered C# stored intensity
and softness first, so with an empty color array the new light kept them where the game leaves its defaults. The
color is read into a local before the stores.

Found by shape: in GetItem, the reference local assigned on both branches and returned through GetAsset; in
SpawnInvisibleLights, the intensity, softness, and indexed color stores of the new light.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 662
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/HallwayContents.cs'
if not os.path.exists(path(P)):
    print(f'{N}: HallwayContents not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)

# 1. Prop.GetItem: GetAsset on the element or field in place
m = re.search(r'public ItemDef GetItem\(int \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: GetItem(int) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
dm = list(re.finditer(r'(?m)^\t+ExternalReference<ItemDef> (?P<v>\w+);\r?\n', body))
if len(dm) != 1:
    raise SystemExit(f'{N}: the reference local x{len(dm)} (expected 1)')
v = dm[0]['v']
asg = list(re.finditer(r'(?m)^(?P<i>\t+)' + v + r' = (?P<src>[^;\n]+);(?P<eol>\r?\n)', body))
ret = list(re.finditer(r'(?m)^\t+return ' + v + r'\.GetAsset\(\);\r?\n', body))
if len(asg) != 2 or len(ret) != 1 or body.count(v) != 4:
    raise SystemExit(f'{N}: GetItem does not have the expected shape')
for g in reversed(asg):
    body = body[:g.start()] + f"{g['i']}return {g['src']}.GetAsset(); {TAG}: GetAsset in place, its cache stays in the prop{g['eol']}" + body[g.end():]
body = body.replace(ret[0].group(0), '', 1)
body = body.replace(dm[0].group(0), '', 1)
s = s[:a] + body + s[b:]

# 2. SpawnInvisibleLights: the color read before the stores
rx = re.compile(r'(?m)^(?P<i>\t+)(?P<h>\w+)\.intensity = 0\.2f;(?P<eol>\r?\n)(?P=i)(?P=h)\.softness = 1f;\r?\n(?P=i)(?P=h)\.color = (?P<c>\w+\[\w+\]);\r?\n')
ms = list(rx.finditer(s))
if len(ms) != 1:
    raise SystemExit(f'{N}: the light stores x{len(ms)} (expected 1)')
g = ms[0]
i, h, eol = g['i'], g['h'], g['eol']
cv = f'portLightColor{N}'
new = (f"{i}Color {cv} = {g['c']}; {TAG}: the color (its bounds check) before the stores{eol}"
       f"{i}{h}.intensity = 0.2f;{eol}{i}{h}.softness = 1f;{eol}"
       f"{i}{h}.color = {cv}; {TAG}{eol}")
s = s[:g.start()] + new + s[g.end():]
write(P, s)
print(f'{N}: HallwayContents: Prop.GetItem caches in place, SpawnInvisibleLights reads the color first (2 sites)')
