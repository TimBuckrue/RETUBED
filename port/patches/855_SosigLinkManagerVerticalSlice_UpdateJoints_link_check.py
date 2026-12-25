"""SosigLinkManagerVerticalSlice.UpdateJoints: each link is null-checked on every pass (see port/REPAIRS.md #855). The
machine code (0x4ded564) null-checks the list element (0x4ded62c) before the first-link test, for every index; the C#
dereferenced it only for index 0, so a null link at a skipped index did not throw as on the Quest. Found by shape
(machine code comparison sweep, third pass).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 855
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/SosigLinkManagerVerticalSlice.cs'
if not os.path.exists(path(P)):
    print(f'{N}: SosigLinkManagerVerticalSlice not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)


def one(rx, what, a=0, b=None):
    ms = list(re.compile(rx, re.M).finditer(s, a, len(s) if b is None else b))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {what} x{len(ms)} (expected 1)')
    return ms[0]


def body(sig, what):
    m = one(sig + r'\s*\{', what)
    return m.end() - 1, _block_end(s, m.end() - 1)


a, b = body(r'private void UpdateJoints\(float \w+\)', 'UpdateJoints(float)')
m = one(r'^(?P<i>\t+)SosigLinkVerticalSlice (?P<v>\w+) = \w+\[i\];(?P<e>\r?\n)', 'the element', a, b)
s = s[:m.end('e')] + f"{m['i']}if ({m['v']} == null) {TAG}: the element's null check on every pass, as compiled{m['e']}{m['i']}{{{m['e']}{m['i']}\tthrow new NullReferenceException();{m['e']}{m['i']}}}{m['e']}" + s[m.end('e'):]
write(P, s)
print(f'{N}: SosigLinkManagerVerticalSlice.UpdateJoints null-checks every link')
