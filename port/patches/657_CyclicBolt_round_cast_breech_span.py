"""CyclicBolt: a saved breech round is cast before its null test, and the breech round's z span is taken on both paths (see port/REPAIRS.md #657).

RestoreState (v200609, 0x4f1386c): ExternalReference.GetAsset (0x4f139ec) and, for any non-null reference, an inline
castclass to the sealed ItemDef (0x4f139f8..0x4f13a04, failure to the InvalidCastException thrower), and only then the
Unity null test on the cast value (Object.op_Inequality at 0x4f13a24). The recovered C# tested the uncast asset and
cast inside the branch, so a destroyed asset of another type was skipped where the game throws. The local is declared
as ItemDef and cast at the GetAsset call.

Breech.UpdateRoundTransform (0x4f16950): the inlined interpolation computes the z span (the new keyframe z minus the
previous one) on both sides of its equality test (0x4f17388 on the unequal path, 0x4f173ac on the equal path) and
uses it in the lerp (0x4f173e0, 0x4f173e8). The recovered C# set the span only when the two differed and otherwise
used the local's earlier value, which differs when both are the same infinity (the game gets NaN). The span is set
before the test.

Found by shape: in RestoreState, the one ReferencableAsset local set from a saved breech reference's GetAsset; in
UpdateRoundTransform, the one span assignment that opens the branch of an inequality test of the same two locals.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 657
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/FirearmModules/CyclicBolt.cs'
if not os.path.exists(path(P)):
    print(f'{N}: CyclicBolt not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)

# 1. RestoreState: castclass to ItemDef before the Unity null test
m = re.search(r'public void RestoreState\(SavedState \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: RestoreState(SavedState) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
rx = re.compile(r'(?m)^(?P<i>\t+)ReferencableAsset (?P<v>\w+) = (?P<r>\w+\.RoundsOnBreeches\[\w+\]\.GetAsset\(\));(?P<eol>\r?\n)')
ms = list(rx.finditer(body))
if len(ms) != 1:
    raise SystemExit(f'{N}: the saved round asset local x{len(ms)} (expected 1)')
g = ms[0]
if len(re.findall(r'new RoundData\(\(ItemDef\)' + g['v'] + r'\)', body)) != 1:
    raise SystemExit(f'{N}: the RoundData construction does not have the expected shape')
body = body[:g.start()] + f"{g['i']}ItemDef {g['v']} = (ItemDef){g['r']}; {TAG}: castclass before the Unity null test{g['eol']}" + body[g.end():]
s = s[:a] + body + s[b:]

# 2. Breech.UpdateRoundTransform: the z span on both paths
m = re.search(r'public void UpdateRoundTransform\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: UpdateRoundTransform() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
rx = re.compile(r'(?m)^(?P<i>\t+)if \((?P<p>\w+) != (?P<q>\w+)\)(?P<eol>\r?\n)(?P=i)\{\r?\n(?P<j>\t+)(?P<v>\w+) = (?P=q) - (?P=p);\r?\n')
ms = [g for g in rx.finditer(body) if re.search(r'(?m)^\t+float ' + g['v'] + r' = 0f;', body)]
if len(ms) != 1:
    raise SystemExit(f'{N}: the span assignment x{len(ms)} (expected 1)')
g = ms[0]
i, eol = g['i'], g['eol']
new = (f"{i}{g['v']} = {g['q']} - {g['p']}; {TAG}: the span on both paths (0x4f17388, 0x4f173ac){eol}"
       f"{i}if ({g['p']} != {g['q']}){eol}{i}{{{eol}")
body = body[:g.start()] + new + body[g.end():]
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: CyclicBolt: RestoreState casts the saved round first, UpdateRoundTransform takes the z span on both paths (2 sites)')
