"""ScoreSync.<Await>d__8<T>.SetStateMachine: only the builder call is left (see port/REPAIRS.md #861).

The machine code (v200609): the generic Await helper's Start (0x50e03e8) runs the state machine's MoveNext through the
generic context (0x6f63df0, a shared copy), and SetStateMachine is the function after it (0x6f64490). It reads the
class and its generic context, runs the class initialization check of a context class (0x6f644c0..0x6f644e0, runtime
plumbing, never logic), and tail-calls the builder's SetStateMachine with the argument (0x6f644fc..0x6f64510). Rewind
left the context reads as placeholders around the builder call, so the method threw. ScoreSync runs only on the Quest
platform (MetaPlatform), and repair 558 makes this state machine's MoveNext complete at once, so the runtime never asks
for SetStateMachine on PC: a player saw nothing. The placeholders and the note line go; the builder call stays. The
display class lambda of the same file is left as it is (its shared code was not found). Found by shape: the
SetStateMachine of the state machine that holds a request field and a timeout field.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 861
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong.Platforms.Meta/ScoreSync.cs'
if not os.path.exists(path(P)):
    print(f'{N}: ScoreSync not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
t = re.search(r'private struct CG_Await_d__8<T> : IAsyncStateMachine\s*\{', s)
if not t:
    raise SystemExit(f'{N}: the Await state machine not found')
ta, tb = t.end() - 1, _block_end(s, t.end() - 1)
ms = [x for x in re.finditer(r'private void SetStateMachine\(IAsyncStateMachine (?P<p>\w+)\)\s*\{', s) if ta < x.start() < tb]
if len(ms) != 1:
    raise SystemExit(f'{N}: SetStateMachine in the Await state machine x{len(ms)} (expected 1)')
m = ms[0]
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
call = list(re.finditer(r'(?m)^(?P<i>\t+)(?P<f>\w+)\.SetStateMachine\(' + re.escape(m['p']) + r'\);(?P<eol>\r?\n)', body))
if len(call) != 1 or body.count('__Rewind.') != 5:
    raise SystemExit(f'{N}: SetStateMachine does not have the expected shape')
c = call[0]
nl = '\r\n' if '\r\n' in s else '\n'
new = '{' + nl + f"{c['i']}{c['f']}.SetStateMachine({m['p']}); {TAG}: the generic context reads were runtime plumbing{c['eol']}" + body[c.end():]
s = s[:a] + new + s[b:]
write(P, s)
print(f'{N}: ScoreSync.<Await>d__8.SetStateMachine calls the builder only (4 placeholders and the note removed)')
