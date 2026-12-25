"""FacilityMap3D.MapMeshRoom.WriteExploration: the vertex is reached before the falloff test (see port/REPAIRS.md #852).
The machine code (0x509c6ec) null-checks vertices and bounds-checks vertices[index] (0x509caa4..0x509cab4) for every
explored entrance before it tests explorationFalloffDistance (0x509cab8); the C# touched the vertex only when the
distance was not 0. Found by shape (machine code comparison sweep, third pass).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 852
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/FacilityMap3D.cs'
if not os.path.exists(path(P)):
    print(f'{N}: FacilityMap3D not in this tree - nothing to do'); sys.exit(0)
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


m = one(r'^(?P<i>\t+)Vector3\[\] (?P<a>\w+) = vertices;\r?\n(?P=i)int (?P<d>\w+) = explorationFalloffDistance;(?P<e>\r?\n)(?P=i)float \w+;\r?\n(?P=i)if \((?P=d) != 0\)\r?\n(?P=i)\{\r?\n(?:[^\n]*\n){0,3}?[^\n]*?(?P=a)\[(?P<k>\w+)\]', 'the vertex use under the falloff test')
first = s.index('\n', m.start()) + 1
s = s[:first] + f"{m['i']}_ = {m['a']}[{m['k']}]; {TAG}: null and bounds checks before the falloff test, as compiled{m['e']}" + s[first:]
write(P, s)
print(f'{N}: FacilityMap3D.MapMeshRoom.WriteExploration reaches the vertex before the falloff test')
