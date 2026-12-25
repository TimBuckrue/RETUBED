"""StickyShoe.RipOutOfHand: the read of the interactable's holding hands is back (see port/REPAIRS.md #722).

The machine code (v200609, RipOutOfHand 0x4e556ec) sets the rigidbody's collision detection mode to ContinuousDynamic
(0x4e55734) and then loads this.Interactable (field +0x20, 0x4e55738) and its holdingHands list (+0x60, 0x4e55740), each
with a reference null check that throws NullReferenceException (0x4e5573c, 0x4e55744), before it returns. Nothing else
of that statement survives (the method's one metadata item fits a shared List<InteractionHand> member whose inlined
result was unused). The recovered C# had only the collision mode line, so with an unassigned Interactable reference (or a
null holdingHands list) the PC build went on with that FixedUpdate's magnet forces where the Quest throws and skips them.
The patch adds a discarded read of the list's Count after the collision mode line, which performs the same two null
checks and nothing else. Found by shape: the body of RipOutOfHand() with its one collision mode store.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 722
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/StickyShoe.cs'
if not os.path.exists(path(P)):
    print(f'{N}: StickyShoe not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private void RipOutOfHand\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: RipOutOfHand() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
ms = list(re.finditer(r'(?m)^(?P<i>\t+)\w+\.Rigidbody\.collisionDetectionMode = CollisionDetectionMode\.ContinuousDynamic;[ \t]*(?P<eol>\r?\n)', s[a:b]))
if len(ms) != 1 or s[a:b].count(';') != 1:
    raise SystemExit(f'{N}: RipOutOfHand does not hold exactly the one collision mode store')
g = ms[0]
at = a + g.end()
new = f"{g['i']}_ = Interactable.holdingHands.Count; {TAG}: the null checks of Interactable and holdingHands (0x4e5573c, 0x4e55744){g['eol']}"
s = s[:at] + new + s[at:]
write(P, s)
print(f'{N}: StickyShoe.RipOutOfHand reads Interactable.holdingHands again (1 line)')
