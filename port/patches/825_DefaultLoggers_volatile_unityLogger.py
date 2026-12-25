"""DefaultLoggers: the lazily created unityLogger field is volatile (see port/REPAIRS.md #825).

The machine code (v200609, get_UnityLogger 0x8c01914) follows every load of the static at statics+8 (unityLogger) with
the runtime's full barrier helper (0x48acd34, a `dmb ish`): the unlocked check (0x8c019b4/0x8c019b8), the check inside
the lock (0x8c01a18/0x8c01a1c), and the returned read (0x8c01b28/0x8c01b2c), and it calls the same barrier right before
the publishing store (0x8c01ad4, store at 0x8c01ae0). That is the code IL2CPP emits for a volatile field; IL2CPP
metadata does not keep the modifier, so the recovered declaration lost it (as repair 137 found for other lazily created
Sirenix fields). Without it the double-checked lock may hand a second thread a logger whose delegate fields are not
yet visible. The declaration gets `volatile`; found by shape (the one private static ILogger field), exactly one.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 825
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Sirenix.Serialization.Config/Sirenix/Serialization/DefaultLoggers.cs'
if not os.path.exists(path(P)):
    print(f'{N}: DefaultLoggers not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
rx = re.compile(r'(?m)^(?P<i>\t+)private static ILogger (?P<f>unityLogger);(?P<eol>\r?\n)')
ms = list(rx.finditer(s))
if len(ms) != 1:
    raise SystemExit(f'{N}: the unityLogger declaration x{len(ms)} (expected 1)')
x = ms[0]
new = f"{x['i']}private static volatile ILogger {x['f']}; {TAG}: volatile, as the machine code's barriers show{x['eol']}"
write(P, s[:x.start()] + new + s[x.end():])
print(f'{N}: DefaultLoggers.unityLogger is volatile (1 declaration)')
