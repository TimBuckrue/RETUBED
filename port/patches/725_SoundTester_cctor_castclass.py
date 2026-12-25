"""SoundTester's static constructor: the enum values array is cast, not tested with 'as' (see port/REPAIRS.md #725).

The machine code (v200609, SoundTester..cctor 0x4f7bf2c) passes a null Enum.GetValues result through as null
(0x4f7bfcc) and otherwise calls IsInst with the AudioTailClass[] class (0x4f7bfe4) and sends a null answer to the
InvalidCastException thrower (0x4f7bfe8 -> 0x4f7c050): a castclass. The recovered C# used 'as', which would store null
instead of throwing. Enum.GetValues of an enum type always returns an array of that type, so no run differs; the cast
is put back so the code says what the machine code does. Found by shape inside the static constructor: the one 'as'
of the GetValues local to AudioTailClass[].
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 725
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/TempScripts/SoundTester.cs'
if not os.path.exists(path(P)):
    print(f'{N}: SoundTester not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'static SoundTester\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: the static constructor not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<pre>\t+\w+ = )(?P<v>\w+) as (?P<t>AudioTailClass\[\]);[ \t]*$')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the AudioTailClass[] as x{len(ms)} (expected 1)')
g = ms[0]
s = s[:g.start()] + f"{g['pre']}({g['t']}){g['v']}; {TAG}: castclass (0x4f7bfe4, 0x4f7c050)" + s[g.end():]
write(P, s)
print(f'{N}: SoundTester..cctor casts the enum values array (1 site)')
