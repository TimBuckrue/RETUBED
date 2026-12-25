"""WeenieMeathack.Update: the enable step's two compares fall the machine code's way for NaN (see port/REPAIRS.md #733).

The machine code (v200609, Update 0x4db8c10), while _enabledT is below 1, compares 1 - enabledT with zero (0x4db8de0)
and picks the negative step only on 'lt' (0x4db8de4), then compares |1 - enabledT| (fabd, 0x4db8ddc) with
deltaTime * 0.25 (0x4db8de8) and takes the stepped value only on 'hi' (0x4db8df0), 1.0 otherwise. Both 'lt' and 'hi'
are false for an unordered compare. The recovered C# wrote them as 'Abs(...) <= step ? 1 : ...' and '0 <= 1 - enabledT ?
step : ...', which take the other arm for NaN: with a NaN deltaTime the Quest stores 1.0 and the PC stored NaN. Unity
does not report a NaN deltaTime, so no run differs; the compares now say what the machine code does. The negative arm's
own spelling (a negated product in the machine code) is left to the global sign-of-zero repair. Found by shape: the
one store of _enabledT from an Abs(1 - x) compare with a step local, and the zero compare inside it.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 733
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/WeenieMeathack.cs'
if not os.path.exists(path(P)):
    print(f'{N}: WeenieMeathack not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
rx = re.compile(r'(?m)^(?P<i>\t+)_enabledT = \(\((?P<abs>(?:System\.)?MathF?\.Abs)\(1f - (?P<e>\w+)\) <= (?P<n>\w+)\) \? 1f : \((?P=e) \+ \(\(0f <= 1f - (?P=e)\) \? (?P=n) : (?P<neg>[^\n]*)\)\)\);[ \t]*$')
ms = list(rx.finditer(s))
if len(ms) != 1:
    raise SystemExit(f'{N}: the _enabledT step store x{len(ms)} (expected 1)')
g = ms[0]
e, n = g['e'], g['n']
new = (f"{g['i']}_enabledT = ((!({g['abs']}(1f - {e}) > {n})) ? 1f : ({e} + ((!(1f - {e} < 0f)) ? {n} : {g['neg']}))); "
       f"{TAG}: 'hi' and 'lt' compares (0x4db8de4, 0x4db8df0), not taken for NaN")
s = s[:g.start()] + new + s[g.end():]
write(P, s)
print(f'{N}: WeenieMeathack.Update takes the machine code\'s arms for NaN (2 compares)')
