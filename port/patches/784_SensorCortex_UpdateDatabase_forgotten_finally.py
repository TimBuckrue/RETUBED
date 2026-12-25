"""SensorCortex.UpdateDatabase: the forgotten-entities list is disposed in a finally at the end (see port/REPAIRS.md #784).

The machine code (v200609, UpdateDatabase 0x4c473cc) builds the Temp NativeList of forgotten entities (0x4c47820) and
opens a finally frame for it right away (0x4c4782c, the stored exception and the list's address). Its only Dispose is
the finally block 0x4c47da0..0x4c47db4, which the normal end after the oldest-entries trimming, the early return when
the database holds no more than MaxObjects (0x4c47af4), and the landing pad (0x4c48020) all reach; a stored exception
is rethrown after it (0x4c47e0c). The hand rebuild of repair 048 disposed the list once, right after the removal
loop, outside any finally: the same on every normal run, but an exception in that span skipped the Dispose. The rest
of the method now runs in a try whose finally disposes the list, and the early Dispose is gone. Found by shape: the
method by its signature, the one Temp NativeList of Entity created in it, and that list's one Dispose call.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 784
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'FootlongAI/Footlong/AI/SensorCortex.cs'
if not os.path.exists(path(P)):
    print(f'{N}: SensorCortex not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
eol = '\r\n' if '\r\n' in s else '\n'
m = re.search(r'internal void UpdateDatabase\(NativeArray<Observation> \w+, double \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: UpdateDatabase not found')
b0 = m.end() - 1
b1 = _block_end(s, b0)
body = s[b0:b1]
allocs = list(re.finditer(r'(?m)^(?P<i>\t+)NativeList<Entity> (?P<v>\w+) = new NativeList<Entity>\(4, Allocator\.Temp\);[ \t]*\r?\n', body))
if len(allocs) != 1:
    raise SystemExit(f'{N}: the Temp NativeList x{len(allocs)} (expected 1)')
a = allocs[0]
ind, v = a['i'], a['v']
disp = list(re.finditer(r'(?m)^\t+' + re.escape(v) + r'\.Dispose\(\);[ \t]*\r?\n', body))
if len(disp) != 1:
    raise SystemExit(f'{N}: Dispose of {v} x{len(disp)} (expected 1)')
d = disp[0]
close = body.rfind('\n', 0, len(body) - 1) + 1   # start of the method's closing-brace line
if body[close:].strip() != '}' or d.start() < a.end():
    raise SystemExit(f'{N}: unexpected method layout')
rest = body[a.end():d.start()] + body[d.end():close]
rest = ''.join(('\t' + ln if ln.strip() else ln) for ln in rest.splitlines(True))
new_body = (body[:a.end()]
            + f'{ind}try {TAG}: the list is disposed in a finally, as the machine code does{eol}{ind}{{{eol}'
            + rest
            + f'{ind}}}{eol}{ind}finally {TAG}{eol}{ind}{{{eol}'
            + f'{ind}\t{v}.Dispose(); {TAG}: last, and also when the trimming throws{eol}{ind}}}{eol}'
            + body[close:])
s = s[:b0] + new_body + s[b1:]
write(P, s)
print(f'{N}: SensorCortex.UpdateDatabase disposes {v} in a finally (1 try, 1 Dispose moved)')
