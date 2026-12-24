"""Facility.PlayerEnteredGrinderToHub: the two catch clauses lose their exception-object stack stores (see
port/REPAIRS.md #583). RUNTIME. New code in game build v200609 (the grinder back to the Hub scores the loot the player
carries).

v200609 scores every scoreable item the player carries when the player takes the grinder back to the Hub
(Player.GetAllStorables, each item through ScanExtractedItemRecursive inside its own try / catch that logs "Error when
scoring extracted item. See next error for details." and the exception), and wraps the game mode extension's
OnLevelFinished / OnRunFinished in a try / catch that logs the exception. In both catch clauses IL2CPP keeps the
caught exception in an indexed slot of its frame (the exception-tracking stack of nested handlers; the same kind of
store #069 removed from UpdateManager.RunUpdates); Rewind lifted the stores as `__Rewind.Effect("__store8(__address((
__frame() + ...)), eN)")`, which throws NotSupportedException inside the catch. So one item that failed to score ended
the method there: the level results, the score, and Extracted(toHub: true) never ran. The stores have no meaning in C#
(the slot is only read by IL2CPP's own unwinding), so they are removed; the counters around them stay as recovered
(they only index the slot). Found by shape: in PlayerEnteredGrinderToHub, effect statements that store an exception
temporary at an indexed frame address, inside a catch clause. The method must have exactly two.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 583
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/Facility.cs'
if not os.path.exists(path('Footlong')):
    print(f'{N}: Footlong not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public void PlayerEnteredGrinderToHub\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: PlayerEnteredGrinderToHub not found')
a = m.end() - 1
b = _block_end(s, a)
body = s[a:b]
rx = re.compile(r'(?m)^(?P<i>\t+)__Rewind\.Effect\("__store8\(__address\(\(__frame\(\) \+ \([^"]*<< 3\)\)\), e\d+\)"\);\r?\n')
ms = list(rx.finditer(body))
if len(ms) != 2:
    raise SystemExit(f'{N}: expected two exception stack stores in PlayerEnteredGrinderToHub, found {len(ms)}')
for mm in ms:
    if body.rfind('catch (Exception', 0, mm.start()) < body.rfind('try', 0, mm.start()):
        raise SystemExit(f'{N}: a stack store is not inside a catch clause')
for mm in reversed(ms):
    body = body[:mm.start()] + f'{mm["i"]}{TAG}: the exception-object stack store of this catch dropped\n' + body[mm.end():]
write(P, s[:a] + body + s[b:])
print(f'{N}: Facility.PlayerEnteredGrinderToHub: two catch clauses without their stack stores')
