"""SosigBody: the NaN pain log tests for NaN, and UpdateJoints dereferences every link (see port/REPAIRS.md #634).

Two sites of SosigBody, both read against the machine code (v200609):
  * TookDamage (0x502983c): after the pain value is computed (0x5029c0c, the damage times the pain sensitivity curve),
    0x5029c10..0x5029c24 compare the value's bits without the sign with 0x7f800001 and skip the "NaN pain" debug log
    when they are lower: the log runs exactly when the value is NaN (an inlined float.IsNaN). The recovered C# compared
    the absolute value with a NaN constant, which is false for every value, so the log never ran. The test becomes
    float.IsNaN on the same local. Only the debug log changes; the pain shudder and the aim penalty after it run the
    same either way.
  * UpdateJoints (0x502b940): each pass of the loop loads links[i] and null-checks it (0x502b9d4 / 0x502b9d8, to the
    NullReferenceException thrower) before the index tests (0x502b9dc i == 0, 0x502b9e8 i >= 3 with isHobbled,
    0x502b9f8 i >= 2 with isBackBroken): the original read the link's IsJointBroken before the i == 0 test, and the
    byte load itself was sunk into the i == 0 branch. The recovered C# tested the index first, so a null link at an
    index the hobbled or broken-back tests skip was passed over where the game throws. The condition's two operands
    swap places (the same truth value, the link read first). No shipped prefab has a null link, so no player sees it.
Found by shape: the NaN compare inside TookDamage's pain block (the local fed by the pain sensitivity curve), and the
index-or-broken test of the joint loop inside UpdateJoints(float); exactly one each.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 634
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/AI/SosigBody.cs'
if not os.path.exists(path(P)):
    print(f'{N}: SosigBody not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)


def body(sig):
    ms = list(re.finditer(sig, s))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {sig} x{len(ms)} (expected 1)')
    a = ms[0].end() - 1
    return a, _block_end(s, a)


# 1. TookDamage: the NaN pain log
a, b = body(r'(?:public|private|protected|internal)[\w ]* void TookDamage\([^)]*\)\s*\{')
rx = re.compile(r'(?m)^(?P<i>\t+)float (?P<v>\w+) = \w+ \* \w+\.Get\([^;\n]*\);\n'
                r'(?P=i)if \(System\.Math\.Abs\((?P=v)\) >= 0f / 0f\)\n')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the NaN pain test in TookDamage x{len(ms)} (expected 1)')
x = ms[0]
line2 = re.compile(r'(?m)^(?P<i>\t+)if \(System\.Math\.Abs\(\w+\) >= 0f / 0f\)\n').search(s, x.start(), x.end())
new = f"{x['i']}if (float.IsNaN({x['v']})) {TAG}: the log runs for a NaN pain value (0x5029c24)\n"
s = s[:line2.start()] + new + s[line2.end():]

# 2. UpdateJoints: the link is read before the index test
a, b = body(r'private void UpdateJoints\(float \w+\)\s*\{')
rx = re.compile(r'(?m)^(?P<i>\t+)if \((?P<n>\w+) != 0 \|\| !(?P<l>\w+)\.IsJointBroken\)\n')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the index-or-broken test in UpdateJoints x{len(ms)} (expected 1)')
x = ms[0]
new = (f"{x['i']}if (!{x['l']}.IsJointBroken || {x['n']} != 0) "
       f"{TAG}: the link is dereferenced first on every pass (0x502b9d8)\n")
s = s[:x.start()] + new + s[x.end():]

write(P, s)
print(f'{N}: SosigBody - TookDamage logs NaN pain for a NaN value, UpdateJoints reads each link first (2 sites)')
