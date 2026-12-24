"""Facility.ExtractLoot: the running material total on the catch path (see port/REPAIRS.md #166). RUNTIME.

Lost assignment found by _analysis/tools/lostassign.py. 0x5073CF0 keeps the running total in w19 and the value the
catch uses in [sp+0xC]; the catch (0x5074338: LogError "Failed to extract loot item {0}...", LogException) continues
with `ldr w19, [sp, #0xC]` (0x5074400). [sp+0xC] is written with the current total on every path into the catch:
after SaveObjectState returns a state (0x5073E88, Rewind's `num = num3`), and by the landing pad 0x50742D8
(`str w19, [sp, #0xC]`) that the LSDA (0x2504FCC) gives to the first calls of the iteration - the list read and
.gameObject ([0x5073E54, 0x5073E7C)) and SaveObjectState itself (pad 0x50742C4 -> 0x50742D8). Rewind kept the
assignment on two paths only, so an exception from storedLoot[i].gameObject or SaveObjectState continued with the total
of an earlier item. Re-lifted as `num = num3` at the start of the try (num3 does not change inside it).

v200596 rewrote ExtractLoot ("extracted loot inside bags is now properly scored"): the totals live in a by-ref display
struct (`totalLootValue` / `totalLootCount`, local functions RegisterExtractedItem / ScanItemsRecursive walk bags and
pockets), the catch only logs and keeps no copy of a total, so there is no lost assignment left: no-op on that shape.
v200609 passes the two totals as by-ref locals (`ref totalLootValue`) instead of the display struct: the same no-op.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

P = 'Footlong/Footlong/Facility.cs'
if not os.path.exists(path(P)):
    print('166: Footlong not in tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #166)'
if TAG in s:
    print('166: already applied'); sys.exit(0)
ms = list(re.finditer(r'public void ExtractLoot\(List<Storable> storedLoot\)', s))
if len(ms) != 1: raise SystemExit(f'166: ExtractLoot x{len(ms)}')
a = ms[0].start(); b = _block_end(s, s.index('{', ms[0].end()))
body = s[a:b]
# v200596+: totals accumulated through a by-ref display struct; the catch keeps no total (nothing to repair)
if (re.search(r'\bref \w+\)', body) and re.search(r'\.totalLootValue\b|\bref totalLootValue\b', body)
        and not re.search(r'catch \(Exception \w+\)\s*\{[^{}]*\bnum\d* = num\d*;', body)):
    print('166: ExtractLoot keeps its totals in a by-ref display struct (v200596+): no lost assignment, nothing to do')
    sys.exit(0)
# v200584: the running total in num3, the catch's copy in num
T7 = '\t' * 5
old = (T7 + 'try\n' + T7 + '{\n'
       + T7 + '\tGameObject gameObject = storedLoot[num2].gameObject;\n'
       + T7 + '\tCompoundObjectState compoundObjectState = ObjectSerialization.SaveObjectState(gameObject);\n')
if body.count(old) != 1: raise SystemExit(f'166: ExtractLoot try head x{body.count(old)}')
body = body.replace(old, (T7 + 'try\n' + T7 + '{\n'
                          + T7 + f'\tnum = num3; {TAG}: the catch\'s total ([sp+0xC]) is the current one on every path (pad 0x50742D8)\n'
                          + T7 + '\tGameObject gameObject = storedLoot[num2].gameObject;\n'
                          + T7 + '\tCompoundObjectState compoundObjectState = ObjectSerialization.SaveObjectState(gameObject);\n'))
write(P, s[:a] + body + s[b:])
print('166: Facility.ExtractLoot running total on the catch path')
