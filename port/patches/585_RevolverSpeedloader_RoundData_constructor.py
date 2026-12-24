"""RevolverSpeedloader's restore: the RoundData constructor inlined (see port/REPAIRS.md #585). Compile error CS7036
in game build v200609; the same repair #069 made in StripperClip's restore up to v200599.

v200609 changed the speedloader's restore of its saved rounds. IL2CPP inlined `new RoundData(itemDef)` (the
constructor sets def and fired = false), which Rewind wrote as a call of a parameterless constructor RoundData does
not have, followed by the two field stores. It becomes the constructor call again; the stores of `fired` after it
are the recovered ones. Found by shape: `RoundData <x> = new RoundData();` followed by `<x>.def = <item>;`, exactly
once in the file.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 585
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/RevolverSpeedloader.cs'
if not os.path.exists(path('Footlong')):
    print(f'{N}: Footlong not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
rx = re.compile(r'(?m)^(?P<i>\t+)RoundData (?P<x>\w+) = new RoundData\(\);\r?\n(?P=i)(?P=x)\.def = (?P<d>\w+);\r?\n')
ms = list(rx.finditer(s))
if len(ms) != 1:
    raise SystemExit(f'{N}: the inlined RoundData constructor x{len(ms)} (expected 1)')
m = ms[0]
write(P, s[:m.start()] + f'{m["i"]}RoundData {m["x"]} = new RoundData({m["d"]}); {TAG}: constructor inlined\n' + s[m.end():])
print(f'{N}: RevolverSpeedloader restore builds its rounds with the RoundData constructor')
