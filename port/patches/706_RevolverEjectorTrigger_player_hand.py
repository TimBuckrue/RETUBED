"""RevolverEjectorTrigger.OnTriggerEnter: the player's hand lookup is made, so a missing player stops it (see port/REPAIRS.md #706).

The machine code (v200609, OnTriggerEnter 0x4ea936c), after TryGetComponent of the hand collider succeeds, reads the
collider's hand (0x4ea944c, HandCollider +0x68), takes Singleton<Player>.I (0x4ea9454) and null-checks the result
(0x4ea9458, to the NullReferenceException thrower): what is left of an inlined Player call on that hand whose result is
unused (Player.GetInteractionHand, a pure field select). The recovered C# kept only a discarded read of the singleton,
so with no player the method went on and could start an ejection where the game throws before any state changes. The
discarded read becomes the discarded hand lookup on the player. Found by shape: the one discarded Singleton<Player>.I
read in OnTriggerEnter(Collider), after the TryGetComponent<HandCollider>(out x) test that names the component local.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 706
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/RevolverEjectorTrigger.cs'
if not os.path.exists(path(P)):
    print(f'{N}: RevolverEjectorTrigger not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private void OnTriggerEnter\(Collider \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: OnTriggerEnter(Collider) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
t = s[a:b]
comp = re.findall(r'TryGetComponent<HandCollider>\(out (\w+)\)', t)
reads = list(re.finditer(r'(?m)^(?P<i>\t+)_ = Singleton<Player>\.I;', t))
if len(comp) != 1 or len(reads) != 1:
    raise SystemExit(f'{N}: hand collider TryGetComponent x{len(comp)}, discarded player read x{len(reads)} (expected 1 each)')
g = reads[0]
t = t[:g.start()] + f'{g["i"]}_ = Singleton<Player>.I.GetInteractionHand({comp[0]}.hand); {TAG}: the player is dereferenced' + t[g.end():]
s = s[:a] + t + s[b:]
write(P, s)
print(f'{N}: RevolverEjectorTrigger.OnTriggerEnter dereferences the player (1 site)')
