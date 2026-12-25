"""UpdateSensorsSystem.AddSensorObservations: the child part is picked with the state before the step (see port/REPAIRS.md #785).

The machine code (v200609, AddSensorObservations.Execute 0x4c44448) is a Unity.Mathematics Random.NextInt(length) on the
job's random state when a target has a Child buffer: it loads the state (0x4c448c4), multiplies that old state by the
buffer length (0x4c448cc umull) and takes the high word as the index (0x4c448d4), and only stores the xorshifted state
back (0x4c448e8). The recovered C# stepped the state first and multiplied the new state, so a different child part
became the observed part (and the pick was tied to the next draw of SamplePointOnSurface). The state is now saved
before the step and the index is taken from it; the stored state is unchanged. Found by shape: the xorshift of the
rng state (shifts 13, 17, and 5) followed by the child buffer index taken from the stepped state times the length.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 785
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'FootlongAI/Footlong/AI/UpdateSensorsSystem.cs'
if not os.path.exists(path(P)):
    print(f'{N}: UpdateSensorsSystem not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
rx = re.compile(
    r'(?P<i>[ \t]*)int (?P<a>\w+) = \(int\)\((?P<r>\w+)\.state \^ \((?P=r)\.state << 13\)\);(?P<eol>\r?\n)'
    r'(?P<l2>[ \t]*int (?P<b>\w+) = (?P=a) \^ \(int\)\(\(uint\)(?P=a) >> 17\);\r?\n'
    r'[ \t]*(?P<t>\w+)\.state = \(uint\)\((?P=b) \^ \((?P=b) << 5\)\);\r?\n'
    r'[ \t]*(?P=r) = (?P=t);\r?\n)'
    r'(?P<pre>[ \t]*\w+ = \w+\[\(int\)\(\(ulong\)\(\(long\))(?P=r)\.state(?P<post> \* \(long\)\(uint\)\w+\) >> 32\)\];)')
ms = list(rx.finditer(s))
if len(ms) != 1:
    raise SystemExit(f'{N}: the child pick x{len(ms)} (expected 1)')
m = ms[0]
var = f'portPickState{N}'
new = (f"{m['i']}uint {var} = {m['r']}.state; {TAG}: NextInt uses the state before the step{m['eol']}"
       + s[m.start():m.start('l2')]
       + m['l2']
       + m['pre'] + var + m['post'] + f' {TAG}: index from the state before the step')
s = s[:m.start()] + new + s[m.end():]
write(P, s)
print(f'{N}: UpdateSensorsSystem child pick takes the index from the state before the step (1 site)')
