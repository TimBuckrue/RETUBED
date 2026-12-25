"""HallTileLightProbes.GetWorldSpaceProbePosition: the transform is read before the probe position (see port/REPAIRS.md
#850). The machine code (0x4d8aba8) calls get_transform (0x4d8abbc) before the array's null and bounds checks; the C#
read the array first. Found by shape (machine code comparison sweep, third pass).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 850
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/HallTileLightProbes.cs'
if not os.path.exists(path(P)):
    print(f'{N}: HallTileLightProbes not in this tree - nothing to do'); sys.exit(0)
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


a, b = body(r'public Vector3 GetWorldSpaceProbePosition\(int \w+\)', 'GetWorldSpaceProbePosition(int)')
m = one(r'^(?P<i>\t+)Vector3 (?P<v>\w+) = new Vector3\r?\n', 'the position', a, b)
r = one(r'^(?P<i>\t+)return transform\.TransformPoint\((?P<v>\w+)\);(?P<e>\r?\n)', 'the return', a, b)
e = r['e']
s = s[:r.start()] + f"{r['i']}return portTransform{N}.TransformPoint({r['v']}); {TAG}{e}" + s[r.end():]
s = s[:m.start()] + f"{m['i']}Transform portTransform{N} = transform; {TAG}: the receiver first, as compiled{e}" + s[m.start():]
write(P, s)
print(f'{N}: HallTileLightProbes.GetWorldSpaceProbePosition reads the transform first')
