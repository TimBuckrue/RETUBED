"""CyclicBoltHandle.BoltTargetPos: the finally of the bolt handle loop only disposes the enumerator (see port/REPAIRS.md #658).

The machine code (v200609, BoltTargetPos 0x4f1d240) runs the finally of the loop over the bolt's handles at 0x4f1d71c:
it loads the enumerator, skips the Dispose call when it is null (0x4f1d720), and then rethrows a pending exception
(0x4f1d784) or goes on; it does nothing else. The recovered C# kept a placeholder in an else branch for the null
enumerator, which would throw its own exception in place of the original one. A List's enumerator is never null, so
no player could reach it; the else branch and the method's note about the unrecovered frame value go, and no
placeholder is left in the method. Found by shape inside BoltTargetPos: the one else branch of the enumerator's null
test in a finally that holds only the placeholder, and the method's note.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 658
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/FirearmModules/CyclicBoltHandle.cs'
if not os.path.exists(path(P)):
    print(f'{N}: CyclicBoltHandle not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public bool BoltTargetPos\(float \w+, float \w+, out float \w+, out float \w+, out float \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: BoltTargetPos not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
rx = re.compile(r'(?m)^(?P<i>\t+)if \((?P<e>\w+) != null\)\r?\n(?P=i)\{\r?\n(?P=i)\t(?P=e)\.Dispose\(\);(?P<eol>\r?\n)(?P=i)\}\r?\n'
                r'(?P<els>(?P=i)else\r?\n(?P=i)\{\r?\n(?P=i)\t\w+ = __Rewind\.Opaque<byte>\("[^"\n]*"\);\r?\n(?P=i)\}\r?\n)')
ms = list(rx.finditer(body))
if len(ms) != 1:
    raise SystemExit(f'{N}: the placeholder else branch x{len(ms)} (expected 1)')
g = ms[0]
disp = f"{g['i']}\t{g['e']}.Dispose();"
head = body[g.start():g.start('els')].replace(disp + g['eol'], f"{disp} {TAG}: a null enumerator only skips Dispose{g['eol']}", 1)
body = body[:g.start()] + head + body[g.end('els'):]
notes = list(re.finditer(r'(?m)^\t+__Rewind\.Note\("[^"\n]*"\);\r?\n', body))
if len(notes) != 1 or '__Rewind.' in body.replace(notes[0].group(0), ''):
    raise SystemExit(f'{N}: the method has {len(notes)} notes or another placeholder')
body = body.replace(notes[0].group(0), '', 1)
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: CyclicBoltHandle.BoltTargetPos: the finally only disposes, no placeholder left (1 branch, 1 note removed)')
