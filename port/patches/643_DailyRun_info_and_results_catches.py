"""DailyRun: the played read is inside GetDailyRunInfo's catch, and GetDailyRunResults has its two catches (see port/REPAIRS.md #643).

Two async state machines of DailyRun, read against the machine code (v200609) and its call-site tables:
  * <GetDailyRunInfo>d__9.MoveNext (0x508bc1c): the lookups of dayIndex, nextDayStart, seed, and played, their unboxing
    and their stores into the new DailyRunInfo all lie in call-site ranges that land in the inner handler 0x508bfd4
    (the played lookup 0x508bf14, its unbox 0x508bf34, and its store 0x508bf3c in [0x508bf10, 0x508bf38) -> 0x508bfc8).
    That handler tests for System.Exception, logs it with Debug.LogError (0x508c048), and completes with null. The
    recovered C# read played after both trys had closed, so a response without a valid played field threw out of
    MoveNext (no log, the Awaitable never completed) where the game logs and returns null. The played assignment moves
    into the object initializer after seed, inside the inner try.
  * <GetDailyRunResults>d__10.MoveNext (0x508c168): the outer handler 0x508c5a0 -> 0x508c67c (the IsLoggedIn warning,
    GetLeaderboardName, the new Results, the scores lookup, Array.Find, the score store) tests for System.Exception, sets
    the state to -2, clears the results, and calls the builder's SetException (0x508c6f8). The inner handler 0x508c5ac
    covers only the leaderboard fetch and its await (0x508c320..0x508c39c, GetResult 0x508c3c4, and the store into
    results.scores 0x508c3d4): it tests for System.Exception, logs String.Format("[DailyRun] Failed to fetch leaderboard
    data: {0}", ex) with Debug.LogError (0x508c614 / 0x508c63c), and goes on after the store (0x508c3dc). The recovered
    C# had no try at all: a failed fetch logged nothing and its exception escaped MoveNext, so the daily run leaderboard
    request never completed instead of faulting through the builder. The MoveNext body is rebuilt with the two trys;
    the statements between them are taken from the tree as they are.
Found by shape: the object initializer with the seed lookup and the played assignment after the trys inside
CG_GetDailyRunInfo_d__9, and the one MoveNext of CG_GetDailyRunResults_d__10 (its IsLoggedIn test, the leaderboard
awaiter, and the scores block), which must have no try.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 643
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/DailyRun.cs'
if not os.path.exists(path(P)):
    print(f'{N}: DailyRun not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)


def struct_body(name):
    ms = list(re.finditer(r'private struct ' + name + r' : IAsyncStateMachine\s*\{', s))
    if len(ms) != 1:
        raise SystemExit(f'{N}: the {name} state machine x{len(ms)} (expected 1)')
    a = ms[0].end() - 1
    return a, _block_end(s, a)


# 1. GetDailyRunInfo: played inside the inner try
a, b = struct_body('CG_GetDailyRunInfo_d__9')
seed = list(re.finditer(r'(?m)^(?P<i>\t+)seed = (?P<e>\(int\)\(double\)(?P<r>\w+)\["seed"\])\n', s[:b]))
seed = [x for x in seed if x.start() > a]
pl = list(re.finditer(r'(?m)^\t+(?P<d>\w+)\.played = (?P<e>\(bool\)(?P<r>\w+)\["played"\]);\n', s[:b]))
pl = [x for x in pl if x.start() > a]
if len(seed) != 1 or len(pl) != 1 or seed[0]['r'] != pl[0]['r'] or pl[0].start() < seed[0].end():
    raise SystemExit(f'{N}: GetDailyRunInfo: the seed initializer / played assignment x{len(seed)}/{len(pl)} (expected 1/1, in that order)')
sd, p = seed[0], pl[0]
s = (s[:sd.start()] + f"{sd['i']}seed = {sd['e']},\n{sd['i']}played = {p['e']} {TAG}: inside the inner try (0x508bf10..0x508bf38 -> 0x508bfd4)\n"
     + s[sd.end():p.start()] + f"{p.group(0)[:len(p.group(0)) - len(p.group(0).lstrip())]}{TAG}: played is read in the initializer above\n"
     + s[p.end():])

# 2. GetDailyRunResults: the method's catch and the fetch's catch
a, b = struct_body('CG_GetDailyRunResults_d__10')
mm = list(re.finditer(r'(?m)^(?P<i>\t+)private void MoveNext\(\)\n(?P=i)\{\n', s[a:b]))
if len(mm) != 1:
    raise SystemExit(f'{N}: MoveNext of CG_GetDailyRunResults_d__10 x{len(mm)} (expected 1)')
m0 = mm[0]
ba = a + m0.end() - 2
bb = _block_end(s, ba)
old = s[ba:bb]
if re.search(r'(?m)^\s*try\s*$', old):
    raise SystemExit(f'{N}: GetDailyRunResults already has a try')


def one(rx, what):
    xs = list(re.finditer(rx, old))
    if len(xs) != 1:
        raise SystemExit(f'{N}: GetDailyRunResults: {what} x{len(xs)} (expected 1)')
    return xs[0]


warn = one(r'(?m)^\t+(Debug\.LogWarning\("[^"\n]*"\);)\n', 'the IsLoggedIn warning')
name = one(r'(?m)^\t+(string (?P<n>\w+) = GetLeaderboardName\(dayIndex\);)\n', 'the leaderboard name')
newr = one(r'(?m)^\t+(\(CG_results_5__2 = new Results\(\)\)\.dayIndex = dayIndex;)\n', 'the new Results')
aw = one(r'(?m)^\t+awaiter = (OnlineServices\.GetLeaderboardScores\([^\n]*\)\.GetAwaiter\(\);)\n', 'the leaderboard awaiter')
gr = one(r'(?m)^\t+CG_results_5__2\.scores = awaiter\.GetResult\(\);\n', 'the scores store')
tail_start = re.compile(r'(?m)^(?P<i>\t+)Results \w+ = CG_results_5__2;\n').match(old, gr.end())
if not tail_start:
    raise SystemExit(f'{N}: GetDailyRunResults: the scores block does not follow the scores store')
tail_end = one(r'(?m)^\t+goto IL_\w+;\n(?=\t+IL_\w+:\n\t+CG_results_5__2 = null;)', 'the jump to the end')
if not (gr.end() == tail_start.start() and tail_start.start() < tail_end.start()):
    raise SystemExit(f'{N}: GetDailyRunResults: the scores block is not where expected')
tail = old[tail_start.start():tail_end.start()]
if name['n'] not in aw.group(1):
    raise SystemExit(f'{N}: GetDailyRunResults: the awaiter does not use the leaderboard name')
I = m0['i']
T = '\t'
L = []
L.append(f'{T}Results result;')
L.append(f'{T}int num = CG__1__state; {TAG}: rebuilt with the outer catch (0x508c67c) and the fetch\'s catch (0x508c5ac)')
L.append(f'{T}try')
L.append(f'{T}{{')
L.append(f'{T}{T}Awaitable<LeaderboardScores>.Awaiter awaiter;')
L.append(f'{T}{T}string {name["n"]} = null;')
L.append(f'{T}{T}if (num != 0)')
L.append(f'{T}{T}{{')
L.append(f'{T}{T}{T}if (!OnlineServices.IsLoggedIn)')
L.append(f'{T}{T}{T}{{')
L.append(f'{T}{T}{T}{T}{warn.group(1)}')
L.append(f'{T}{T}{T}{T}result = null;')
L.append(f'{T}{T}{T}{T}goto IL_end;')
L.append(f'{T}{T}{T}}}')
L.append(f'{T}{T}{T}{name.group(1).replace("string ", "", 1)}')
L.append(f'{T}{T}{T}{newr.group(1)}')
L.append(f'{T}{T}}}')
L.append(f'{T}{T}try {TAG}: the fetch and its await (0x508c320..0x508c3dc -> 0x508c5ac)')
L.append(f'{T}{T}{{')
L.append(f'{T}{T}{T}if (num != 0)')
L.append(f'{T}{T}{T}{{')
L.append(f'{T}{T}{T}{T}awaiter = {aw.group(1)}')
L.append(f'{T}{T}{T}{T}if (!awaiter.IsCompleted)')
L.append(f'{T}{T}{T}{T}{{')
L.append(f'{T}{T}{T}{T}{T}num = (CG__1__state = 0);')
L.append(f'{T}{T}{T}{T}{T}CG__u__1 = awaiter;')
L.append(f'{T}{T}{T}{T}{T}CG__t__builder.AwaitOnCompleted(ref awaiter, ref this);')
L.append(f'{T}{T}{T}{T}{T}return;')
L.append(f'{T}{T}{T}{T}}}')
L.append(f'{T}{T}{T}}}')
L.append(f'{T}{T}{T}else')
L.append(f'{T}{T}{T}{{')
L.append(f'{T}{T}{T}{T}awaiter = CG__u__1;')
L.append(f'{T}{T}{T}{T}CG__u__1 = default;')
L.append(f'{T}{T}{T}{T}num = (CG__1__state = -1);')
L.append(f'{T}{T}{T}}}')
L.append(f'{T}{T}{T}CG_results_5__2.scores = awaiter.GetResult();')
L.append(f'{T}{T}}}')
L.append(f'{T}{T}catch (Exception arg) {TAG}: System.Exception, logged, then on with the scores (0x508c614, 0x508c63c)')
L.append(f'{T}{T}{{')
L.append(f'{T}{T}{T}Debug.LogError(string.Format("[DailyRun] Failed to fetch leaderboard data: {{0}}", arg));')
L.append(f'{T}{T}}}')
body = '\n'.join(L) + '\n'
body = '\n'.join(I + x for x in body.split('\n')[:-1]) + '\n'
body += ''.join(T + ln + '\n' if ln else '\n' for ln in tail[:-1].split('\n'))
E = []
E.append(f'{T}}}')
E.append(f'{T}catch (Exception exception) {TAG}: state -2, results cleared, SetException (0x508c6d4..0x508c6f8)')
E.append(f'{T}{{')
E.append(f'{T}{T}CG__1__state = -2;')
E.append(f'{T}{T}CG_results_5__2 = null;')
E.append(f'{T}{T}CG__t__builder.SetException(exception);')
E.append(f'{T}{T}return;')
E.append(f'{T}}}')
E.append(f'{T}IL_end:')
E.append(f'{T}CG_results_5__2 = null;')
E.append(f'{T}CG__1__state = -2;')
E.append(f'{T}CG__t__builder.SetResult(result);')
body += '\n'.join(I + x for x in E) + '\n'
# the tail was indented for the method body; one more tab puts it inside the outer try
new = '{\n' + body + I + '}'
s = s[:ba] + new + s[bb:]
write(P, s)
print(f'{N}: DailyRun - played read inside GetDailyRunInfo\'s catch, GetDailyRunResults rebuilt with its two catches (2 methods)')
