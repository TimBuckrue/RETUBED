"""ItemSosigWearableDef.LinkMaterialOverride: GetAsset is called on the field itself (see port/REPAIRS.md #848).

The machine code (v200609, 0x4bee178) passes the address of the chosen field (+0x80, +0x40, +0xa0, or +0x60 of this
object) to ExternalReference<T>.GetAsset (0x4bee22c), so GetAsset's store of its cached asset fills the field's cache.
The recovered C# copied the struct into a local first, so the cache was written to the copy and every call looked the
asset up again. Each branch now returns GetAsset of its own field; the local and the shared tail go. Found by shape
inside LinkMaterialOverride (machine code comparison sweep, third pass).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 848
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong.Content.Definitions/Footlong/Content/ItemSosigWearableDef.cs'
if not os.path.exists(path(P)):
    print(f'{N}: ItemSosigWearableDef not in this tree - nothing to do'); sys.exit(0)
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


a, b = body(r'public SurfaceMaterialDef LinkMaterialOverride\(int \w+\)', 'LinkMaterialOverride(int)')
sites = list(re.compile(r'(?m)^(?P<i>\t+)(?P<v>\w+) = (?P<f>materialOverride\w+);\r?\n(?P=i)goto (?P<l>IL_\w+);(?P<e>\r?\n)').finditer(s, a, b))
if len(sites) != 4 or len({x['l'] for x in sites}) != 1 or len({x['v'] for x in sites}) != 1:
    raise SystemExit(f'{N}: the four field picks x{len(sites)}')
v, lab = sites[0]['v'], sites[0]['l']
tail = one(r'^\t+' + lab + r':\r?\n\t+return ' + v + r'\.GetAsset\(\);\r?\n', 'the shared tail', a, b)
decl = one(r'^\t+ExternalReference<SurfaceMaterialDef> ' + v + r';\r?\n', 'the local', a, b)
edits = [(x.start(), x.end(), f"{x['i']}return {x['f']}.GetAsset(); {TAG}: on the field, so its cache is filled{x['e']}") for x in sites]
edits += [(tail.start(), tail.end(), ''), (decl.start(), decl.end(), '')]
for st, en, rp in sorted(edits, reverse=True):
    s = s[:st] + rp + s[en:]
write(P, s)
print(f'{N}: ItemSosigWearableDef.LinkMaterialOverride calls GetAsset on the field (4 branches)')
