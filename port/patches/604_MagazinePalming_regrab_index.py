"""MagazinePalming.Update: the other palming's active index is read before StopMagPalming (see port/REPAIRS.md #604).

The machine code (v200609, Update 0x4e78860) reads the other magazine palming's active palm index once (0x4e79da8,
`ldrsw x23, [x8, #0x38]`) before StopMagPalming (0x4e79db8) and indexes the regrab loop with that saved value
(0x4e79e2c..0x4e79e44). StopMagPalming sets the paired palming's index to -1, and the recovered C# reads it inside the
loop, after the call: the index was -1, the loop threw, and the hands were not moved onto the other magazine's regrab
point. The index is kept in a local before StopMagPalming and the loop uses it. Found by shape: the one ForceGrab of a
magazine's root interactable at another palming's regrab point indexed by its active index, and the last
StopMagPalming call before it in the same method.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 604
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/MagazinePalming.cs'
if not os.path.exists(path(P)):
    print(f'{N}: MagazinePalming not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
rx = re.compile(r'(?P<pre>\.ForceGrab\(\w+\.RootInteractable, \w+\._magPalmingInteractions\[)(?P<o>\w+)\.ActiveMagPalmIndex(?P<post>\]\.RegrabAfterGrabPoint\);)')
ms = list(rx.finditer(s))
if len(ms) != 1:
    raise SystemExit(f'{N}: the regrab ForceGrab x{len(ms)} (expected 1)')
g = ms[0]
stops = list(re.finditer(r'(?m)^(?P<i>\t+)StopMagPalming\(out \w+\);(?P<eol>\r?\n)', s[:g.start()]))
if not stops:
    raise SystemExit(f'{N}: no StopMagPalming call before the regrab')
st = stops[-1]
if s.count('\n', st.end(), g.start()) > 12:
    raise SystemExit(f'{N}: the StopMagPalming call is not just before the regrab loop')
var = f'portOtherPalmIndex{N}'
s = s[:g.start()] + g['pre'] + var + g['post'] + f' {TAG}: the index read before StopMagPalming' + s[g.end():]
s = s[:st.start()] + f"{st['i']}int {var} = {g['o']}.ActiveMagPalmIndex; {TAG}: read before StopMagPalming resets it{st['eol']}" + s[st.start():]
write(P, s)
print(f'{N}: MagazinePalming.Update reads the other palming\'s index before StopMagPalming')
