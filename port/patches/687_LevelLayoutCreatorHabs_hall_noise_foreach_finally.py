"""LevelLayoutCreatorHabs.CreateLevelLayout: the hall noise loop disposes its enumerator in a finally (see port/REPAIRS.md #687).

The machine code (v200609, <CreateLevelLayout>d__35.MoveNext 0x4fb7278) runs the loop over the hallway cells of
layer 1 (the Where enumerator over the grid's AllCoords, 0x4fb9f50..0x4fba114) as a foreach with a finally: the
normal exit (0x4fba11c) and the catch-all landing pads of the loop body (0x4fba5ac and 0x4fba5c4, selector test at
0x4fba5cc) both run the block at 0x4fba128, which disposes the enumerator through IDisposable when the state copy is
negative (0x4fba130, 0x4fba1dc), and an exception is then thrown on (0x4fba1e0, 0x4fba494) to the method's outer
catch. The recovered C# disposed it only after a normal exit, so an exception in the loop (MoveNext, Current, the
cell size, PerlinNoise, ReadCell, WriteCell) left the enumerator undisposed. Both enumerators are compiler-made
iterators with no cleanup of their own, so the level fails the same way; only the missing Dispose differed. The loop
goes into a try whose finally holds the existing Dispose test. Found by shape inside the d__35 state machine: the one
while loop over an IEnumerator<Vector2Int> followed by the state test and the conditional Dispose of that enumerator.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 687
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/PCG/LevelLayoutCreatorHabs.cs'
if not os.path.exists(path(P)):
    print(f'{N}: LevelLayoutCreatorHabs not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
ms = list(re.finditer(r'(?m)^(?P<i>\t+)while \((?P<e3>\w+)\.MoveNext\(\)\)(?P<eol>\r?\n)(?P=i)\{\r?\n(?P=i)\tVector2Int \w+ = (?P<e2>\w+)\.Current;', s))
if len(ms) != 1:
    raise SystemExit(f'{N}: the hall noise loop x{len(ms)} (expected 1)')
g = ms[0]
i, eol, e2 = g['i'], g['eol'], g['e2']
loop_end = _block_end(s, s.index('{', g.end('eol')))
tail = re.compile(r'(?P<eol>\r?\n)' + i + r'if \(0 > (?P<n>\w+)\)\r?\n' + i + r'\{\r?\n' + i + r'\t' + re.escape(e2) + r'\?\.Dispose\(\);\r?\n' + i + r'\}(?=\r?\n)')
t = tail.match(s, loop_end)
if not t:
    raise SystemExit(f'{N}: the conditional Dispose after the loop not found')
loop = s[g.start():loop_end]
loop = eol.join(('\t' + l) if l.strip() else l for l in loop.split(eol))
new = (f"{i}try {TAG}: the foreach finally{eol}{i}{{{eol}{loop}{eol}{i}}}{eol}"
       f"{i}finally {TAG}: disposes on an exception too{eol}{i}{{{eol}"
       f"{i}\tif (0 > {t['n']}){eol}{i}\t{{{eol}{i}\t\t{e2}?.Dispose();{eol}{i}\t}}{eol}{i}}}")
s = s[:g.start()] + new + s[t.end():]
write(P, s)
print(f'{N}: LevelLayoutCreatorHabs.CreateLevelLayout disposes the hall noise enumerator in a finally')
