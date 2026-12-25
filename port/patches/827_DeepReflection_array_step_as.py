"""DeepReflection: an array element step tests the instance with `as Array` (see port/REPAIRS.md #827).

The machine code (v200609) of SlowGetMemberValue (0x8c8dec0, ArrayElement case at 0x8c8df84..0x8c8dfd8) and
SlowSetMemberValue (0x8c8e304, at 0x8c8e408..0x8c8e464) null-checks the instance and runs the inline class hierarchy
test against System.Array; both a null and a failed test go to the null reference thrower (0x48acf3c), never to the
invalid cast thrower a cast uses, and then Array.GetValue / Array.SetValue is called. That is an `as Array` followed by
the call. The recovered C# casts, so a non-array instance met by an array element step threw InvalidCastException
where the game throws NullReferenceException (editor and utility code; only the exception type differs). Each call's
receiver becomes `(instance as Array)`; found by shape (the one cast of the instance to Array inside each method).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 827
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Sirenix.Utilities/Sirenix/Utilities/DeepReflection.cs'
if not os.path.exists(path(P)):
    print(f'{N}: DeepReflection not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
SITES = [
    (r'private static object SlowGetMemberValue\(PathStep (?P<st>\w+), object (?P<inst>\w+)\)\s*\{', 'GetValue'),
    (r'private static void SlowSetMemberValue\(PathStep (?P<st>\w+), object (?P<inst>\w+), object \w+\)\s*\{', 'SetValue'),
]
for sig, call in SITES:
    m = re.search(sig, s)
    if not m:
        raise SystemExit(f'{N}: {sig[:40]} not found')
    a, b = m.end() - 1, _block_end(s, m.end() - 1)
    rx = re.compile(r'(?m)^(?P<pre>.*?)\(\(Array\)' + m['inst'] + r'\)\.' + call + r'\((?P<rest>[^\r\n]*);(?P<eol>\r?\n)')
    ms = list(rx.finditer(s, a, b))
    if len(ms) != 1:
        raise SystemExit(f'{N}: the Array cast before {call} x{len(ms)} (expected 1)')
    x = ms[0]
    new = f"{x['pre']}({m['inst']} as Array).{call}({x['rest']}; {TAG}: as Array, a non-array is a null reference{x['eol']}"
    s = s[:x.start()] + new + s[x.end():]
write(P, s)
print(f'{N}: DeepReflection SlowGetMemberValue / SlowSetMemberValue use as Array (2 sites)')
