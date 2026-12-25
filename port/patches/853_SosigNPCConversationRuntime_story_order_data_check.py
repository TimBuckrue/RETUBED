"""SosigNPCConversationRuntime.TryGetNextAvailableStoryWorkOrder's predicate: the captured data is dereferenced before
the candidate's reference is tested (see port/REPAIRS.md #853). The machine code (0x4dd3ea4) null-checks the captured
work order data (0x4dd3edc) before it reads x.woRef.RefId (0x4dd3ee0). The C# read the data only after that test.
Found by shape (machine code comparison sweep, third pass).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 853
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/SosigNPCConversationRuntime.cs'
if not os.path.exists(path(P)):
    print(f'{N}: SosigNPCConversationRuntime not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)


def one(rx, what, a=0, b=None):
    ms = list(re.compile(rx, re.M).finditer(s, a, len(s) if b is None else b))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {what} x{len(ms)} (expected 1)')
    return ms[0]


def body(sig, what):
    m = one(sig + r'\s*\{', what)
    return m.end() - 1, _block_end(s, m.end() - 1)


m = one(r'^(?P<i>\t+)WorkOrderDefinition\.WorkOrderData (?P<w>\w+) = data;(?P<e>\r?\n)(?P=i)string \w+ = x\.woRef\.RefId;', 'the predicate')
s = s[:m.end('e')] + f"{m['i']}_ = {m['w']}.woRef; {TAG}: the data's null check comes first, as compiled{m['e']}" + s[m.end('e'):]
write(P, s)
print(f'{N}: the story work order predicate dereferences the data first')
