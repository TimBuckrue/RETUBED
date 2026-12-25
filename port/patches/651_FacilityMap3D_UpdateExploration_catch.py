"""FacilityMap3D.UpdateExploration: the exploration work runs inside its try / catch, the state machine inside the builder's (see port/REPAIRS.md #651).

The machine code (v200609, the state machine's MoveNext 0x509dac8) has two handlers. The inner one (0x509e278) covers
the whole exploration work after the two flag stores: the resume dispatch, the layer and cell loops, the mesh loop,
the icons, the awaits, and UpdateMapBounds (0x509e560). It tests the thrown object against System.Exception
(0x509e2a8), logs the literal at 0x509e2e8 and then the exception, both with the map as context (0x509e2f8, 0x509e308),
and joins the normal path at 0x509e564, which clears updatingExploration (0x509e568) and completes the Awaitable. The
outer one (0x509dc88 -> 0x509e354) is the builder's: state -2 and SetException (0x509e3b4). The early exit when the map
is not constructed goes straight to the completion (0x509dbc4 -> 0x509e56c) without the flag store. The recovered
C#, a hand-lifted state machine struct, had neither handler: any exception in the work left updatingExploration set,
so Update never started another exploration update and the map stopped revealing explored cells for the rest of the
level, with no log and the exception thrown out of MoveNext. The work is wrapped in try / catch (Exception) with the
two logs, the flag store follows it, and the whole body sits in the builder's catch, as the machine code has it.
Found by shape inside the UpdateExploration state machine's MoveNext: the state read, the entry block on states 3 and
above, the completion block, and the UpdateMapBounds / flag store / jump to the completion.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 651
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/FacilityMap3D.cs'
MSG = 'Error when updating exploration on FacilityMap3D. See next error for details.'
if not os.path.exists(path(P)):
    print(f'{N}: FacilityMap3D not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
st = re.search(r'private struct CG_UpdateExploration_d__\d+ : IAsyncStateMachine\s*\{', s)
if not st:
    raise SystemExit(f'{N}: the UpdateExploration state machine not found')
m = re.compile(r'private void MoveNext\(\)\s*\{').search(s, st.end())
if not m or m.start() > _block_end(s, st.end() - 1):
    raise SystemExit(f'{N}: its MoveNext not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a + 1:b - 1]
tail_ws = re.search(r'(\t*)$', body).group(1)
body = body[:len(body) - len(tail_ws)]
if re.search(r'(?m)^\s*try\b', body):
    raise SystemExit(f'{N}: MoveNext already has a try')
eol = '\r\n' if '\r\n' in body else '\n'

hm = list(re.finditer(r'(?m)^(?P<i>\t+)(?P<map>\w+) \w+ = CG__4__this;\r?\n(?P=i)int (?P<st>\w+) = CG__1__state;\r?\n', body))
if len(hm) != 1:
    raise SystemExit(f'{N}: the state read x{len(hm)} (expected 1)')
h = hm[0]
i, mapv = h['i'], re.search(r'(\w+) = CG__4__this', h.group(0)).group(1)
em = re.compile(r'(?m)^' + i + r'if \(\(uint\)' + h['st'] + r' >= 3u\)\r?\n').match(body, h.end())
if not em:
    raise SystemExit(f'{N}: the entry block does not follow the state read')
e_open = body.index('{', em.end())
e_end = _block_end(body, e_open)
e_end = body.index('\n', e_end) + 1
entry = body[h.end():e_end]
if entry.count('goto IL_0664;') != 1 or entry.count('.updatingExploration = true;') != 1:
    raise SystemExit(f'{N}: the entry block does not have the expected shape')
work = body[e_end:]
done = re.compile(r'(?m)^(?P<j>\t+)IL_0664:\r?\n(?P=j)CG__1__state = -2;\r?\n(?P=j)CG__t__builder\.SetResult\(\);\r?\n(?P=j)return;\r?\n')
dm = list(done.finditer(work))
if len(dm) != 1:
    raise SystemExit(f'{N}: the completion block x{len(dm)} (expected 1)')
work = work[:dm[0].start()] + work[dm[0].end():]
bm = re.compile(r'(?m)^(?P<j>\t+)(?P<o>' + mapv + r')\.UpdateMapBounds\(\);\r?\n(?P=j)(?P=o)\.updatingExploration = false;\r?\n(?P=j)goto IL_0664;\r?\n')
bl = list(bm.finditer(work))
if len(bl) != 1:
    raise SystemExit(f'{N}: the UpdateMapBounds block x{len(bl)} (expected 1)')
j = bl[0]['j']
work = (work[:bl[0].start()] + f'{j}{mapv}.UpdateMapBounds();{eol}{j}goto end_IL_0653; {TAG}: the flag is cleared after the try{eol}'
        + work[bl[0].end():])
if 'IL_0664' in work:
    raise SystemExit(f'{N}: the work still jumps to the completion block')

def indent(t, k):
    return ''.join(('\t' * k + ln) if ln.strip() else ln for ln in t.splitlines(True))

new = (body[:h.end()]
       + f'{i}try {TAG}: the builder\'s catch (0x509dc88 -> 0x509e354){eol}{i}{{{eol}'
       + indent(entry, 1)
       + f'{i}\ttry {TAG}: the exploration work is covered by the handler at 0x509e278{eol}{i}\t{{{eol}'
       + indent(work, 2)
       + f'{i}\t}}{eol}'
       + f'{i}\tcatch (Exception portException{N}) {TAG}: logged with the map as context{eol}{i}\t{{{eol}'
       + f'{i}\t\tDebug.LogError("{MSG}", {mapv}); {TAG}{eol}'
       + f'{i}\t\tDebug.LogError(portException{N}, {mapv}); {TAG}{eol}'
       + f'{i}\t}}{eol}'
       + f'{i}\tend_IL_0653:{eol}'
       + f'{i}\t{mapv}.updatingExploration = false; {TAG}: after the work, on the normal and the catch path{eol}'
       + f'{i}\tIL_0664:;{eol}'
       + f'{i}}}{eol}'
       + f'{i}catch (Exception portBuilderException{N}) {TAG}{eol}{i}{{{eol}'
       + f'{i}\tCG__1__state = -2; {TAG}{eol}'
       + f'{i}\tCG__t__builder.SetException(portBuilderException{N}); {TAG}{eol}'
       + f'{i}\treturn; {TAG}{eol}'
       + f'{i}}}{eol}'
       + f'{i}CG__1__state = -2;{eol}'
       + f'{i}CG__t__builder.SetResult();{eol}')
# the closing brace line of the method keeps its own indentation
new = new + tail_ws
s = s[:a + 1] + new + s[b - 1:]
write(P, s)
print(f'{N}: FacilityMap3D.UpdateExploration has its exploration catch and the builder\'s catch (2 handlers)')
