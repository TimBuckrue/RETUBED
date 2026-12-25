"""_TransformBetweenDataStructures.Triangle3ToMesh: each triangle's three indices are added with List.Add (see port/REPAIRS.md #762).

The machine code (v200609, Triangle3ToMesh 0x4fd6a4c) adds the three indices of each triangle to the index list with
three inlined List<int>.Add calls: one version increment per add (0x4fd6d68, 0x4fd6d9c or 0x4fd6dc8, 0x4fd6dfc or
0x4fd6e28), the store when there is room, and AddWithResize (0x6c9c870, which leaves the version alone) when the
array is full (0x4fd6db4, 0x4fd6e14, 0x4fd6e68). The recovered C# rebuilt the adds with raw list fields but kept real
Add calls on the grow paths and for the third index, so the list's version rose by four or five per triangle instead
of three. The stored indices, the count, and the mesh were the same (the list is a local that is never enumerated),
so nothing a player sees changes; the stores now match. The block becomes three List.Add calls with the same
values. Found by shape inside Triangle3ToMesh: from the raw items read of the index list to its last Add call.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 762
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Habrador_Computational_Geometry/_TransformBetweenDataStructures.cs'
if not os.path.exists(path(P)):
    print(f'{N}: _TransformBetweenDataStructures not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public static Mesh Triangle3ToMesh\(HashSet<Triangle3> \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: Triangle3ToMesh not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
st = list(re.compile(r'(?m)^(?P<i>\t+)int\[\] \w+ = global::Footlong\.PortCompat\.PortRaw_Footlong\.Of\((?P<l>\w+)\)\._items;\r?\n').finditer(s, a, b))
if len(st) != 1:
    raise SystemExit(f'{N}: the raw items read of the index list x{len(st)} (expected 1)')
st = st[0]
l = st['l']
en = list(re.compile(rf'(?m)^\t+{re.escape(l)}\.Add\((?P<n>\w+)\);(?P<eol>\r?\n)(?=\t+(?P=n) \+= 3;)').finditer(s, st.end(), b))
if len(en) != 1:
    raise SystemExit(f'{N}: the last Add before the index step x{len(en)} (expected 1)')
en = en[0]
block = s[st.start():en.end()]
n = en['n']
if (block.count('._version++') != 4 or block.count(f'{l}.Add(') != 3 or not re.search(rf'= {n} \+ -2;', block)
        or not re.search(rf'= {n} \+ -1;', block) or block.count('\n') > 40):
    raise SystemExit(f'{N}: the hand-built adds do not have the expected shape')
i, eol = st['i'], en['eol']
new = (f'{i}{l}.Add({n} - 2); {TAG}: the first index{eol}'
       f'{i}{l}.Add({n} - 1); {TAG}: the second index{eol}'
       f'{i}{l}.Add({n}); {TAG}: the third index{eol}')
s = s[:st.start()] + new + s[en.end():]
write(P, s)
print(f'{N}: Triangle3ToMesh adds the three indices with List.Add (1 block)')
