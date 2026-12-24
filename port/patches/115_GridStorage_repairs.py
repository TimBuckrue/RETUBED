"""GridStorage: the inventory grid (see port/REPAIRS.md #115). RUNTIME. Runs after 099 and 105.

GridStorage holds every grid inventory - sosig loot, backpacks, storage crates. In a Facility level the hall patrols
spawn with loot and store it, and GridStorage.CheckOverlap threw (`__struct_bits(t4)`), aborting level generation's
post pass: the player was never placed. Repaired:
* packed Vector2Int temporaries -> the variable they hold, through #105's PortBits_Footlong.Of (the recovered packed
  arithmetic around them then computes what the game computed): `one` in the GridStored constructor and in both
  overlap checks, rectPos in rectMax, rectMin / rectSize / one2 in the saved-state overlap, gridSize in Expand, the
  item's grid size in TryCloseFitInGrid (rotation swaps x and y), min / max in the two center computations, rectMin
  in RestoreState (both coordinates non-negative), the probed cell in GetNearbyGridStored
* the two SpringDamp[,] grids (cell press-in animation): allocated [gridSize.x, gridSize.y] in InitGrid and indexed
  [x, y] in InitGrid, ResetSprings and UpdateAnimations (Rewind printed neither the allocation nor the indexing:
  element (i, j) at data + 32 + (j + i * bounds[1].length) * 8)
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #115)'
BITS = 'global::Footlong.PortCompat.PortBits_Footlong.Of'
P = os.path.join('Footlong', 'Footlong', 'GridStorage.cs')
s = read(P)
done = []


def tl(needle, mapping, tag, count=1):
    """on the line(s) containing `needle`: __struct_bits(<temp>) -> the variable's real bits"""
    global s
    lines = s.split('\n')
    hits = [i for i, l in enumerate(lines) if _resolve(l, needle) in l]
    if len(hits) != count: raise SystemExit(f'115: {tag}: {len(hits)} lines contain {needle!r}')
    for i in hits:
        for t, expr in mapping.items():
            n = 0
            for typ in ('long', 'ulong'):
                pat = f'__Rewind.Opaque<{typ}>("__struct_bits({t})")'
                n += lines[i].count(_resolve(lines[i], pat))
                lines[i] = lines[i].replace(_resolve(lines[i], pat), f'(({typ}){BITS}({expr}))')
            if not n: raise SystemExit(f'115: {tag}: no {t} on line {i + 1}')
        lines[i] += ' ' + TAG
    s = '\n'.join(lines)
    done.append(tag)


def sub(old, new, tag, count=1):
    global s
    if s.count(_resolve(s, old)) != count: raise SystemExit(f'115: {tag}: {s.count(_resolve(s, old))} x {old[:70]!r}')
    s = s.replace(_resolve(s, old), new)
    done.append(tag)


tl(_anchor('A1:72:1:5:129:b8acf9ffb8b9a3af:b8acf9ffb8b9a3af1b226b1f:b163faf56ae4781873d754c6'),  # anchor: 1 line(s) of GridStorage.cs, GridStored
   {'t1': 'vector2Int2', 't0': 'vector2Int'}, 'GridStored.center')
tl(_anchor('A1:88:1:264:46:def1771804c2def2:def1771804c2def2bbbb689e:36c8d64784e23d5860299df9'), {'t3': 'one'}, 'GridStored ctor')  # anchor: 1 line(s)
tl('(uint)(rectSize.x + vector2Int.x + -1))', {'t0': 'vector2Int'}, 'rectMax')
tl('- (__Rewind.Opaque<long>("__struct_bits(t4)") & -4294967296L)) >> 32;', {'t4': 'one'}, 'overlap checks', count=2)
tl(_anchor('A1:599:1:257:27:a4c65bca9eb51235:a4c65bca9eb51235dabd403a:22110c1735ff0d83445f5c53'), {'t12': 'rectSize', 't11': 'rectMin', 't13': 'one2'}, 'saved-state overlap')  # anchor: 1 line(s) of GridStorage.cs, SavedItem.CheckOverlap
tl(_anchor('A1:937:1:3:95:c4aa7268587237ec:c4aa7268587237ecf0401210:2a64c09b3ef2e7e3cd8fe1a3'), {'t2': 'vector2Int'}, 'Expand')  # anchor: 1 line(s)
# TryCloseFitInGrid: the item's grid size (a packed Vector2Int temporary) on the rotated line and the unrotated one;
# found by shape inside the method (the temporary is t23 in v200599, t22 in v200609)
_m = re.search(r'private bool TryCloseFitInGrid\(', s)
if not _m: raise SystemExit('115: TryCloseFitInGrid not found')
_body = s[_m.start():s.index('\n\t\t}\n', _m.start())]
_ts = sorted(set(re.findall(r'__struct_bits\((t\d+)\)', _body)))
if len(_ts) != 1 or _body.count(f'__struct_bits({_ts[0]})') != 2 or 'Vector2Int vector2Int = (size = storable.GetGridSize());' not in _body:
    raise SystemExit(f'115: TryCloseFitInGrid: expected one packed temporary of the grid size twice, found {_ts}')
