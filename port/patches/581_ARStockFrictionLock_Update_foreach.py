"""ARStockFrictionLock.Update: the foreach over the stock's grab points (see port/REPAIRS.md #581). RUNTIME. New in game
build v200609 (the friction-lock stock).

When the lock's own grab point is held and the hand presses trigger and grip without a grab point to return to, the
hand is moved to the first stock grab point that is not null. Rewind wrote the foreach as `while (true) { try {...}
catch (Exception) { effect; break; } effect; return; }` with the foreach's finally left as two effects (a call to the
unidentified native 0x40F56B0), so the first such press threw.

Machine code of v200609 (0x4E4316C, loop 0x4E43500..0x4E43638): enumerator = _stock.GrabPoints.GetEnumerator();
MoveNext through IEnumerator (interface slot lookup, 0x4E4355C) false -> finally -> return; Current through
IEnumerator<GrabPoint> (0x4E435C0); `current != null` (Object.op_Inequality 0x4E435E4) false -> next element; true ->
_grabPoint.MainHoldingHand.ForceGrab(_grabPoint.MainHoldingHand.HoldingInteractable (+0x150), current) (0x4E4362C)
-> finally -> return. 0x40F56B0 is the foreach's finally (v200599 0x40EA220, reference numbering 0x40DB350, the same
function #290 identified): disposes the enumerator through IDisposable and rethrows a pending exception. The landing
pad (0x4E43680) runs it and rethrows, so an exception leaves Update as it does from a foreach.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 581
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/ARStockFrictionLock.cs'
if not os.path.exists(path('Footlong')):
    print(f'{N}: Footlong not in this tree - nothing to do'); sys.exit(0)
if not os.path.exists(path(P)):
    raise SystemExit(f'{N}: {P} is missing (the stock came with v200609; look for it under a new name)')
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
nl = '\r\n' if '\r\n' in s else '\n'
a = s.find('IEnumerator<GrabPoint> enumerator = _stock.GrabPoints.GetEnumerator();')
if a < 0 or s.count('IEnumerator<GrabPoint> enumerator = _stock.GrabPoints.GetEnumerator();') != 1:
    raise SystemExit(f'{N}: the grab-point enumerator is not there exactly once')
a = s.rfind('\n', 0, a) + 1
# the loop ends at the `return;` after the second finally effect, then the closing brace of while (true)
# (the native is written in the numbering patch 000 maps to: 0x40DB350 in port/src, 0x40F56B0 in v200609's own)
fx = [m.start() for m in re.finditer(r'__Rewind\.Effect\("__native_0x(?:40DB350|40F56B0)\(__frame\(\), ', s[a:])]
if len(fx) != 2 or not s.startswith('0d', a + fx[0] + len('__Rewind.Effect("__native_0x40DB350(__frame(), ')) \
        or not s.startswith('BitConverter', a + fx[1] + len('__Rewind.Effect("__native_0x40DB350(__frame(), ')):
    raise SystemExit(f'{N}: the two finally effects were not found in the expected order')
e = a + fx[1]
r = s.find('return;', e)
close = s.find('}', r)
end = s.find('\n', close) + 1
old = s[a:end]
if old.count('while (true)') != 1 or old.count('ForceGrab(') != 1 or old.count('catch (Exception)') != 1:
    raise SystemExit(f'{N}: the loop does not have the expected shape')
ind = old[:len(old) - len(old.lstrip('\t'))]
L = [f'{TAG}: foreach with its finally (0x4E43500..0x4E43638); the first non-null grab point, then return',
     'foreach (GrabPoint current in _stock.GrabPoints)',
     '{',
     '\tif (current != null)',
     '\t{',
     '\t\tInteractionHand mainHoldingHand2 = _grabPoint.MainHoldingHand;',
     '\t\tmainHoldingHand2.ForceGrab(_grabPoint.MainHoldingHand.HoldingInteractable, current);',
     '\t\tbreak;',
     '\t}',
     '}',
     'return;']
s = s[:a] + ''.join(ind + l + nl for l in L) + s[end:]
write(P, s)
print(f'{N}: grab-point foreach rebuilt')
