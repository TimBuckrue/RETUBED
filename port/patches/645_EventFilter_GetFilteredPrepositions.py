"""EventFilter.GetFilteredPrepositions: the preposition lists are built instead of throwing (see port/REPAIRS.md #645).

The machine code (v200609, GetFilteredPrepositions 0x4d0e488) switches on objectType and builds a new List of
Preposition with inlined Add calls (_version++, a store at _items[_size] when there is room, AddWithResize otherwise):
  * Object and ItemEquipped (0x4d0e6b0): With, Without;
  * SosigIdentity, SosigProfile, Movement, and RefID (0x4d0e730): Is, IsNot;
  * StatusEffect (0x4d0e810): While, NotWhile;  Area (0x4d0e634): In, NotIn;
  * Distance and Time (0x4d0e4f8): GreaterThan, LessThan, then WithinRange, OutsideRange (joined at 0x4d0eb90);
  * Health (0x4d0e5a8): GreaterThan, LessThan, Is, IsNot, then WithinRange, OutsideRange;
  * any other value (0x4d0e88c): Enum.GetValues(typeof(Preposition)), a tail call.
The list is returned (0x4d0ec78) after the last store (0x4d0ec58). Rewind could not follow the store through the array
reference: on every list path the recovered C# indexed the array at count - 8 (out of range) and left a throwing
placeholder where the store is, so every type but the default threw. The method is rebuilt as the machine code runs it,
with List.Add (its fast path is what the machine code inlines; the _version count is the same). It is private and
nothing in the game calls it (an inspector dropdown source), so no player saw it. Found by its signature; the old body
must hold the placeholders.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 645
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/EventFilter.cs'
if not os.path.exists(path(P)):
    print(f'{N}: EventFilter not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
ms = list(re.finditer(r'(?m)^(?P<i>\t+)private IEnumerable GetFilteredPrepositions\(\)\n(?P=i)\{\n', s))
if len(ms) != 1:
    raise SystemExit(f'{N}: GetFilteredPrepositions() x{len(ms)} (expected 1)')
m = ms[0]
a = m.end() - 2
b = _block_end(s, a)
if s[a:b].count('__Rewind.Effect(') != 2 or 'Enum.GetValues(typeof(Preposition))' not in s[a:b]:
    raise SystemExit(f'{N}: GetFilteredPrepositions does not have the expected shape')
I = m['i']
T = '\t'
cases = [
    (['Object', 'ItemEquipped'], ['With', 'Without'], '0x4d0e6b0'),
    (['SosigIdentity', 'SosigProfile', 'Movement', 'RefID'], ['Is', 'IsNot'], '0x4d0e730'),
    (['StatusEffect'], ['While', 'NotWhile'], '0x4d0e810'),
    (['Area'], ['In', 'NotIn'], '0x4d0e634'),
    (['Distance', 'Time'], ['GreaterThan', 'LessThan', 'WithinRange', 'OutsideRange'], '0x4d0e4f8'),
    (['Health'], ['GreaterThan', 'LessThan', 'Is', 'IsNot', 'WithinRange', 'OutsideRange'], '0x4d0e5a8'),
]
L = ['{', f'{T}{TAG}: rebuilt from the machine code (0x4d0e488): one list per object type, Enum.GetValues otherwise',
     f'{T}List<Preposition> list;', f'{T}switch (objectType)', f'{T}{{']
for types, values, va in cases:
    for t in types:
        L.append(f'{T}case ObjectType.{t}:')
    L.append(f'{T}{T}list = new List<Preposition>(); {TAG}: {va}')
    for v in values:
        L.append(f'{T}{T}list.Add(Preposition.{v});')
    L.append(f'{T}{T}return list;')
L += [f'{T}default:', f'{T}{T}return Enum.GetValues(typeof(Preposition)); {TAG}: 0x4d0e88c', f'{T}}}', '}']
new = '\n'.join(L[:1] + [I + x for x in L[1:]])
s = s[:a] + new + s[b:]
write(P, s)
print(f'{N}: EventFilter.GetFilteredPrepositions - rebuilt, every object type returns its list (1 method)')
