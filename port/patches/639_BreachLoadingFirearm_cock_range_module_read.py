"""BreachLoadingFirearm.Update: the hammer cock ranges read their module before the equal-range test (see port/REPAIRS.md #639).

The machine code (v200609, BreachLoadingFirearm.Update 0x4e48f74) evaluates the module's position as the argument of an
inlined Mathf.InverseLerp: it null-checks the break action hinge (0x4e49a98 / 0x4e49a9c, field +0xb0) before the
range's x == y test (0x4e49aa4 / 0x4e49aa8), and the falling block (0x4e49ae4 / 0x4e49ae8, field +0xf0) before its
test (0x4e49af0 / 0x4e49af4). The recovered C# read the hinge's HingePosNrm and the block's PositionNrm only inside the
x != y branch, so a null module with an equal cock range went on where the game throws. Both modules are serialized
plain classes that Unity always creates, and the break action branch runs after the hinge's own Update earlier in the
same frame, so no player sees it; the order is put back anyway. Each position (a trivial getter) is read into a local
right after the range's two ends, and the division uses the local. Found by shape inside Update(): the two
InverseLerp blocks (the module local, the range's x and y, and the division by y - x); exactly one each.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 639
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/BreachLoadingFirearm.cs'
if not os.path.exists(path(P)):
    print(f'{N}: BreachLoadingFirearm not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
ms = list(re.finditer(r'(?:private|protected|public)[\w ]* void Update\(\)\s*\{', s))
if len(ms) != 1:
    raise SystemExit(f'{N}: Update() x{len(ms)} (expected 1)')
a = ms[0].end() - 1
b = _block_end(s, a)
n = 0
for typ, field, prop in (('BreakActionHingePhysical', 'breakActionHinge', 'HingePosNrm'),
                         ('FallingBlock', r'(?:this\.)?fallingBlock', 'PositionNrm')):
    rx = re.compile(r'(?m)^(?P<i>\t+)' + typ + r' (?P<mod>\w+) = ' + field + r';\n'
                    r'(?P=i)float (?P<x>\w+) = \w+\.x;\n'
                    r'(?P=i)float (?P<y>\w+) = \w+\.y;\n'
                    r'(?P<rest>(?:(?P=i)float \w+;\n)?(?P=i)if \((?P=x) != (?P=y)\)\n(?P=i)\{\n'
                    r'\t+float \w+ = \()(?P=mod)\.' + prop + r'(?P<tail> - (?P=x)\) / \((?P=y) - (?P=x)\);)')
    cs = list(rx.finditer(s, a, b))
    if len(cs) != 1:
        raise SystemExit(f'{N}: the {prop} cock range block in Update x{len(cs)} (expected 1)')
    x = cs[0]
    loc = x['mod'] + 'Pos'
    if re.search(r'\b' + loc + r'\b', s[a:b]):
        raise SystemExit(f'{N}: Update already has a local named {loc}')
    i = x['i']
    head = s[x.start():x.start('rest')]
    new = (head + f"{i}float {loc} = {x['mod']}.{prop}; {TAG}: the module is dereferenced before the x == y test\n"
           + x['rest'] + loc + x['tail'] + f' {TAG}')
    s = s[:x.start()] + new + s[x.end():]
    b = _block_end(s, a)
    n += 1
write(P, s)
print(f'{N}: BreachLoadingFirearm.Update - both cock ranges read their module first ({n} sites)')
