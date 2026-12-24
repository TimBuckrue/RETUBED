"""Iterator fault handlers in SosigBody.GetAllStored, SosigBrain.GetAvailableHoldables and Player.GetAllStorables /
GetAllStoredItems (see port/REPAIRS.md #251). RUNTIME (error path only).

Roslyn lowers a `foreach` / `try-finally` inside an iterator into a fault handler around MoveNext:
`catch { this.System.IDisposable.Dispose(); throw; }`. IL2CPP outlines that handler into a small lambda that the
landing pad calls before rethrowing (bl 0x48A13D0). Rewind did not identify the lambda and left
`__Rewind.Effect("__native_0x4.......(__frame(), ...)")` before the `throw`, so an exception thrown while enumerating
was replaced by Rewind's placeholder (or, with -porttest-gap-continue, the enumerators' finally blocks were skipped).
Each lambda is the class's own Dispose:

  SosigBody <GetAllStored>d__199            MoveNext 0x504B59C, landing pad 0x504B994 -> bl 0x4112FC0:
      state (+0x10) 1 / -3 -> b <>m__Finally1 (0x504B9DC); Dispose 0x504B580 is the same test.
  SosigBrain <GetAvailableHoldables>d__99   MoveNext 0x50514D4 -> 0x4112EF4 -> bl 0x4112FE0:
      state 3 / -3 -> b <>m__Finally1 (0x5051994); Dispose 0x50514B8 is the same test.
  Player <<GetAllStorables>g__RecursiveScan|236_0>d   MoveNext 0x4D1516C -> 0x410599C -> bl 0x4105A7C:
      b 0x4D150BC = the class's Dispose (mask 0x63 on state+4; 2 / -4 -> Finally2; Finally1).
  Player <GetAllStorables>d__236            MoveNext 0x4D164E8 -> 0x4105A34 -> bl 0x4105A88:
      b 0x4D163B8 = the class's Dispose (masks 0x8C / 0x103 on state+6; Finally2/Finally1, Finally4/Finally3).
  Player <GetAllStoredItems>d__237          MoveNext 0x4D17238 -> 0x4105A58 -> bl 0x4105A94:
      the same code as Dispose 0x4D1720C ((uint)(state+3) <= 5 && (1 << (state+3)) & 0x31 -> <>m__Finally1).
The recovered `IDisposable.Dispose()` of each class has those tests (the two nested ones checked against 0x4D150BC
and 0x4D163B8 instruction by instruction), so the handler calls it.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 251
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
# v200609 removed Player.ClearCurrentStatusEffects, which renumbered Player's three iterators (236/237 -> 235/236);
# their code is unchanged
SITES = [
    ('Footlong/Footlong/AI/SosigBody.cs', 'CG_GetAllStored_d__199', '0x4103DE0', 'lambda 0x4112FC0 = Dispose: state 1 / -3 -> <>m__Finally1'),
    ('Footlong/Footlong/AI/SosigBrain.cs', 'CG_GetAvailableHoldables_d__99', '0x4103E00', 'lambda 0x4112FE0 = Dispose: state 3 / -3 -> <>m__Finally1'),
    ('Footlong/Footlong/Player.cs', 'CG_CG_GetAllStorables_g__RecursiveScan_235_0_d', '0x40F6E04', 'lambda 0x4105A7C -> Dispose 0x4D150BC'),
    ('Footlong/Footlong/Player.cs', 'CG_GetAllStorables_d__235', '0x40F6E10', 'lambda 0x4105A88 -> Dispose 0x4D163B8'),
    ('Footlong/Footlong/Player.cs', 'CG_GetAllStoredItems_d__236', '0x40F6E1C', 'lambda 0x4105A94 = Dispose 0x4D1720C'),
]

if not os.path.exists(path(SITES[0][0])):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)
done = 0
for rel, cls, native, why in SITES:
    s = read(rel)
    d = s.find(f'private sealed class {cls} ')
    if d < 0: raise SystemExit(f'{N}: {cls} not found in {rel}')
    end = _block_end(s, s.index('{', d))
    body = s[d:end]
    if TAG in body: continue
    # the whole statement line: `__Rewind.Effect("__native_<native>(__frame(), ...)");`, the arguments vary
    lines = re.findall(r'^[ \t]*__Rewind\.Effect\("__native_' + native + r'\(__frame\(\).*\);[ \t]*$', body, re.M)
    if len(lines) != 1: raise SystemExit(f'{N}: {cls}: the fault placeholder {native} is not there exactly once')
    if 'void IDisposable.Dispose()' not in body: raise SystemExit(f'{N}: {cls}: no IDisposable.Dispose()')
    indent = re.match(r'[ \t]*', lines[0]).group(0)
    body = body.replace(lines[0], f'{indent}((System.IDisposable)this).Dispose(); {TAG}: fault handler ({why})')
    s = s[:d] + body + s[end:]
    write(rel, s)
    done += 1
print(f'{N}: iterator fault handlers (SosigBody, SosigBrain, Player): {done} applied')
