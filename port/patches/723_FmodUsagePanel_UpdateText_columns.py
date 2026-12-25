"""FmodUsagePanel.UpdateText: the three usage columns are formatted by this panel again (see port/REPAIRS.md #723).

The machine code (v200609, UpdateText 0x4f788d4) calls FormatColumn (0x4f78a98) three times, at 0x4f789d0, 0x4f78a0c,
and 0x4f78a48, with the column header literal in x1 and a stack copy of the matching sample in x2, and writes each result
to its label's text. x0 is left as the previous call left it, because FormatColumn never reads its receiver: the call
is this.FormatColumn(...). The recovered C# called it on a decompiler placeholder that throws at run time, so the panel
set its event count label and then threw on every update (before its timer reset), and the three usage columns never
showed. Each placeholder receiver becomes this, and the method's note about the unrecovered part goes. Found by shape
inside UpdateText: the placeholder receiver of the FormatColumn calls (exactly three).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 723
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/TempScripts/FmodUsagePanel.cs'
if not os.path.exists(path(P)):
    print(f'{N}: FmodUsagePanel not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private void UpdateText\(\w+ \w+, \w+ \w+, \w+ \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: UpdateText(...) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
rx = re.compile(r'(?m)^(?P<pre>\t+string \w+ = )__Rewind\.Opaque<FmodUsagePanel>\("__undefined\(\)"\)(?P<post>\.FormatColumn\("[^"\n]*", \w+\);)[ \t]*$')
ms = list(rx.finditer(body))
if len(ms) != 3:
    raise SystemExit(f'{N}: placeholder receivers of FormatColumn x{len(ms)} (expected 3)')
body = rx.sub(lambda g: f"{g['pre']}this{g['post']} {TAG}: FormatColumn on this (0x4f789d0, 0x4f78a0c, 0x4f78a48)", body)
if '__Rewind.Opaque' in body or '__undefined' in body:
    raise SystemExit(f'{N}: another placeholder is left in UpdateText')
notes = list(re.finditer(r'(?m)^\t+__Rewind\.Note\("[^"\n]*not recovered[^"\n]*"\);[ \t]*\r?\n', body))
if len(notes) != 1:
    raise SystemExit(f'{N}: the method note x{len(notes)} (expected 1)')
body = body[:notes[0].start()] + body[notes[0].end():]
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: FmodUsagePanel.UpdateText formats its 3 usage columns on this (note removed)')
