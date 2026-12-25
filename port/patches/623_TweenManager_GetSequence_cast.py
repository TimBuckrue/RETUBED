"""TweenManager.GetSequence: a pooled sequence is cast right after Pop (see port/REPAIRS.md #623).

The machine code (v200609, GetSequence 0x4b6e034) pops the pooled tween (0x4b6e10c), compares its class with
Sequence's and sends a mismatch to the InvalidCastException thrower (0x4b6e114..0x4b6e124, 0x4b6e318), and only then
calls AddActiveTween (0x4b6e12c) and decrements totPooledSequences (0x4b6e138..0x4b6e140). The recovered C# cast at
the return, after both side effects. Only sequences are ever pushed into that pool, so no player sees a difference;
the cast now comes where the machine code has it. Found by shape: the one Pop of _PooledSequences into a Tween local
in GetSequence.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 623
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'DOTween/DG/Tweening/Core/TweenManager.cs'
if not os.path.exists(path(P)):
    print(f'{N}: TweenManager not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'internal static Sequence GetSequence\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: GetSequence() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)Tween (?P<v>\w+) = _PooledSequences\.Pop\(\);(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the Pop of _PooledSequences x{len(ms)} (expected 1)')
x = ms[0]
new = f"{x['i']}Sequence {x['v']} = (Sequence)_PooledSequences.Pop(); {TAG}: cast before AddActiveTween{x['eol']}"
write(P, s[:x.start()] + new + s[x.end():])
print(f'{N}: TweenManager.GetSequence casts the pooled sequence right after Pop (1 site)')
