"""BreakActionHingePhysical.Init: the barrel body's combined handler is cast before it is stored (see port/REPAIRS.md #656).

The machine code (v200609, Init 0x4f0b260) casts the Delegate.Combine result (0x4f0b560) with a castclass: IsInst
against Action<CompoundRigidbody> (0x4f0b574), and on failure the InvalidCastException thrower (0x4f0b5a0) before the
store into OnCompoundBodyRootOriginChanged. The recovered C# used `as`, which would store null without a throw.
Combine of two handlers of the field's type always returns that type, so no player could reach the difference; the
store becomes a plain cast. Found by shape inside Init: the one `as Action<CompoundRigidbody>` store of a
Delegate.Combine result.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 656
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/FirearmModules/BreakActionHingePhysical.cs'
if not os.path.exists(path(P)):
    print(f'{N}: BreakActionHingePhysical not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'(?:public|private|protected|internal)[\w ]* void Init\([^)]*\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: Init not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
rx = re.compile(r'(?m)^(?P<i>\t+)(?P<lhs>[\w.]+\.OnCompoundBodyRootOriginChanged) = (?P<o>\w+) as (?P<T>Action<CompoundRigidbody>);(?P<eol>\r?\n)')
ms = list(rx.finditer(body))
if len(ms) != 1:
    raise SystemExit(f'{N}: the handler store x{len(ms)} (expected 1)')
g = ms[0]
if not re.search(r'Delegate ' + g['o'] + r' = Delegate\.Combine\(', body):
    raise SystemExit(f"{N}: {g['o']} is not a Delegate.Combine result")
new = f"{g['i']}{g['lhs']} = ({g['T']}){g['o']}; {TAG}: castclass, it throws before the store{g['eol']}"
body = body[:g.start()] + new + body[g.end():]
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: BreakActionHingePhysical.Init casts the combined barrel handler before storing it')
