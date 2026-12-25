"""ItemSpawner.InitializeProvider: the catch that logs a failed provider start, and the builder's own catch, are back
(see port/REPAIRS.md #727).

The machine code (v200609, <InitializeProvider>d__81.MoveNext 0x4f5a204) covers every call of the body (the provider's
Initialize through its interface, GetAwaiter, IsCompleted, AwaitOnCompleted, the awaited result at 0x4f5a2d8, the
Unity object test, IsCurrentApp, CurrentAppState, and the virtual ApplyState) with landing pads 0x4f5a3f4..0x4f5a42c
that go to a handler testing for System.Exception (0x4f5a458). It logs the exception with Debug.LogError (0x4f5a49c)
and goes to the normal completion (0x4f5a4a4 -> 0x4f5a340: state -2, SetResult), leaving the loading flag set. Around
that sits the async builder's catch (0x4f5a4e8..0x4f5a54c: state -2, SetException). The hand-written state machine in
the recovered C# had neither, so when the item spawner's directory provider failed to start, the exception escaped
MoveNext into the app opening code (or into Unity's continuation) instead of one error line in the log, and the
returned Awaitable never completed. The body is wrapped in both handlers as compiled. Found by shape: the MoveNext of
the CG_InitializeProvider_d__81 state machine, from the read of the this field to the SetResult call.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 727
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/VendOS/ItemSpawner/ItemSpawner.cs'
if not os.path.exists(path(P)):
    print(f'{N}: ItemSpawner not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
d = s.find('private struct CG_InitializeProvider_d__81 : IAsyncStateMachine')
if d < 0:
    raise SystemExit(f'{N}: the InitializeProvider state machine not found')
sm_end = _block_end(s, s.index('{', d))
m = re.compile(r'private void MoveNext\(\)\s*\{').search(s, d, sm_end)
if not m:
    raise SystemExit(f'{N}: its MoveNext not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
st = list(re.finditer(r'(?m)^(?P<i>\t+)ItemSpawner \w+ = CG__4__this;[ \t]*\r?\n', body))
en = list(re.finditer(r'(?m)^(?P<i>\t+)CG__1__state = -2;[ \t]*\r?\n(?P=i)CG__t__builder\.SetResult\(\);[ \t]*\r?\n', body))
if len(st) != 1 or len(en) != 1 or st[0]['i'] != en[0]['i'] or st[0].start() > en[0].start():
    raise SystemExit(f'{N}: the body of MoveNext does not have the expected shape')
if re.search(r'\bcatch\s*\(', body) or 'SetException(' in body:
    raise SystemExit(f'{N}: MoveNext already has a handler')
i = st[0]['i']
eol = '\r\n' if '\r\n' in s else '\n'
inner = body[st[0].start():en[0].start()]
inner_lines = inner.split('\n')
if inner_lines[-1] != '':
    raise SystemExit(f'{N}: unexpected text before the completion')
ind = '\n'.join((('\t\t' + l) if l.strip() else l) for l in inner_lines[:-1]) + '\n'
new = (f'{i}try {TAG}: the async builder\'s catch (0x4f5a4e8..0x4f5a54c){eol}'
       f'{i}{{{eol}'
       f'{i}\ttry {TAG}: the handler at 0x4f5a424 covers the whole body{eol}'
       f'{i}\t{{{eol}'
       + ind +
       f'{i}\t}}{eol}'
       f'{i}\tcatch (Exception CG_ex) {TAG}{eol}'
       f'{i}\t{{{eol}'
       f'{i}\t\tDebug.LogError(CG_ex); {TAG}: logged, then the normal completion (0x4f5a49c){eol}'
       f'{i}\t}}{eol}'
       f'{i}}}{eol}'
       f'{i}catch (Exception CG_ex2) {TAG}{eol}'
       f'{i}{{{eol}'
       f'{i}\tCG__1__state = -2; {TAG}{eol}'
       f'{i}\tCG__t__builder.SetException(CG_ex2); {TAG}{eol}'
       f'{i}\treturn; {TAG}{eol}'
       f'{i}}}{eol}')
body = body[:st[0].start()] + new + body[en[0].start():]
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: ItemSpawner.InitializeProvider has its 2 handlers (LogError, SetException)')