tl(f'(ulong)(__Rewind.Opaque<long>("__struct_bits({_ts[0]})") << 32);', {_ts[0]: 'vector2Int'}, 'TryCloseFitInGrid rotation')
tl(f'= __Rewind.Opaque<ulong>("__struct_bits({_ts[0]})");', {_ts[0]: 'vector2Int'}, 'TryCloseFitInGrid size')
tl(_anchor('A1:1858:1:5:30:8e1c8da32ca7c71e:8e1c8da32ca7c71e52f632c4:2584465bc63c76e287f28549'), {'t13': 'max', 't12': 'min'}, 'GetHoveringStored center')  # anchor: 1 line(s) of GridStorage.cs, CG_UpdateAnimsDelayed_d__65.Remove
tl(_anchor('A1:2378:1:35:65:e6870973f5ca2864:e6870973f5ca2864a0e8d13c:9eb341ceba3ce43d14394131'), {'t10': 'max', 't9': 'min'}, 'UpdateAnimations center')  # anchor: 1 line(s) of GridStorage.cs, CG_UpdateAnimsDelayed_d__65.GetHoveringStored
_m = re.search(r'public void RestoreState\(SavedState state\)', s)
if not _m: raise SystemExit('115: RestoreState not found')
_body = s[_m.start():s.index('\n\t\t}\n', _m.start())]
_ts = re.findall(r'__Rewind\.Opaque<long>\("__struct_bits\((t\d+)\)"\) & -9223372034707292160L\)', _body)
if len(_ts) != 1: raise SystemExit(f'115: RestoreState: expected one sign test of a packed rectMin, found {_ts}')
# the sign test of both coordinates (t7 in v200599; t6 in v200609, inside the per-item try the game added)
tl(f'if ((__Rewind.Opaque<long>("__struct_bits({_ts[0]})") & -9223372034707292160L)', {_ts[0]: 'rectMin'}, 'RestoreState non-negative')
tl(_anchor('A1:2826:1:7:84:4910fd9ccba58327:4910fd9ccba583276c9db787:2e0eadf6cbc1b6ab2c26d286'), {'t8': 'cell'}, 'GetNearbyGridStored')  # anchor: 1 line(s) of GridStorage.cs, CG_UpdateAnimsDelayed_d__65.GetNearbyGridStored

# SpringDamp[,] grids
sub(_anchor('A1:865:2:3:134:5ebfe0623670ecba:4dcdf859d96caf407db2e512:9d220a8da1baf6acb88b7df9'),  # anchor: 2 line(s) of GridStorage.cs, CG_UpdateAnimsDelayed_d__65.InitGrid
    f'gridSclSprings = new SpringDamp[gridSize.x, gridSize.y]; {TAG}', 'alloc scl')
sub(_anchor('A1:867:2:3:136:602956d99bc68bdb:b3fced38821f149d436d50b8:c39c149e410bf6d432fdee0e'),  # anchor: 2 line(s) of GridStorage.cs, CG_UpdateAnimsDelayed_d__65.InitGrid
    f'gridPosSprings = new SpringDamp[gridSize.x, gridSize.y]; {TAG}', 'alloc pos')
s, n = re.subn(r'__Rewind\.Effect\("__store8\(__address\(\(__address\(__reference_arithmetic\(\(t24 [^\n]*', f'array[num3, num5] = springDamp; {TAG}', s)
s, k = re.subn(r'__Rewind\.Effect\("__store8\(__address\(\(__address\(__reference_arithmetic\(\(t26 [^\n]*', f'array2[num3, num5] = springDamp2; {TAG}', s)
if (n, k) != (1, 1): raise SystemExit(f'115: InitGrid stores {n} {k}')
done.append('InitGrid stores')
s, n = re.subn(r'__Rewind\.Opaque<SpringDamp>\("__load8\(__address\(\(__address\(__reference_arithmetic\(\(t8 [^"]*"\)\.Reset\(1f\);', f'array[num2, num4].Reset(1f); {TAG}', s)
s, k = re.subn(r'__Rewind\.Opaque<SpringDamp>\("__load8\(__address\(\(__address\(__reference_arithmetic\(\(t9 [^"]*"\)\.Reset\(0f\);', f'array2[num2, num4].Reset(0f); {TAG}', s)
if (n, k) != (1, 1): raise SystemExit(f'115: ResetSprings {n} {k}')
done.append('ResetSprings')
reps = [
    (r'long bits = __Rewind\.Opaque<long>\("__load8\(__address\(\(__address\(__reference_arithmetic\(\(t25 [^\n]*', f'SpringDamp bits = array[cell.x, cell.y]; {TAG}'),
    (r'__Rewind\.Reference<SpringDamp>\(bits\)\.Update\(', 'bits.Update('),
    (r'long bits2 = __Rewind\.Opaque<long>\("__load8\(__address\(\(__address\(__reference_arithmetic\(\(t27 [^\n]*', f'SpringDamp bits2 = array2[cell.x, cell.y]; {TAG}'),
    (r'__Rewind\.Reference<SpringDamp>\(bits2\)\.Update\(', 'bits2.Update('),
    (r'__Rewind\.Opaque<SpringDamp>\("__load8\(__address\(\(__address\(__reference_arithmetic\(\(t29 [^"]*"\)\.Position', 'array3[cell.x, cell.y].Position'),
    (r'__Rewind\.Opaque<SpringDamp>\("__load8\(__address\(\(__address\(__reference_arithmetic\(\(t31 [^"]*"\)\.Position', 'array4[cell.x, cell.y].Position'),
]
for pat, new in reps:
    s, n = re.subn(pat, new, s)
    if n != 1: raise SystemExit(f'115: UpdateAnimations {pat[:50]}: {n}')
done.append('UpdateAnimations springs')

write(P, s)
left = len(re.findall(r'__Rewind\.(?:Opaque|Effect|Reference)', s))
print(f'115: GridStorage: {len(done)} repairs; __Rewind placeholders left: {left}')
