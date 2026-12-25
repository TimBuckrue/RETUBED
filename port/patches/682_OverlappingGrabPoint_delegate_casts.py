"""OverlappingGrabPoint.Start: each combined delegate is cast before it is stored (see port/REPAIRS.md #682).

The machine code (v200609, Start 0x4ce45cc) casts both Delegate.Combine results to Action<InteractionHand> with a
checked cast: a non-null result goes through the class test (0x4ce46a4, 0x4ce4734) and, when it fails, to the
InvalidCastException thrower (0x48ad2bc at 0x4ce46d0, 0x4ce4760) before the grab point's OnGrabbed or OnDropped field
is written. The recovered C# stored the result through a soft cast, so a failed test would have stored null and gone
on. No player could see it: combining two Action<InteractionHand> values always gives that type. Both soft casts
become checked casts. Found by shape inside Start: each store of a Delegate result local through a soft cast to
Action<InteractionHand>, two in the method.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 682
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/OverlappingGrabPoint.cs'
if not os.path.exists(path(P)):
    print(f'{N}: OverlappingGrabPoint not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private void Start\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: Start() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<pre>\t+\w+\.On(?:Grabbed|Dropped) = )(?P<o>\w+) as Action<InteractionHand>;(?P<post>[^\r\n]*)$')
body = s[a:b]
ms = list(rx.finditer(body))
if len(ms) != 2:
    raise SystemExit(f'{N}: soft casts of a Delegate result x{len(ms)} (expected 2)')
body = rx.sub(lambda g: f"{g['pre']}(Action<InteractionHand>){g['o']};{g['post']} {TAG}: checked cast before the store", body)
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: OverlappingGrabPoint.Start casts {len(ms)} delegate results before storing them')
