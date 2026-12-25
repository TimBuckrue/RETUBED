"""Utils.CreateSkewableTRS: a child's matrix is its parent's matrix times its local TRS (see port/REPAIRS.md #832).

The machine code (v200609, CreateSkewableTRS 0x91c2274), when the target has a parent, writes the recursive result for
the parent to sp+0x108 (0x91c2394/0x91c2398), builds the local TRS (0x91c2410), copies the parent result to the left
operand (0x91c2434..0x91c2440, x0 at 0x91c241c) and the local TRS to the right one (x1 at 0x91c2420), multiplies
(0x91c2444), and returns the product. The recovered C# keeps the recursive result in a local it never reads and
multiplies a default (all-zero) matrix instead, so every transform with a parent got the zero matrix (authoring code
the game does not call). The product's left operand becomes the recursive result, and the unused default matrix's
declaration goes. Found by shape: inside CreateSkewableTRS, the recursive call on the parent, the product of a local
with the TRS after it (exactly one), and the left operand's only declaration as a default matrix.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 832
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'TechniePhysicsCreator/Technie/PhysicsCreator/Utils.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Utils not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public static Matrix4x4 CreateSkewableTRS\(Transform (?P<t>\w+)\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: CreateSkewableTRS(Transform) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rec = list(re.finditer(r'Matrix4x4 (?P<r>\w+) = CreateSkewableTRS\(' + m['t'] + r'\.parent\);', s[a:b]))
if len(rec) != 1:
    raise SystemExit(f'{N}: the recursive call on the parent x{len(rec)} (expected 1)')
r = rec[0]['r']
rx = re.compile(r'(?m)^(?P<i>\t+)Matrix4x4 (?P<p>\w+) = (?P<z>\w+) \* (?P<l>\w+);(?P<eol>\r?\n)')
ms = [x for x in rx.finditer(s, a + rec[0].end(), b) if x['z'] != r]
if len(ms) != 1:
    raise SystemExit(f'{N}: the product after the recursive call x{len(ms)} (expected 1)')
x = ms[0]
z = x['z']
if not re.search(r'Matrix4x4 ' + x['l'] + r' = Matrix4x4\.TRS\(', s[a + rec[0].end():x.start()]):
    raise SystemExit(f'{N}: the right operand is not the local TRS')
dec = list(re.finditer(r'(?m)^\t+Matrix4x4 ' + z + r' = default;\r?\n', s[a:b]))
uses = re.findall(r'\b' + z + r'\b', s[a:b])
if len(dec) != 1 or len(uses) != 2:
    raise SystemExit(f'{N}: {z} is not only a default declaration and the product (declarations x{len(dec)}, uses x{len(uses)})')
new = f"{x['i']}Matrix4x4 {x['p']} = {r} * {x['l']}; {TAG}: the parent's matrix times the local TRS{x['eol']}"
s = s[:x.start()] + new + s[x.end():]
d = dec[0]
s = s[:a + d.start()] + s[a + d.end():]
write(P, s)
print(f'{N}: Utils.CreateSkewableTRS multiplies the parent matrix (1 product, 1 unused declaration removed)')
