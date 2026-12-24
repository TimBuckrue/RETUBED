"""FirearmAiming.OffsetCache.Default: the static default of the one-hand offset cache (see port/REPAIRS.md #582).
RUNTIME. New in game build v200609 (the aiming rework).

OffsetCache (two poses and two grips, 72 bytes) has a static readonly Default that the firearm's two cache fields
start from and are reset to. Its static constructor builds the value in the frame and copies it into the statics with
IL2CPP's Memcpy; Rewind kept the two Pose.identity reads as discarded values and the copy as an effect, so the type
initializer threw and every firearm with FirearmAiming failed to construct.

Machine code of v200609 (0x4CBD23C): the 72-byte frame value zeroed (0x4CBD27C..0x4CBD298), Pose.identity
(0x4CBD2AC) to +0x00 (OffsetL), Pose.identity (0x4CBD2C8) to +0x1C (OffsetR), null to +0x38 (GripL) and +0x40
(GripR), Memcpy of 0x48 bytes to the class statics (0x4CBD310). Field offsets from the dump (OffsetL 0x0, OffsetR
0x1C, GripL 0x38, GripR 0x40).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, replace_method

N = 582
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/FirearmAiming.cs'
if not os.path.exists(path('Footlong')):
    print(f'{N}: Footlong not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'\n(\t+)static OffsetCache\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: the static constructor of OffsetCache was not found')
body = s[m.end():s.index('\n' + m.group(1) + '}', m.end())]
if '__Memcpy(__statics(), __frame(), 72L)' not in body or body.count('Pose.identity') != 2:
    raise SystemExit(f'{N}: the static constructor does not have the expected shape (Memcpy of 72 bytes, two Pose.identity)')
i = m.group(1)
NEW = (f'{i}static OffsetCache()\n{i}{{\n'
       f'{i}\t{TAG}: the frame value copied into the statics (0x4CBD23C)\n'
       f'{i}\tOffsetCache offsetCache = default;\n'
       f'{i}\toffsetCache.OffsetL = Pose.identity;\n'
       f'{i}\toffsetCache.OffsetR = Pose.identity;\n'
       f'{i}\toffsetCache.GripL = null;\n'
       f'{i}\toffsetCache.GripR = null;\n'
       f'{i}\tDefault = offsetCache;\n'
       f'{i}}}\n')
s = replace_method(s, r'static OffsetCache\(\)', NEW)
write(P, s)
print(f'{N}: FirearmAiming.OffsetCache.Default built from two Pose.identity')
