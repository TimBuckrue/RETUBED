"""VfxManager.Start: the async builder's catch around the warm-up is back (see port/REPAIRS.md #731).

The machine code (v200609, <Start>d__5.MoveNext 0x4e3d704) covers the whole warm-up with the compiler's outer handler:
its landing pads (0x4e3e544, 0x4e3e52c, and the inner finally chains 0x4e3dcc4 -> 0x4e3dd78) end at 0x4e3ddbc, which
tests for System.Exception (0x4e3dde4), sets the state to -2 (0x4e3de14), clears the warm-up root field (+0x30,
0x4e3de18), and hands the exception to AsyncVoidMethodBuilder.SetException (0x4e3de2c), which raises it on Unity's
synchronization context. The recovered C# state machine had no handler, so an exception in the warm-up (a def's
WaitForAllPrefabsAsync or GetImpactPrefab, a faulted awaiter, the pool or InstantiateAsync) escaped MoveNext itself, out
of Start on the first step or out of the awaiter continuation later, with the state and the root left as they were. The
inner finally blocks of the machine code only dispose a list enumerator (an empty method) and the enum values
enumerator when it is IDisposable (an array enumerator is not), so they are not rebuilt. The body is wrapped in the
catch; its normal end leaves the handler by a jump to the completion, as compiled. Found by shape: the MoveNext of
CG_Start_d__5, from its first statement after the note to its end, and its one completion block.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 731
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/VfxManager.cs'
if not os.path.exists(path(P)):
    print(f'{N}: VfxManager not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
d = s.find('private struct CG_Start_d__5 : IAsyncStateMachine')
if d < 0:
    raise SystemExit(f'{N}: the Start state machine not found')
sm_end = _block_end(s, s.index('{', d))
m = re.compile(r'private (?:unsafe )?void MoveNext\(\)\s*\{').search(s, d, sm_end)
if not m:
    raise SystemExit(f'{N}: its MoveNext not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
if re.search(r'\bcatch\s*\(', body) or 'SetException(' in body:
    raise SystemExit(f'{N}: MoveNext already has a handler')
note = re.search(r'(?m)^(?P<i>\t+)__Rewind\.Note\("[^"\n]*"\);[ \t]*\r?\n', body)
if not note:
    raise SystemExit(f'{N}: the note line of MoveNext not found')
i = note['i']
start = note.end()
done = list(re.finditer(r'(?m)^' + i + r'CG_warmupRoot_5__2 = null;[ \t]*\r?\n' + i + r'CG__1__state = -2;[ \t]*\r?\n' + i
                        + r'CG__t__builder\.SetResult\(\);[ \t]*\r?\n' + i + r'return;[ \t]*(?P<eol>\r?\n)', body))
if len(done) != 1:
    raise SystemExit(f'{N}: the completion block x{len(done)} (expected 1)')
eol = done[0]['eol']
close = body.rstrip().rfind('}')
tail = body[:close]
last = re.search(r'(?m)(?P<g>^' + i + r'goto \w+;[ \t]*\r?\n)[ \t]*\Z', tail)
if not last:
    raise SystemExit(f'{N}: MoveNext does not end with a jump')
end_at = last.end('g')
lbl = f'IL_port{N}_done'
inner = (body[start:done[0].start()] + f'{i}goto {lbl}; {TAG}: the normal end leaves the handler for the completion{eol}'
         + body[done[0].end():end_at])
inner_lines = inner.split('\n')
if inner_lines[-1] != '':
    raise SystemExit(f'{N}: unexpected text at the end of MoveNext')
ind = '\n'.join((('\t' + l) if l.strip() else l) for l in inner_lines[:-1]) + '\n'
new = (f'{i}try {TAG}: the async builder\'s catch (0x4e3ddbc){eol}'
       f'{i}{{{eol}'
       + ind +
       f'{i}}}{eol}'
       f'{i}catch (Exception CG_ex) {TAG}{eol}'
       f'{i}{{{eol}'
       f'{i}\tCG__1__state = -2; {TAG}: 0x4e3de14{eol}'
       f'{i}\tCG_warmupRoot_5__2 = null; {TAG}: 0x4e3de18{eol}'
       f'{i}\tCG__t__builder.SetException(CG_ex); {TAG}: 0x4e3de2c{eol}'
       f'{i}\treturn; {TAG}{eol}'
       f'{i}}}{eol}'
       f'{i}{lbl}: {TAG}: the completion{eol}'
       f'{i}CG_warmupRoot_5__2 = null;{eol}'
       f'{i}CG__1__state = -2;{eol}'
       f'{i}CG__t__builder.SetResult();{eol}')
body = body[:start] + new + body[end_at:]
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: VfxManager.Start has the builder\'s catch (SetException)')
