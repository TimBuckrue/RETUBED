"""DebugContext's logger and policy fields are volatile again (see port/REPAIRS.md #806).

The machine code (v200609) reads loggingPolicy (+0x20) and errorHandlingPolicy (+0x24) with a full barrier right after
each load (the `dmb ish` helper 0x48acd34) in LogWarning (0x8c3d750 / 0x8c3d760), LogError (0x8c3916c / 0x8c39178),
LogException (0x8c37914 / 0x8c37920), get_LoggingPolicy (0x8c48000), and get_ErrorHandlingPolicy (0x8c4803c), and
writes them, and logger (+0x18), with a barrier right before each store in set_Logger (0x8c47f68), set_LoggingPolicy
(0x8c48024), set_ErrorHandlingPolicy (0x8c48060), and ResetToDefault (0x8c47d44 / 0x8c47d58 / 0x8c47d60); get_Logger
reads logger the same way. That is IL2CPP's code for volatile fields, which its metadata does not record (repair 137
restored the same in other Sirenix types). The recovered fields were plain, so the reads and writes lost their
ordering against another thread. The three declarations get `volatile`. Found by shape: the three private field
declarations of DebugContext by type and name.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 806
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Sirenix.Serialization/Sirenix/Serialization/DebugContext.cs'
if not os.path.exists(path(P)):
    print(f'{N}: DebugContext not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
done = 0
for typ, name in (('ILogger', 'logger'), ('LoggingPolicy', 'loggingPolicy'), ('ErrorHandlingPolicy', 'errorHandlingPolicy')):
    rx = re.compile(r'(?m)^(?P<i>\t+)private ' + typ + ' ' + name + r';(?P<eol>\r?\n)')
    ms = list(rx.finditer(s))
    if len(ms) != 1:
        raise SystemExit(f'{N}: the field {name} x{len(ms)} (expected 1)')
    g = ms[0]
    s = s[:g.start()] + f"{g['i']}private volatile {typ} {name}; {TAG}: barrier on every access{g['eol']}" + s[g.end():]
    done += 1
write(P, s)
print(f'{N}: DebugContext {done} fields volatile')
