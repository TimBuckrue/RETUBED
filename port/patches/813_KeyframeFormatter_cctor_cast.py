"""KeyframeFormatter static constructor: the emitted formatter is cast, not tested (see port/REPAIRS.md #813).

The machine code (v200609, KeyframeFormatter .cctor 0x8c5e37c) passes a non-null emitted formatter to the instance-of
helper with the IFormatter<Keyframe> class (0x8c5e590) and sends a null answer to the invalid cast thrower
(0x8c5e65c..0x8c5e664): a cast. The recovered C# used a type test, which would store null where the game throws. The
branch only runs when EmitUtilities.CanEmit is true, and it is false in the game (0x8c7709c) and in the C#, so no
player could see it. The test becomes the cast; found by shape inside the static constructor: the one Formatter store
from a type test against IFormatter<Keyframe>.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 813
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Sirenix.Serialization/Sirenix/Serialization/KeyframeFormatter.cs'
if not os.path.exists(path(P)):
    print(f'{N}: KeyframeFormatter not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'static KeyframeFormatter\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: the static constructor not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)(?P<f>\w+) = (?P<o>\w+) as IFormatter<Keyframe>;(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the type test of the emitted formatter x{len(ms)} (expected 1)')
x = ms[0]
new = f"{x['i']}{x['f']} = (IFormatter<Keyframe>){x['o']}; {TAG}: a cast, as in the game{x['eol']}"
write(P, s[:x.start()] + new + s[x.end():])
print(f'{N}: KeyframeFormatter static constructor casts the emitted formatter (1 site)')
