"""LevelLayoutUtils: the loot spawner's catch, and two reads that throw on null as in the machine code (see port/REPAIRS.md #669).

The machine code (v200609):
- GenericLootSpawner.Spawn's state machine (MoveNext 0x4d99790): every landing pad of the body, from the StringBuilder
  and random allocations at the start (0x4d99b5c, 0x4d99b8c) through the loot loops, leads to one handler (0x4d9b868
  -> 0x4d9ba38) that tests for Exception (0x4d9ba60), logs it with Debug.LogError (0x4d9baa4), and then completes the
  method normally (state -2 and SetResult, 0x4d9baac..0x4d9babc), without the end-of-body clearing of the hoisted
  locals (0x4d9b9d0..0x4d9ba08), which only the normal end runs. A second handler (0x4d9bb24..0x4d9bb88) is the
  builder's catch: state -2 and SetException. The recovered C# had neither, so an exception while spawning loot
  escaped the state machine (out of Spawn on the first step, or into the await continuation later, leaving the level
  generation waiting on an Awaitable that never completes) where the Quest logs it and carries on. The body is
  wrapped in the method's own catch and the builder's catch, and the normal end's state -2 and SetResult move after
  them, as the compiler lays an async method out.
- EdgesToHallways' state machine (MoveNext 0x4da2b24) null-checks each edge's b node (0x4da2c68) before it compares
  a's id with the room count (0x4da2c80); only the load of b's id is sunk below that compare. The C# read b's id only
  when a's id was in range, so a null b with an out-of-range a logged and went on where the Quest throws. b's id is
  read before the test.
- GenericLootSpawner.TryToSpawnItemInContainer (0x4d98e24) null-checks the loot entry (0x4d992cc) for every loot point
  that passes the type and container tests, before it tests the point's loot class for Any (0x4d992d4): the inlined
  class overlap test evaluates the entry's class first. The C# read it only when the point's class was not Any. It is
  read before the test (unreachable today: the only caller passes an entry it has already dereferenced).

Found by shape: the Spawn state machine's MoveNext (its Rewind note line, the state -2 and SetResult pair before the
IL_05ee label); in the EdgesToHallways state machine, the edge's b node local and its id in the room count test; in
TryToSpawnItemInContainer, the loot point class test with the entry's class read inside it.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
sys.path.append(os.path.join(os.getcwd(), 'port', 'patches'))
from _lib import read, write, path, _block_end

N = 669
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/LevelLayoutUtils.cs'
if not os.path.exists(path(P)):
    print(f'{N}: LevelLayoutUtils not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
nl = '\r\n' if '\r\n' in s else '\n'


def struct_method(s, struct_rx, method_rx, what):
    m = re.search(struct_rx, s)
    if not m:
        raise SystemExit(f'{N}: {what}: the type not found')
    ca, cb = m.end() - 1, _block_end(s, m.end() - 1)
    ms = list(re.finditer(method_rx, s[ca:cb]))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {what}: the method x{len(ms)} (expected 1)')
    a = ca + ms[0].end() - 1
    return a, _block_end(s, a)


# 1. GenericLootSpawner.Spawn: the method's catch and the builder's catch
a, b = struct_method(s, r'private struct CG_Spawn_d__0 : IAsyncStateMachine\s*\{', r'private unsafe void MoveNext\(\)\s*\{',
                     'Spawn MoveNext')
body = s[a:b]
if re.search(r'(?m)^\t+(?:try\b|catch\b|.*SetException)', body):
    raise SystemExit(f'{N}: Spawn MoveNext already has exception handling')
note = list(re.finditer(r'(?m)^(?P<i>\t+)__Rewind\.Note\("[^"\n]*exception handling not reconstructed[^\n]*\r?\n', body))
if len(note) != 1:
    raise SystemExit(f'{N}: Spawn MoveNext: the Rewind note line x{len(note)} (expected 1)')
i = note[0]['i']
ends = list(re.finditer(r'(?m)^(?P<i>\t+)CG__1__state = -2;\r?\n(?P=i)CG__t__builder\.SetResult\(\);\r?\n(?P=i)return;\r?\n(?=(?P=i)IL_05ee:)', body))
if len(ends) != 1:
    raise SystemExit(f'{N}: Spawn MoveNext: the normal end before IL_05ee x{len(ends)} (expected 1)')
if body.count('CG__t__builder.SetResult();') != 1:
    raise SystemExit(f'{N}: Spawn MoveNext: more than one SetResult')
close = body.rstrip()
if not close.endswith('}'):
    raise SystemExit(f'{N}: Spawn MoveNext: no closing brace')
e = ends[0]
lab = f'portLootSpawnDone{N}'
body = body[:e.start()] + f"{e['i']}goto {lab}; {TAG}: the normal end, after the catches{nl}" + body[e.end():]
n0 = note[0].end()
head = (f"{i}try {TAG}: the builder's catch (0x4d9bb24){nl}{i}{{{nl}"
        f"{i}try {TAG}: the method's own catch around the whole body (0x4d9ba38){nl}{i}{{{nl}")
body = body[:n0] + head + body[n0:]
k = body.rstrip().rfind('}')
tail = (f"{i}}}{nl}"
        f"{i}catch (Exception portLootEx) {TAG}: logged, and the method completes normally (0x4d9ba60..0x4d9baa4){nl}"
        f"{i}{{{nl}{i}\tDebug.LogError(portLootEx); {TAG}{nl}{i}}}{nl}"
        f"{i}}}{nl}"
        f"{i}catch (Exception CG_ex) {TAG}{nl}{i}{{{nl}"
        f"{i}\tCG__1__state = -2; {TAG}{nl}"
        f"{i}\tCG__t__builder.SetException(CG_ex); {TAG}{nl}"
        f"{i}\treturn; {TAG}{nl}{i}}}{nl}"
        f"{i}{lab}: {TAG}{nl}"
        f"{i}CG__1__state = -2; {TAG}{nl}"
        f"{i}CG__t__builder.SetResult(); {TAG}{nl}")
# the closing brace's own line starts after the last newline before it
ls = body.rfind('\n', 0, k) + 1
body = body[:ls] + tail + body[ls:]
s = s[:a] + body + s[b:]

# 2. EdgesToHallways: b's id read before the room count test
a, b = struct_method(s, r'private struct CG_EdgesToHallways_d__30 : IAsyncStateMachine\s*\{', r'private void MoveNext\(\)\s*\{',
                     'EdgesToHallways MoveNext')
body = s[a:b]
d = list(re.finditer(r'(?m)^(?P<i>\t+)Graph\.Node (?P<b>\w+) = (?P<src>graph\.edges\[\w+\]\.b);(?P<eol>\r?\n)', body))
if len(d) != 1:
    raise SystemExit(f'{N}: EdgesToHallways: the b node local x{len(d)} (expected 1)')
d = d[0]
bv = d['b']
t = list(re.finditer(r'if \((?P<c>\w+) > (?P<a>\w+) && (?P=c) > ' + re.escape(bv) + r'\.id\)', body))
if len(t) != 1 or len(re.findall(r'(?<![\w.])' + re.escape(bv) + r'\b', body)) != 2:
    raise SystemExit(f'{N}: EdgesToHallways: the room count test on b.id x{len(t)} (expected 1, b used only there)')
t = t[0]
var = f'portEdgeBId{N}'
body = body[:t.start()] + f"if ({t['c']} > {t['a']} && {t['c']} > {var})" + body[t.end():]
body = (body[:d.start()] + f"{d['i']}int {var} = {d['src']}.id; {TAG}: read before the test, a null b throws as on Quest (0x4da2c68){d['eol']}"
        + body[d.end():])
# tag the test line too
tl = body.find(f"> {var})")
le = body.find('\n', tl)
body = body[:le].rstrip('\r') + f' {TAG}' + body[le - (1 if body[le - 1] == '\r' else 0):]
s = s[:a] + body + s[b:]

# 3. TryToSpawnItemInContainer: the entry's loot class read before the point's Any test
m = re.search(r'private bool TryToSpawnItemInContainer\(LootRoom \w+, FacilityLootTableDef\.LootTableEntry (?P<e>\w+), [^\n]*\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: TryToSpawnItemInContainer not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
ent = m['e']
body = s[a:b]
rx = re.compile(r'(?m)^(?P<i>\t+)LootClass (?P<pc>\w+) = (?P<lp>\w+)\.lootClass;\r?\n'
                r'(?P=i)if \((?P=pc) != LootClass\.Any\)\r?\n(?P=i)\{\r?\n'
                r'(?P<d>(?P=i)\tLootClass (?P<ec>\w+) = ' + re.escape(ent) + r'\.LootClass;)(?P<eol>\r?\n)')
ms = list(rx.finditer(body))
if len(ms) != 1:
    raise SystemExit(f'{N}: TryToSpawnItemInContainer: the loot class test x{len(ms)} (expected 1)')
g = ms[0]
var = f'portEntryClass{N}'
body = (body[:g.start('d')] + f"{g['i']}\tLootClass {g['ec']} = {var}; {TAG}: read before the Any test" + body[g.end('d'):])
body = (body[:g.start()] + f"{g['i']}LootClass {var} = {ent}.LootClass; {TAG}: the entry is dereferenced for every point, as on Quest (0x4d992cc){g['eol']}"
        + body[g.start():])
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: LevelLayoutUtils: Spawn catches and logs (1), EdgesToHallways reads b.id first (1), TryToSpawnItemInContainer reads the entry class first (1)')
