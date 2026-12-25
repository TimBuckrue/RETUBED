"""ActionLock.Update: the call of UpdateCyclic dereferences the bolt again (see port/REPAIRS.md #637).

The machine code (v200609, ActionLock.Update 0x4e3e750), after the grab points' maximum position is stored, loads the
bolt field (0x4e3e7e8, field +0x60) and null-checks it (0x4e3e7ec, to the NullReferenceException thrower) before the
tail call of UpdateCyclic (0x4e3e7f4). The float argument registers are never set for that call (UpdateCyclic,
0x4e3e844, reads neither them nor the bolt argument), so the original read members of the bolt for the two position
arguments and the optimizer kept only their null check. The recovered C# (repair #069 put the bolt back as the first
argument) passed the bolt without touching it and made-up constants for the positions, so with a null bolt (the
firearm's GetCyclicBolt returned null for the lock's bolt index; Awake then throws after creating the cyclic event) the
PC kept updating the lock's position and its event every frame where the game throws in Update and stops there. The
call now reads the bolt once and passes its PosNrm and PosNrmPrev (trivial getters), which throws for a null bolt as
the game does; UpdateCyclic still ignores the values, and the two locals that held the made-up constants are removed
(lines only removed: the new call lines carry the tag). Normal play (a bolt set) behaves the same. Found by shape inside
Update(): the one call of UpdateCyclic with the bolt field and two float locals.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 637
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/ActionLock.cs'
if not os.path.exists(path(P)):
    print(f'{N}: ActionLock not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
ms = list(re.finditer(r'private (?:unsafe )?void Update\(\)\s*\{', s))
if len(ms) != 1:
    raise SystemExit(f'{N}: Update() x{len(ms)} (expected 1)')
a = ms[0].end() - 1
b = _block_end(s, a)
rx = re.compile(r'(?m)^(?P<i>\t+)UpdateCyclic\(bolt, (?P<c>\w+), (?P<p>\w+)\);(?P<tail>[^\n]*)\n')
cs = list(rx.finditer(s, a, b))
if len(cs) != 1:
    raise SystemExit(f'{N}: the UpdateCyclic call in Update x{len(cs)} (expected 1)')
x = cs[0]
if re.search(r'\bCyclicBolt cyclicBolt\b', s[a:b]):
    raise SystemExit(f'{N}: Update already has a local named cyclicBolt')
i = x['i']
new = (f"{i}CyclicBolt cyclicBolt = bolt; {TAG}: the bolt is read once and dereferenced (0x4e3e7e8 / 0x4e3e7ec)\n"
       f"{i}UpdateCyclic(cyclicBolt, cyclicBolt.PosNrm, cyclicBolt.PosNrmPrev); {TAG}: a null bolt throws before the call"
       + (f" ({x['tail'].strip().lstrip('/').strip()})" if x['tail'].strip() else '') + "\n")
s = s[:x.start()] + new + s[x.end():]
# the two position locals only held the made-up constants: drop their declarations and stores (no other use)
b = _block_end(s, a)
m = s[a:b]
for v in (x['c'], x['p']):
    st = list(re.finditer(r'(?m)^\t+(?:float )?' + v + r' = -?\d+f;\n', m))
    if len(st) != 2 or len(re.findall(r'\b' + v + r'\b', m)) != 2:
        raise SystemExit(f'{N}: the position local {v} does not have the expected shape')
    for y in reversed(st):
        m = m[:y.start()] + m[y.end():]
s = s[:a] + m + s[b:]
write(P, s)
print(f'{N}: ActionLock.Update - UpdateCyclic gets the bolt\'s positions, a null bolt throws (1 site)')
