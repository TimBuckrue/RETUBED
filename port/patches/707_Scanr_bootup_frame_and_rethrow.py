"""Scanr: the boot-up frame is indexed on both paths, and the points loop rethrows unchanged (see port/REPAIRS.md #707).

UpdateDisplay (v200609, 0x4ec6ec8), boot-up branch: the clamped frame index is bounds-checked against spritesPowerOn
(0x4ec706c..0x4ec7070, to the IndexOutOfRange thrower) before the progress is compared with 1.3 (0x4ec707c), and only
the element load is on the frame path (0x4ec71dc). The original indexes the array on both paths; the recovered C#
indexed it only on the frame path, so an empty frame array showed the blank sprite past 1.3 where the game throws. The
frame is read before the test, and the frame path uses it.

UpdateVFX (0x4ec7b08): the unscanned points loop sits in a try/finally that disposes the enumerator and passes the
same exception on (landing pads 0x4ec8854..0x4ec8860, Dispose at 0x4ec88a8, rethrow 0x48acf34 at 0x4ec894c). The
recovered C# caught it, stored it, and threw the stored object again, which resets its stack trace on the PC player.
The handler now rethrows (after the same Dispose), so a logged exception keeps the frames where it was thrown; the
stored-exception local, its throw, and the unreachable jump to that throw are removed (the rethrow line is tagged).

Found by shape: in UpdateDisplay, the one `if (!(1.3f < x))` whose first statement assigns an indexed array element;
in UpdateVFX, the one catch that disposes a local enumerator and stores its exception for a later throw.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 707
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/Scanr.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Scanr not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)


def body(sig):
    ms = list(re.finditer(sig, s))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {sig} x{len(ms)} (expected 1)')
    a = ms[0].end() - 1
    return a, _block_end(s, a)


# UpdateDisplay: the frame element is read before the 1.3 test
a, b = body(r'private void UpdateDisplay\(\)\s*\{')
t = s[a:b]
rx = re.compile(r'(?m)^(?P<i>\t+)if \(!\(1\.3f < \w+\)\)\r?\n\t+\{\r?\n(?P<j>\t+)(?P<lhs>\w+) = (?P<e>\w+\[\w+\]);(?P<eol>\r?\n)')
ms = list(rx.finditer(t))
if len(ms) != 1:
    raise SystemExit(f'{N}: UpdateDisplay: boot-up frame test x{len(ms)} (expected 1)')
g = ms[0]
var = f'portFrame{N}'
head = t[g.start():g.start('j')]
new = (f'{g["i"]}Sprite {var} = {g["e"]}; {TAG}: bounds-checked on both paths{g["eol"]}'
       + head + f'{g["j"]}{g["lhs"]} = {var}; {TAG}: the element read above{g["eol"]}')
t = t[:g.start()] + new + t[g.end():]
s = s[:a] + t + s[b:]

# UpdateVFX: the points loop handler rethrows instead of throwing the stored exception later
a, b = body(r'private void UpdateVFX\(\)\s*\{')
t = s[a:b]
rx = re.compile(r'(?m)catch \(Exception (?P<ex>\w+)\)\r?\n\t+\{\r?\n\t+\w+\.Dispose\(\);\r?\n(?:\t+bool \w+ = !\w+;\r?\n)?'
                r'\t+if \((?P=ex) != null\)\r?\n\t+\{\r?\n(?P<i>\t+)(?P<st>\w+) = (?P=ex);\r?\n\t+goto (?P<lab>\w+);(?P<eol>\r?\n)')
ms = list(rx.finditer(t))
if len(ms) != 1:
    raise SystemExit(f'{N}: UpdateVFX: disposing catch that stores its exception x{len(ms)} (expected 1)')
g = ms[0]
lab, st = g['lab'], g['st']
t = t[:g.start('i')] + f'{g["i"]}throw; {TAG}: rethrow after the Dispose, as the finally does{g["eol"]}' + t[g.end():]
# the stored exception's only other uses: the (unreachable) jump to its throw, the throw, and its declaration
t, k1 = re.subn(r'(?m)^\t+goto ' + lab + r';\r?\n\t+' + lab + r':\r?\n\t+throw ' + st + r';\r?\n', '', t)
t, k2 = re.subn(r'(?m)^\t+Exception ' + st + r';\r?\n', '', t)
if k1 != 1 or k2 != 1 or re.search(r'\b(' + st + '|' + lab + r')\b', t):
    raise SystemExit(f'{N}: UpdateVFX: the stored exception tail x{k1}, its declaration x{k2} (expected 1 each, no other use)')
s = s[:a] + t + s[b:]
write(P, s)
print(f'{N}: Scanr.UpdateDisplay reads the boot-up frame on both paths (1 site), UpdateVFX rethrows (1 site)')
