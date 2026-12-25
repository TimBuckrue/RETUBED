"""GridLevelGenerator: the lost exception handling of four async state machines (see port/REPAIRS.md #683).

Machine code of v200609; the recovered C# had none of these handlers (Rewind: "exception handling not
reconstructed"), and repair 221 put back only GenerateAsync's outer catch.

1. RoomLoader.Load (<Load>d__3.MoveNext 0x4f9bb0c). Every landing pad of the body reaches the catch at 0x4f9d9b8: a
   System.Exception test (0x4f9d9e0), state -2 (0x4f9da10), <random>5__2 and <profile>5__3 cleared (0x4f9da14,
   0x4f9da1c), and the builder's SetException (0x4f9da38). Without it an exception in a room load escaped MoveNext: on
   the first step out of Load itself, after the SampleHallLightmap await into Unity's continuation runner, so the
   returned Awaitable never completed and the level generation awaiting the room hung. Also, the NativeArray<Vector3>
   that the await returns is disposed in a finally (pads 0x4f9d0a0..0x4f9d0f4 -> 0x4f9d0f8, Dispose 0x4f9d134 when
   the state copy is negative, then the rethrow at 0x4f9da48); the C# disposed it only after a normal loop exit, so an
   exception in the entrance lighting loop leaked it. The entrance loop goes into a try whose finally holds the
   existing Dispose test.
2. GenerateAsync (<GenerateAsync>d__63.MoveNext 0x4fa1b0c): three inner catches that log and rethrow to the outer
   catch of repair 221. The layout await (GetAwaiter 0x4fa2580, IsCompleted 0x4fa2598, AwaitOnCompleted 0x4fa25d8,
   GetResult 0x4fa24e4 and the layout store; the CreateLevelLayout call and the cancellation test are outside) ->
   0x4fa2644: two LogError calls with the generator as context (0x4fa26c4, 0x4fa26d4), rethrow 0x4fa26e0. Each
   layout modifier's await (the index, random Int, ModifyLayout, GetAwaiter, IsCompleted, AwaitOnCompleted, and the
   resumed GetResult 0x4fa27a0; the loop test and the index increment are outside) -> 0x4fa339c: a String.Format of
   the modifier index <m>5__7 and the generator's levelDef (0x4fa3454), two LogError calls, rethrow 0x4fa349c. The
   PreBakeHallLighting await only (GetAwaiter 0x4fa384c, IsCompleted 0x4fa385c, AwaitOnCompleted 0x4fa39fc, GetResult
   0x4fa3790) -> 0x4fa3acc: two LogError calls, rethrow 0x4fa3b60. The C# lacked the log lines. Each region is put
   back as two try statements with the same handler: one around the dispatch, GetAwaiter, completion test, and
   suspension, one around the GetResult at the resume label; the resume copy between them cannot throw, so the
   covered calls are exactly the machine code's.
3. RealizeHallChunks (<RealizeHallChunks>d__72.MoveNext 0x4fa7cac) and UpdateRuntimeLighting
   (<UpdateRuntimeLighting>d__97.MoveNext 0x4fa8540): the outer catch (0x4fa8034, 0x4fa8968): a System.Exception test
   (0x4fa805c, 0x4fa8998), state -2 (0x4fa8090, 0x4fa89cc), SetException (0x4fa8094, 0x4fa89d0). Without it an
   exception after a resume escaped into Unity's continuation runner: with debugStep the hall chunk Awaitable never
   completed and GenerateAsync hung; for runtime lighting curLightingTask never completed, so door and entrance
   lighting stopped updating for the rest of the level.
In the three outer catches SetResult stays outside the try, as compiled (no landing pad covers it): the SetResult
call becomes a jump to a label after the catch. Not rebuilt: the foreach finallys over the List and Dictionary
enumerators in Load, RealizeHallChunks, and UpdateRuntimeLighting; their try regions span the resume labels, and
the enumerators' Dispose methods are empty, so the outer catch alone gives the same result.
Found by shape: each state machine by its struct name, its MoveNext, the state copy line, and its one SetResult; in
Load the NativeArray copy of the await result, the length test block after it, and the Dispose test after that; in
GenerateAsync each region by its try entry dispatch (num2 == 1, 2, 7) up to the suspension or jump at the same
indentation, and its resume label (the one label the region jumps to) with the GetResult under it.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 683
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/PCG/GridLevelGenerator.cs'
if not os.path.exists(path(P)):
    print(f'{N}: GridLevelGenerator not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
EOL = '\r\n' if '\r\n' in s else '\n'
SETRESULT = f'CG_portSetResult{N}'


def indent(text):
    return EOL.join(('\t' + l) if l.strip() else l for l in text.split(EOL))


def movenext(s, struct):
    m = re.search(r'private struct ' + struct + r' : IAsyncStateMachine\s*\{', s)
    if not m:
        raise SystemExit(f'{N}: {struct} not found')
    sa = m.end() - 1
    sb = _block_end(s, sa)
    mm = re.compile(r'private (?:unsafe )?void MoveNext\(\)\s*\{').search(s, sa, sb)
    if not mm:
        raise SystemExit(f'{N}: {struct}.MoveNext not found')
    a = mm.end() - 1
    return a, _block_end(s, a)


def one(rx, s, a, b, what):
    ms = [x for x in re.finditer(rx, s) if a <= x.start() and x.end() <= b]
    if len(ms) != 1:
        raise SystemExit(f'{N}: {what} x{len(ms)} (expected 1)')
    return ms[0]


def outer_catch(s, struct, clears, what):
    a, b = movenext(s, struct)
    st = one(r'(?m)^(?P<i>\t+)int \w+ = CG__1__state;' + EOL, s, a, b, f'{what}: the state copy')
    i = st['i']
    close = s.rfind(EOL, a, b - 1) + len(EOL)
    region = s[st.end():close]
    sr = [x for x in re.finditer(r'(?m)^(?P<j>\t+)CG__t__builder\.SetResult\(\);' + EOL + r'(?:(?P=j)return;' + EOL + ')?', region)]
    if len(sr) != 1:
        raise SystemExit(f'{N}: {what}: SetResult x{len(sr)} (expected 1)')
    if 'SetException' in region:
        raise SystemExit(f'{N}: {what} already has a SetException')
    j = sr[0]['j']
    region = region[:sr[0].start()] + f'{j}goto {SETRESULT}; {TAG}: SetResult runs after the catch{EOL}' + region[sr[0].end():]
    body = (f'{i}try {TAG}: the async method\'s outer catch{EOL}{i}{{{EOL}{indent(region)}{i}}}{EOL}'
            f'{i}catch (Exception CG_ex) {TAG}: state -2 and SetException, as compiled{EOL}{i}{{{EOL}{i}\tCG__1__state = -2;{EOL}'
            + ''.join(f'{i}\t{c} = null;{EOL}' for c in clears)
            + f'{i}\tCG__t__builder.SetException(CG_ex);{EOL}{i}\treturn;{EOL}{i}}}{EOL}'
            f'{i}{SETRESULT}:{EOL}{i}CG__t__builder.SetResult(); {TAG}: outside the try, as compiled{EOL}')
    return s[:st.end()] + body + s[close:]


# 1a. Load: the using finally of the SampleHallLightmap result
a, b = movenext(s, 'CG_Load_d__3')
g = one(r'(?m)^(?P<i>\t+)NativeArray<Vector3> (?P<r>\w+) = \w+\.GetResult\(\);' + EOL + r'(?P=i)NativeArray<Vector3> (?P<na>\w+) = (?P=r);' + EOL
        + r'(?P=i)if \((?P=r)\.Length >= 1\)' + EOL, s, a, b, 'Load: the NativeArray copy of the await result')
i, na = g['i'], g['na']
ifs = g.end() - len(EOL) - len(f"if ({g['r']}.Length >= 1)") - len(i)
ife = _block_end(s, s.index('{', g.end()))
t = re.compile(re.escape(EOL) + i + r'if \(0 > (?P<n>\w+)\)' + re.escape(EOL) + i + r'\{' + re.escape(EOL) + i + r'\t'
               + re.escape(na) + r'\.Dispose\(\);' + re.escape(EOL) + i + r'\}').match(s, ife)
if not t:
    raise SystemExit(f'{N}: Load: the conditional Dispose after the entrance loop not found')
s = (s[:ifs] + f'{i}try {TAG}: the using finally of the sampled lightmap{EOL}{i}{{{EOL}' + indent(s[ifs:ife]) + f'{EOL}{i}}}{EOL}'
     f'{i}finally {TAG}: disposes on an exception too{EOL}{i}{{{EOL}{i}\tif (0 > {t["n"]}){EOL}{i}\t{{{EOL}{i}\t\t{na}.Dispose();{EOL}'
     f'{i}\t}}{EOL}{i}}}' + s[t.end():])

# 1b. Load: the outer catch
s = outer_catch(s, 'CG_Load_d__3', ['CG_random_5__2', 'CG_profile_5__3'], 'Load')

# 2. GenerateAsync: the three inner catches
LOGS = {
    1: ['Debug.LogError("Level layout creation failed. See next error for exception.", {g});'],
    2: ['Debug.LogError(string.Format("Level layout modifier {{0}} in {{1}} failed. See next error for exception.", CG_m_5__7, {g}.levelDef), {g});'],
    7: ['Debug.LogError("Error during LevelLayoutCreator.PreBakeLighting. See next error for exception.", {g});'],
}
WHAT = {1: 'the layout await', 2: 'each layout modifier\'s await', 7: 'the PreBakeHallLighting await'}


def handler(i, k, gen):
    var = f'CG_ex{k}'
    return (f'{i}catch (Exception {var}) {TAG}: logs and rethrows to the outer catch{EOL}{i}{{{EOL}'
            + ''.join(f'{i}\t{l.format(g=gen)}{EOL}' for l in LOGS[k])
            + f'{i}\tDebug.LogError({var}, {gen});{EOL}{i}\tthrow;{EOL}{i}}}{EOL}')


for k in (1, 2, 7):
    a, b = movenext(s, 'CG_GenerateAsync_d__63')
    gen = one(r'(?m)^\t+GridLevelGenerator (?P<g>\w+) = CG__4__this;', s, a, b, 'GenerateAsync: the generator local')['g']
    d = one(r'(?m)^(?P<i>\t+)if \((?P<n>\w+) == ' + str(k) + r'\)' + EOL + r'(?P=i)\{' + EOL + r'(?P=i)\tgoto case ' + str(k) + ';' + EOL + r'(?P=i)\}' + EOL,
            s, a, b, f'GenerateAsync: the try entry dispatch {k}')
    i = d['i']
    end = re.compile(r'(?m)^' + i + r'(?:break;|goto IL_\w+;)' + EOL).search(s, d.end(), b)
    region = s[d.start():end.end()]
    if re.search(r'(?m)^\t*IL_\w+:', region) or 'AwaitOnCompleted' not in region or '.GetAwaiter()' not in region:
        raise SystemExit(f'{N}: GenerateAsync: region {k} does not have the expected shape')
    labels = set(re.findall(r'goto (IL_\w+);', region))
    if len(labels) != 1:
        raise SystemExit(f'{N}: GenerateAsync: region {k} jumps to {sorted(labels)} (expected one resume label)')
    lab = labels.pop()
    case = one(r'(?m)^\t+case ' + str(k) + r':' + EOL, s, a, b, f'GenerateAsync: case {k}')
    if f'goto {lab};' not in s[case.end():_block_end(s, s.index('{', case.end()))]:
        raise SystemExit(f'{N}: GenerateAsync: case {k} does not resume at {lab}')
    r = one(r'(?m)^(?P<j>\t+)' + lab + r':' + EOL + r'(?P=j)(?P<st>(?:' + gen + r'\.layout = )?\w+\.GetResult\(\);)' + EOL, s, a, b, f'GenerateAsync: the GetResult at {lab}')
    j = r['j']
    rs = r.start('st') - len(j)
    second = (f'{j}try {TAG}: {WHAT[k]}, resumed{EOL}{j}{{{EOL}{j}\t{r["st"]}{EOL}{j}}}{EOL}' + handler(j, k, gen))
    first = (f'{i}try {TAG}: {WHAT[k]}{EOL}{i}{{{EOL}' + indent(region) + f'{i}}}{EOL}' + handler(i, k, gen))
    if rs > d.start():
        s = s[:rs] + second + s[r.end():]
        s = s[:d.start()] + first + s[end.end():]
    else:
        s = s[:d.start()] + first + s[end.end():]
        s = s[:rs] + second + s[r.end():]

# 3. RealizeHallChunks and UpdateRuntimeLighting: the outer catch
s = outer_catch(s, 'CG_RealizeHallChunks_d__72', [], 'RealizeHallChunks')
s = outer_catch(s, 'CG_UpdateRuntimeLighting_d__97', [], 'UpdateRuntimeLighting')

write(P, s)
print(f'{N}: GridLevelGenerator (Load catch and finally, GenerateAsync 3 inner catches, RealizeHallChunks and UpdateRuntimeLighting catches)')
