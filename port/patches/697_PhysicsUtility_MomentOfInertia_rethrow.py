"""PhysicsUtility.MomentOfInertia: an exception from the collider loop is passed on with its stack trace (see port/REPAIRS.md #697).

The machine code (v200609, MomentOfInertia 0x4e156e0) runs the collider loop inside the try of a foreach: its
catch-all landing pad (0x4e163c0) keeps the exception, the finally body disposes the enumerator (0x4e1618c..0x4e161f0),
and a kept exception is rethrown as it is (0x4e161f4 -> 0x4e16288, Exception::Rethrow, the original stack trace
kept). The recovered C# caught it, disposed, and threw the caught exception again with `throw`, which starts its
stack trace anew in MomentOfInertia. Control flow, the Dispose, and the exception object were already the same; only
the stack trace in the log differed. The throw now goes through ExceptionDispatchInfo, which keeps the original trace
(the plain throw after it is never reached and only satisfies the compiler).

Found by shape: the one `throw <local>;` of the exception the loop's catch stored, at the end of MomentOfInertia.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 697
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/PhysicsUtility.cs'
if not os.path.exists(path(P)):
    print(f'{N}: PhysicsUtility not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public static float MomentOfInertia\(Transform \w+, Vector3 \w+, Vector3 \w+, IEnumerable<Collider> \w+, bool \w+ = true\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: MomentOfInertia not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
c = list(re.finditer(r'catch \(Exception (?P<e>\w+)\)\s*\{\s*(?P<k>\w+) = (?P=e);', s[a:b]))
if len(c) != 1:
    raise SystemExit(f'{N}: the loop\'s catch that stores the exception x{len(c)} (expected 1)')
kept = c[0]['k']
rx = re.compile(r'(?m)^(?P<i>\t+)throw ' + re.escape(kept) + r';(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the throw of the kept exception x{len(ms)} (expected 1)')
g = ms[0]
s = (s[:g.start()]
     + f"{g['i']}System.Runtime.ExceptionServices.ExceptionDispatchInfo.Capture({kept}).Throw(); {TAG}: rethrown with its stack trace kept{g['eol']}"
     + f"{g['i']}throw {kept}; {TAG}: never reached, the line above always throws{g['eol']}"
     + s[g.end():])
write(P, s)
print(f'{N}: PhysicsUtility.MomentOfInertia rethrows with the stack trace kept (1 site)')
