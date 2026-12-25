"""SosigLinkVerticalSlice.OnCollisionEnter: the hit gets the contact's normal and the collision's relative velocity
(see port/REPAIRS.md #606).

The machine code (v200609, OnCollisionEnter 0x4dee83c) reads the contact's normal (0x4dee9b4) and the collision's
relative velocity (0x4dee9c0) and calls MeleeHit with the contact point, those two, and half the impulse's magnitude
(MeleeHit reads neither vector, so the compiled call does not pass them on). The recovered C# discarded both reads and
built the relative velocity from unrecovered-value placeholders, which throw: every thrown object's hit on a vertical
slice sosig link threw before MeleeHit and did no damage. The two reads become the two locals MeleeHit is given. Found by
shape: in OnCollisionEnter, the two discarded reads followed by the default normal and the placeholder vector.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 606
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/SosigLinkVerticalSlice.cs'
if not os.path.exists(path(P)):
    print(f'{N}: SosigLinkVerticalSlice not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private void OnCollisionEnter\(Collision (?P<c>\w+)\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: OnCollisionEnter(Collision) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)_ = (?P<ct>\w+)\.normal;\r?\n'
                r'(?P=i)_ = ' + m['c'] + r'\.relativeVelocity;\r?\n'
                r'(?P=i)Vector3 (?P<n>\w+) = default;\r?\n'
                r'(?P=i)Vector3 (?P<rv>\w+) = new Vector3\([^\n]*__Rewind\.Opaque[^\n]*\);(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the discarded normal and relative velocity x{len(ms)} (expected 1)')
x = ms[0]
i, eol = x['i'], x['eol']
new = (f"{i}Vector3 {x['n']} = {x['ct']}.normal; {TAG}: the contact's normal{eol}"
       f"{i}Vector3 {x['rv']} = {m['c']}.relativeVelocity; {TAG}: the collision's relative velocity (was a placeholder that threw){eol}")
s = s[:x.start()] + new + s[x.end():]
note = re.compile(r'(?m)^\t+__Rewind\.Note\("1 part\(s\) of this method were not recovered: native operation left in the code \(undefined\)"\);\r?\n')
nm = list(note.finditer(s, a, a + 400))
if len(nm) == 1:
    s = s[:nm[0].start()] + s[nm[0].end():]
write(P, s)
print(f'{N}: SosigLinkVerticalSlice.OnCollisionEnter passes the normal and the relative velocity')
