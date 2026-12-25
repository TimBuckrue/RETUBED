"""BackwardRayJob.Execute: the cast profiler sample ends in a finally (see port/REPAIRS.md #772).

The machine code (v200609, Execute 0x4bc41a8) begins the cast marker's sample (0x4bc4290, when the marker handle is
not zero), keeps the handle in a guard on the stack (0x4bc42a0..0x4bc42b0), and covers every call from the source
collider lookup (0x4bc42e0) to the raycast command's constructor (0x4bc45f8) with landing pads (0x4bc4674..0x4bc46b0).
The handler ends the sample when the handle is not zero (0x4bc4628..0x4bc4634) and then rethrows (0x4bc4638, 0x4bc4670);
the other pad (0x4bc46dc) runs the guard's own end, which does the same. That is a try/finally around the cast block.
The recovered C# ended the sample only on the normal path (repair 065 removed the dead rethrow tail, not the finally),
so an exception inside the block left the profiler sample open. Profiling only, on an error path: nothing a player
sees. The block from just after the BeginSample test to the EndSample test becomes the try, and the EndSample test
its finally. Found by shape inside Execute(Entity, in LocalTransform, in ProjectileStepRemaining): the one BeginSample
test of a marker's handle, and the one jump to a label followed by the EndSample test of the same marker.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 772
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong.Ballistics/Footlong/Ballistics/BackwardRayJob.cs'
if not os.path.exists(path(P)):
    print(f'{N}: BackwardRayJob not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public unsafe void Execute\(Entity \w+, in LocalTransform \w+, in ProjectileStepRemaining \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: Execute(Entity, in LocalTransform, in ProjectileStepRemaining) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
begin = list(re.finditer(r'(?m)^(?P<i>\t+)if \(\(long\)(?P<m>\w+)\.Handle != 0L\)\r?\n\t+\{\r?\n\t+ProfilerUnsafeUtility\.BeginSample\((?P=m)\.Handle\);\r?\n\t+\}(?P<eol>\r?\n)', body))
if len(begin) != 1:
    raise SystemExit(f'{N}: the BeginSample test x{len(begin)} (expected 1)')
bg = begin[0]
mk, eol = bg['m'], bg['eol']
end = list(re.finditer(r'(?m)^(?P<i>\t+)goto (?P<l>IL_\w+);\r?\n\t+(?P=l):\r?\n(?P<test>(?P<j>\t+)if \(\(long\)' + mk
                       + r'\.Handle != 0L\)\r?\n\t+\{\r?\n\t+ProfilerUnsafeUtility\.EndSample\(' + mk + r'\.Handle\);\r?\n\t+\}\r?\n)', body))
if len(end) != 1:
    raise SystemExit(f'{N}: the jump to the EndSample test x{len(end)} (expected 1)')
en = end[0]
if en.start() < bg.end() or body.count('goto ' + en['l'] + ';') != 1:
    raise SystemExit(f'{N}: the EndSample label is not reached by exactly one jump after the BeginSample test')
i = bg['i']
if en['i'] != i or en['j'] != i:
    raise SystemExit(f'{N}: the BeginSample and EndSample tests are not in the same block')


def indent(text):
    return ''.join(('\t' + ln) if ln.strip() else ln for ln in text.splitlines(True))


inner = body[bg.end():en.start()]
new = (body[:bg.end()]
       + f'{i}try {TAG}: the cast block, as the original using of the marker{eol}{i}{{{eol}'
       + indent(inner)
       + f'{i}}}{eol}{i}finally {TAG}: the sample ends also when the block throws{eol}{i}{{{eol}'
       + indent(en['test'])
       + f'{i}}}{eol}'
       + body[en.end():])
s = s[:a] + new + s[b:]
write(P, s)
print(f'{N}: BackwardRayJob.Execute ends the cast sample in a finally (1 try/finally, {inner.count(chr(10))} lines covered)')
