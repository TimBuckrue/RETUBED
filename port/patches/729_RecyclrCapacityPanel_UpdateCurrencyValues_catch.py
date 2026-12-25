"""RecyclrCapacityPanel.UpdateCurrencyValues: the cancellation catch and the builder's own catch are back (see
port/REPAIRS.md #729).

The machine code (v200609, <UpdateCurrencyValues>d__26.MoveNext 0x4f52134) covers every call of the loop (GetCurrency,
GetCurrencyCaps, the three UpdateResourceUI calls, NextFrameAsync, GetAwaiter, the awaited result at 0x4f52320,
IsCancellationRequested, isActiveAndEnabled, the Unity object test) with landing pads that go to 0x4f5245c. That
handler tests for OperationCanceledException (0x4f52474..0x4f52488, the class repair 172's kiosk catch uses) and on a
match goes to the normal completion (0x4f524b0 -> 0x4f5237c: state -2, SetResult, the same code the loop's end
reaches). Anything else goes on to the builder's catch (0x4f524f0..0x4f52554: System.Exception, state -2, SetException).
The hand-written state machine in the recovered C# had neither, so when the panel was destroyed while it waited for the
next frame, the cancellation escaped MoveNext into Unity's continuation runner and was logged as an exception (the
symptom repair 172 fixed for the kiosk panels), and any other fault was thrown out of the caller instead of completing
the Awaitable. The body is wrapped in both handlers; the loop's own end now leaves the handlers by a jump to the shared
completion, as compiled. Found by shape: the MoveNext of CG_UpdateCurrencyValues_d__26, from the read of the this field
to its last jump back into the loop, and its one completion block.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 729
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/VendOS/RecyclR/RecyclrCapacityPanel.cs'
if not os.path.exists(path(P)):
    print(f'{N}: RecyclrCapacityPanel not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
d = s.find('private struct CG_UpdateCurrencyValues_d__26 : IAsyncStateMachine')
if d < 0:
    raise SystemExit(f'{N}: the UpdateCurrencyValues state machine not found')
sm_end = _block_end(s, s.index('{', d))
m = re.compile(r'private void MoveNext\(\)\s*\{').search(s, d, sm_end)
if not m:
    raise SystemExit(f'{N}: its MoveNext not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
if re.search(r'\bcatch\s*\(', body) or 'SetException(' in body:
    raise SystemExit(f'{N}: MoveNext already has a handler')
st = list(re.finditer(r'(?m)^(?P<i>\t+)RecyclrCapacityPanel \w+ = CG__4__this;[ \t]*\r?\n', body))
if len(st) != 1:
    raise SystemExit(f'{N}: the this read x{len(st)} (expected 1)')
i = st[0]['i']
done = list(re.finditer(r'(?m)^' + i + r'CG__1__state = -2;[ \t]*\r?\n' + i + r'CG__t__builder\.SetResult\(\);[ \t]*\r?\n' + i + r'return;[ \t]*(?P<eol>\r?\n)', body))
if len(done) != 1:
    raise SystemExit(f'{N}: the completion block x{len(done)} (expected 1)')
eol = done[0]['eol']
# the end of the body: the closing brace of MoveNext
close = body.rstrip().rfind('}')
tail = body[:close]
last = re.search(r'(?m)(?P<g>^' + i + r'goto \w+;[ \t]*\r?\n)[ \t]*\Z', tail)
if not last:
    raise SystemExit(f'{N}: MoveNext does not end with a jump back into the loop')
end_at = last.end('g')
lbl = f'IL_port{N}_done'
inner = body[st[0].start():done[0].start()] + f'{i}goto {lbl}; {TAG}: the loop\'s end leaves the handlers for the shared completion{eol}' + body[done[0].end():end_at]
inner_lines = inner.split('\n')
if inner_lines[-1] != '':
    raise SystemExit(f'{N}: unexpected text at the end of MoveNext')
ind = '\n'.join((('\t\t' + l) if l.strip() else l) for l in inner_lines[:-1]) + '\n'
new = (f'{i}try {TAG}: the async builder\'s catch (0x4f524f0..0x4f52554){eol}'
       f'{i}{{{eol}'
       f'{i}\ttry {TAG}: the handler at 0x4f5245c covers the whole loop{eol}'
       f'{i}\t{{{eol}'
       + ind +
       f'{i}\t}}{eol}'
       f'{i}\tcatch (OperationCanceledException) {TAG}: canceled, then the normal completion (0x4f524b0){eol}'
       f'{i}\t{{{eol}'
       f'{i}\t}}{eol}'
       f'{i}}}{eol}'
       f'{i}catch (Exception CG_ex) {TAG}{eol}'
       f'{i}{{{eol}'
       f'{i}\tCG__1__state = -2; {TAG}{eol}'
       f'{i}\tCG__t__builder.SetException(CG_ex); {TAG}{eol}'
       f'{i}\treturn; {TAG}{eol}'
       f'{i}}}{eol}'
       f'{i}{lbl}: {TAG}: the shared completion (0x4f5237c){eol}'
       f'{i}CG__1__state = -2;{eol}'
       f'{i}CG__t__builder.SetResult();{eol}')
body = body[:st[0].start()] + new + body[end_at:]
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: RecyclrCapacityPanel.UpdateCurrencyValues has its 2 handlers (OperationCanceledException, SetException)')
