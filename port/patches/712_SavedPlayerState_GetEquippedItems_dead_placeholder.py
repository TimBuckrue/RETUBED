"""SavedPlayerState.GetEquippedItems: the dead placeholder after the iterator's return is removed (see port/REPAIRS.md #712).

The iterator's MoveNext (v200609, <GetEquippedItems>d__10.MoveNext 0x4f90708) returns its result at the common exit
(0x4f90938); the only other code there is the fault handler's path (0x4f90b20: Dispose, then rethrow of the stored
exception), which an exception reaches, never the normal exit. The recovered C# kept a decompiler leftover at that
exit: a test of a local that is never assigned (so it always returned) followed by a placeholder effect and a
placeholder throw that would have thrown Rewind's own exception had they run. The exit now returns the result, the
never-assigned local is gone, and so is the method's "not recovered" note, which named that placeholder (the fault
handler itself stays unreconstructed: it only runs the same finallies the consumer's Dispose runs). No behavior
changes. Found by shape inside the GetEquippedItems iterator's MoveNext: the one `if (x == 0L) return result != 0;`
whose next statements are the placeholder effect and the placeholder throw of x.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 712
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/Serialization/SavedPlayerState.cs'
if not os.path.exists(path(P)):
    print(f'{N}: SavedPlayerState not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
c = list(re.finditer(r'private sealed class CG_GetEquippedItems_d__\d+ : [^\n]*\{', s))
if len(c) != 1:
    cs = list(re.finditer(r'private sealed class CG_GetEquippedItems_d__\d+\b[^\n]*\r?\n\t*\{', s))
    if len(cs) != 1:
        raise SystemExit(f'{N}: the GetEquippedItems iterator class x{len(cs)} (expected 1)')
    c = cs
ca = c[0].end() - 1
cb = _block_end(s, ca)
m = list(re.finditer(r'private unsafe bool MoveNext\(\)\s*\{', s[ca:cb]))
if len(m) != 1:
    raise SystemExit(f'{N}: the iterator MoveNext x{len(m)} (expected 1)')
a = ca + m[0].end() - 1
b = _block_end(s, a)
t = s[a:b]
rx = re.compile(r'(?m)^(?P<i>\t+)if \((?P<v>\w+) == 0L\)\r?\n\t+\{\r?\n\t+return (?P<r>\w+) != 0;\r?\n\t+\}\r?\n'
                r'\t+__Rewind\.Effect\("[^"\n]*"\);\r?\n\t+throw __Rewind\.Reference<Exception>\((?P=v)\);(?P<eol>\r?\n)')
ms = list(rx.finditer(t))
if len(ms) != 1:
    raise SystemExit(f'{N}: the dead placeholder exit x{len(ms)} (expected 1)')
g = ms[0]
v = g['v']
t = t[:g.start()] + f'{g["i"]}return {g["r"]} != 0; {TAG}: the exit returns; the dead placeholder is gone{g["eol"]}' + t[g.end():]
if len(re.findall(r'\b' + v + r'\b', t)) != 1:
    raise SystemExit(f'{N}: {v} is used elsewhere in MoveNext')
t, k = re.subn(r'(?m)^\t+long ' + v + r' = 0L;\r?\n', '', t)
if k != 1:
    raise SystemExit(f'{N}: the declaration of {v} x{k} (expected 1)')
if '__Rewind.' in t.replace('__Rewind.Note(', ''):
    raise SystemExit(f'{N}: another placeholder is left in MoveNext')
t, k = re.subn(r'(?m)^\t+__Rewind\.Note\("[^"\n]*not recovered[^"\n]*"\);\r?\n', '', t)
if k != 1:
    raise SystemExit(f'{N}: the not-recovered note x{k} (expected 1)')
s = s[:a] + t + s[b:]
write(P, s)
print(f'{N}: SavedPlayerState.GetEquippedItems MoveNext: dead placeholder, its local, and the note removed (1 site)')
