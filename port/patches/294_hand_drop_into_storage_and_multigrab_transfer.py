"""InteractionHand.Drop into a hovered storage, MultiGrabInstance hand transfer (see port/REPAIRS.md #294). RUNTIME.

1. InteractionHand.Drop (0x4C8986C), a player letting go of a storable item over a storage (holster, sling, bag,
   quick-belt slot) that accepts it: `hoveringStorage.Store(HoldingStorable, easeIn: true, ignoreTransform: false,
   isPlayerInput: true)` - IStorage slot 8 through the interface-dispatch thunk 0x4103314 (v200551 0x40F4444):
   0x4C89BD0 x2 = [this+0x238] (hoveringStorage, re-read), 0x4C89BE0 w0 = 8, x3 = x21 (= [this+0x160],
   <HoldingStorable>k__BackingField, loaded at 0x4C89928), w4 = 1, w5 = 0, w6 = 1; then the holster sound and haptics.
   Rewind left the call as an effect: dropping an item onto a holster never stored it.
2. MultiGrabInstance.Update (0x4C8D9B0), dropping one item out of a multi-grab with the other hand free:
   CanTransferHands(mainHoldingHand, otherHand, <x2>, profile) (0x4C8DE54) and TransferHands(<x0>, otherHand, throwable,
   profile) (0x4C8DE80). The two arguments Rewind could not name are dead: x2 is whatever the earlier code left there
   (CanTransferHands 0x4C8E698 never reads x2 - its first use is `mov x2, xzr` - and its C# body never uses `item`),
   and x0 still holds the class pointer from the class-init test at 0x4C8DE5C (TransferHands 0x4C8E8E4 overwrites x0
   before reading it; its body never uses `thisHand`). Repaired with the values the C# passes in the matching
   positions (throwable, mainHoldingHand); behavior does not depend on them.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #294)'


def sub(s, old, new, what):
    if s.count(_resolve(s, old)) != 1: raise SystemExit(f'294: {what} x{s.count(_resolve(s, old))}')
    return s.replace(_resolve(s, old), new)


P = 'Footlong/Footlong/InteractionHand.cs'
if os.path.exists(path(P)):
    s = read(P)
    if _resolve(s, TAG) in s:
        print('294: InteractionHand already applied')
    else:
        # found by shape since v200609 (the effect's temporaries renumber): the IStorage slot-8 effect inside Drop, right
        # after `IStorage storage2 = hoveringStorage; if (flag) {`; v200609 machine code 0x4C9AE3C..0x4C9AE50 passes the same
        # (w0 = 8, x3 = HoldingStorable, w4 = 1, w5 = 0, w6 = 1)
        rx = re.compile(r'(?m)^(?P<i>\t+)__Rewind\.Effect\("__native_0x40F4444\(8L, __klass\(\), t\d+, t\d+\)"\);\r?\n')
        ms = list(rx.finditer(s))
        if len(ms) != 1: raise SystemExit(f'294: Drop store x{len(ms)}')
        before = s[max(0, ms[0].start() - 300):ms[0].start()]
        if 'IStorage storage2 = hoveringStorage;' not in before or 'bool flag = storage.CanStore(holdingStorable);' not in before:
            raise SystemExit('294: the Drop store effect is not after the CanStore test')
        s = s[:ms[0].start()] + f'{ms[0]["i"]}storage2.Store(holdingStorable, easeIn: true, ignoreTransform: false, isPlayerInput: true); {TAG}: IStorage slot 8 (v200609 0x4C9AE3C..0x4C9AE50: x3 = HoldingStorable, w4 = 1, w5 = 0, w6 = 1)\n' + s[ms[0].end():]
        nt = list(re.finditer(r'(?m)^\t+__Rewind\.Note\("2 part\(s\) of this method were not recovered: call to unidentified native function 0x40F4444; Klass value used as data \(%\d+ SlotValue\)"\);\r?\n', s))
        if len(nt) != 1: raise SystemExit(f'294: Drop note x{len(nt)}')
        s = s[:nt[0].start()] + s[nt[0].end():]
        write(P, s)
        print('294: InteractionHand.Drop store')
else:
    print(f'294: {P} not in this tree')

P = 'Footlong/Footlong/MultiGrabInstance.cs'
if os.path.exists(path(P)):
    s = read(P)
    if _resolve(s, TAG) in s:
        print('294: MultiGrabInstance already applied')
    else:
        s = sub(s, _anchor('A1:449:4:0:247:4f792bd380d2552f:ac57fae4fcdbf04e5bfb1874:471618649ce3053b3630a49d'), f'''						if (CanTransferHands(mainHoldingHand, mainHoldingHand.otherHand, throwable, profile)) {TAG}: x2 (item) is never read by CanTransferHands
						{{
							TransferHands(mainHoldingHand, mainHoldingHand.otherHand, throwable, profile); {TAG}: x0 (thisHand) is never read by TransferHands
''', 'transfer')  # anchor: 4 line(s) of MultiGrabInstance.cs, CG_DelayAndDissolve_d__37.Update
        nt = list(re.finditer(r'(?m)^\t+__Rewind\.Note\("1 part\(s\) of this method were not recovered: Klass value used as data \(%\d+ SlotValue\)"\);\r?\n', s))
        if len(nt) != 1: raise SystemExit(f'294: MultiGrab note x{len(nt)}')   # (the note's value number changes with the build)
        s = s[:nt[0].start()] + s[nt[0].end():]
        write(P, s)
        print('294: MultiGrabInstance.Update transfer arguments')
else:
    print(f'294: {P} not in this tree')
