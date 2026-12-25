"""SosigSkeleton.CalculateBounds: an exception from the bone loop passes on unchanged after EndSample (see port/REPAIRS.md #716).

The machine code (v200609, CalculateBounds 0x4de7b00) has try { bone loop } finally { EndSample }: the catch-all
landing pad (0x4de7eec) keeps the exception, the common exit runs EndSample when the marker's handle is set
(0x4de7dc0..0x4de7dcc), and the kept exception is rethrown with Exception::Rethrow (0x4de7e7c, 0x48acf34), not raised
anew. The recovered C# emulated the finally by catching, storing the exception, and throwing the stored object after
EndSample, which resets its stack trace on the PC player, so a logged exception from the loop lost its inner frames.
The handler now ends the sample itself and rethrows; the normal path is unchanged. Found by shape inside
CalculateBounds(): the one catch that stores its exception and jumps to the label whose block ends the profiler
sample of the marker local.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 716
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/SosigSkeleton.cs'
if not os.path.exists(path(P)):
    print(f'{N}: SosigSkeleton not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public Bounds CalculateBounds\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: CalculateBounds() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
t = s[a:b]
rx = re.compile(r'(?m)^(?P<i>\t+)catch \(Exception (?P<ex>\w+)\)\r?\n(?P=i)\{\r?\n(?P<j>\t+)(?P<st>\w+) = (?P=ex);\r?\n'
                r'(?:\t+\w+ = 0L?;\r?\n)*\t+goto (?P<lab>\w+);\r?\n(?P=i)\}(?P<eol>\r?\n)')
ms = list(rx.finditer(t))
if len(ms) != 1:
    raise SystemExit(f'{N}: the storing catch x{len(ms)} (expected 1)')
g = ms[0]
end = re.search(r'(?m)^\t+' + g['lab'] + r':\r?\n\t+if \(\(long\)(?P<mk>\w+)\.Handle != 0L\)\r?\n\t+\{\r?\n\t+ProfilerUnsafeUtility\.EndSample\((?P=mk)\.Handle\);', t)
if not end or not re.search(r'throw ' + g['st'] + r';', t[end.end():]):
    raise SystemExit(f'{N}: the EndSample block at {g["lab"]} and the throw of {g["st"]} not found')
mk, i, j, eol = end['mk'], g['i'], g['j'], g['eol']
new = (f'{i}catch (Exception) {TAG}: the finally of the game, then rethrow{eol}{i}{{{eol}'
       f'{j}if ((long){mk}.Handle != 0L) {TAG}{eol}{j}{{ {TAG}{eol}'
       f'{j}\tProfilerUnsafeUtility.EndSample({mk}.Handle); {TAG}{eol}{j}}} {TAG}{eol}'
       f'{j}throw; {TAG}: the same exception with its trace{eol}{i}}}{eol}')
t = t[:g.start()] + new + t[g.end():]
s = s[:a] + t + s[b:]
write(P, s)
print(f'{N}: SosigSkeleton.CalculateBounds ends the sample and rethrows in its handler (1 site)')
