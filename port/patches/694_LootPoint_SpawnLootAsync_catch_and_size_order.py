"""LootPoint: SpawnLootAsync's own catch, and TryPackLoot's size order with CompareTo (see port/REPAIRS.md #694).

1. <SpawnLootAsync>d__23.MoveNext (v200609, 0x4ffa9ac): every call of the body (RotateItems 0x4ffaabc,
   RepositionLootTransforms 0x4ffaac4, the layout enumerator, the null checks, and through the foreach finally at
   0x4ffaf24 the loop's GetResult, SeedChildren, SpawnLootItemAsync, and the await) leads to the handler at 0x4ffaf64:
   a catch of System.Exception (class test 0x4ffaf7c..0x4ffaf90) that stores state -2 (0x4ffafb4) and calls the
   builder's SetException (0x4ffafc4), then returns normally. The recovered C# had no catch at all, so an exception in
   the body escaped MoveNext (out of SpawnLoot into the level's loot setup on the first step, or out of the await's
   continuation later) and the Awaitable never completed. The body is now inside a try with that catch, and the
   normal end (state -2, SetResult) is moved after it, as the compiler lays it out. The foreach finally's Dispose is
   the List enumerator's empty one and is not repeated.
2. <TryPackLoot>b__32_0 (0x4ffa968) stores the squared size of b, then calls System.Single.CompareTo with the squared
   size of a (0x4ffa99c). Repair #561 kept both sizes in float locals (its fix), but compared them with < and >,
   which gives 0 when either size is NaN where CompareTo orders NaN below every number. The comparison is now
   CompareTo on the same two float locals.

Found by shape: the SpawnLootAsync state machine's MoveNext (the line that reads the state, its SetResult end block,
and the method's closing brace), and the one return of the #561 locals inside TryPackLoot.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 694
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/PCG/LootPoint.cs'
if not os.path.exists(path(P)):
    print(f'{N}: LootPoint not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
NL = '\r\n' if '\r\n' in s else '\n'

# 2. TryPackLoot's comparison (done first: it lies after the state machine)
m = re.search(r'private bool TryPackLoot\(List<LayoutItem> \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: TryPackLoot not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)return (?P<x>\w+) < (?P<y>port561\w+) \? -1 : \((?P=x) > (?P=y) \? 1 : 0\);(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the size comparison x{len(ms)} (expected 1)')
g = ms[0]
s = s[:g.start()] + f"{g['i']}return {g['x']}.CompareTo({g['y']}); {TAG}: Single.CompareTo, NaN ordered below every size{g['eol']}" + s[g.end():]

# 1. SpawnLootAsync's catch
m = re.search(r'private struct CG_SpawnLootAsync_d__\d+ : IAsyncStateMachine\s*\{', s)
if not m:
    raise SystemExit(f'{N}: the SpawnLootAsync state machine not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
mv = re.compile(r'private unsafe void MoveNext\(\)\s*\{').search(s, a, b)
if not mv:
    raise SystemExit(f'{N}: MoveNext not found in the state machine')
ma, mb = mv.end() - 1, _block_end(s, mv.end() - 1)
body = s[ma:mb]
if re.search(r'(?m)^\s*try\b', body) or re.search(r'\bcatch\s*\(', body):
    raise SystemExit(f'{N}: MoveNext already has a try or catch')
st = list(re.finditer(r'(?m)^(?P<i>\t+)int (?P<v>\w+) = CG__1__state;\r?\n(?P=i)int \w+;\r?\n', body))
if len(st) != 1:
    raise SystemExit(f'{N}: the state read x{len(st)} (expected 1)')
st = st[0]
ind = st['i']
end = list(re.finditer(r'(?m)^(?P<i>\t+)(?P<l>IL_\w+):\r?\n(?P=i)CG__1__state = -2;\r?\n(?P=i)CG__t__builder\.SetResult\(\);\r?\n(?P=i)return;\r?\n', body))
if len(end) != 1:
    raise SystemExit(f'{N}: the SetResult end block x{len(end)} (expected 1)')
en = end[0]
if en['i'] != ind:
    raise SystemExit(f'{N}: the end block is not at the body\'s level')
close = body.rstrip()
if not close.endswith('}'):
    raise SystemExit(f'{N}: MoveNext does not end with its brace')
ci = len(close) - 1                      # index of the method's closing brace in body
li = body.rfind('\n', 0, ci) + 1         # start of the closing brace's line
done = f'portSpawnLootDone{N}'
new = (body[:st.end()]
       + f'{ind}try {{ {TAG}: the async method\'s own catch{NL}'
       + body[st.end():en.start()]
       + f"{ind}{en['l']}: {TAG}{NL}{ind}goto {done}; {TAG}: the normal end runs after the try{NL}"
       + body[en.end():li]
       + f'{ind}}} catch (Exception portEx{N}) {{ CG__1__state = -2; CG__t__builder.SetException(portEx{N}); return; }} {TAG}: state -2 and SetException{NL}'
       + f'{ind}{done}: {TAG}{NL}{ind}CG__1__state = -2; {TAG}{NL}{ind}CG__t__builder.SetResult(); {TAG}{NL}'
       + body[li:])
s = s[:ma] + new + s[mb:]
write(P, s)
print(f'{N}: LootPoint.SpawnLootAsync has its catch, TryPackLoot compares with CompareTo (2 sites)')
