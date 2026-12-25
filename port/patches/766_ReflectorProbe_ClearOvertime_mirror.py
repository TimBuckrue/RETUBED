"""ReflectorProbe.ClearOvertime: the second step clears the mirror texture (see port/REPAIRS.md #766).

The machine code (v200609, the iterator's MoveNext 0x4fdf678) makes the pair's render texture active on the first
step (state 0: the field at +0x20, 0x4fdf6ac) and the pair's mirror texture on the second (state 1: +0x28, the
pair's second field, 0x4fdf6c0), and clears the active texture after each (RenderTexture.set_active 0x4fdf6cc,
GL.Clear 0x4fdf6f0). Repair 069's hand edit of the second step read the pair's first field, so the render texture
was cleared twice and the mirror never; it also left the mirror read in an unused local. The second step now makes
the mirror active. The game never starts this coroutine (no caller of ClearOvertime in the machine code or the C#),
so nothing a player sees changes. Found by shape inside the ClearOvertime state machine: the unused mirror local and
the render texture assignment tagged by 069 right after it.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 766
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Reflector/ReflectorProbe.cs'
if not os.path.exists(path(P)):
    print(f'{N}: ReflectorProbe not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'class \w*ClearOvertime\w* : IEnumerator<object>[^{]*\{', s)
if not m:
    raise SystemExit(f'{N}: the ClearOvertime state machine not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)RenderTexture (?P<l>\w+) = (?P<p>\w+)\.Mirror;\r?\n\t+RenderTexture\.active = (?P=p)\.Render; // REPAIRED \(port/REPAIRS\.md #069\)[^\n]*?(?P<eol>\r?\n)')
hs = list(rx.finditer(s, a, b))
if len(hs) != 1:
    raise SystemExit(f'{N}: the second step\'s texture assignment x{len(hs)} (expected 1)')
h = hs[0]
if re.search(rf'\b{re.escape(h["l"])}\b', s[h.end():b]):
    raise SystemExit(f'{N}: the mirror local is used later')
s = s[:h.start()] + f"{h['i']}RenderTexture.active = {h['p']}.Mirror; {TAG}: the pair's mirror texture on the second step{h['eol']}" + s[h.end():]
write(P, s)
print(f'{N}: ClearOvertime makes the mirror texture active on its second step (1 line)')
