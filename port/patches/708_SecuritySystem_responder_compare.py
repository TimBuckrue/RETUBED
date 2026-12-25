"""SecuritySystem.SpawnAlertSosigs: the responders' distance comparer orders NaN as Single.CompareTo does (see port/REPAIRS.md #708).

The sort callback (v200609, <SpawnAlertSosigs>b__43_1 0x50c3b78) stores the first squared distance as a float
(0x50c3c1c) and returns System.Single.CompareTo of it with the second (0x50c3c7c). CompareTo (0x892e880) gives -1, 0,
or 1 for numbers, and orders NaN below every number (-1 when only the first is NaN, 1 when only the second is, 0 when
both are). Repair 561 rounded both distances into float locals (kept) but returned a three-way compare of them that
calls a NaN distance equal to everything, so an extruder at a NaN position sorted differently (and the comparer was
not a total order). The return now calls CompareTo on the two float locals. Found by shape: the one comparison lambda
in SpawnAlertSosigs whose return is the nested -1 / 1 / 0 compare of the local named by repair 561's tag line.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 708
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/SecuritySystem.cs'
if not os.path.exists(path(P)):
    print(f'{N}: SecuritySystem not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
rx = re.compile(r'return (?P<a>\w+) < (?P<b>port561Other) \? -1 : \((?P=a) > (?P=b) \? 1 : 0\);')
ms = list(rx.finditer(s))
if len(ms) != 1:
    raise SystemExit(f'{N}: the responders comparer return x{len(ms)} (expected 1)')
g = ms[0]
decl = re.findall(r'(?m)^\t+float ' + g['a'] + r' = \(float\)\(', s[:g.start()])
if not decl:
    raise SystemExit(f'{N}: the first distance local {g["a"]} is not a float local before the return')
s = s[:g.start()] + f'return {g["a"]}.CompareTo({g["b"]}); {TAG}: Single.CompareTo, NaN first' + s[g.end():]
write(P, s)
print(f'{N}: SecuritySystem responder comparer uses Single.CompareTo (1 site)')
