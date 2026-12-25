"""BallisticFreezeSystem.OnUpdate: both Temp lists and both query loops dispose in finally blocks (see port/REPAIRS.md #773).

The machine code (v200609, OnUpdate 0x4bb9a18) arms a finally guard for the first Temp entity list right after it is
made (0x4bb9bec, guard 0x4bb9bf8; its pads 0x4bba318/0x4bba340 dispose the list, 0x723e338, and rethrow), one for the
first query loop's enumerator after the enumerator is copied (guard 0x4bb9cc0; pads 0x4bba2d4/0x4bba308 run
InternalEntityQueryEnumerator.Dispose, 0x92f624c, and rethrow), one for the second list (made at 0x4bb9f3c, guard
0x4bb9f64, pads 0x4bba3a8/0x4bba3cc) and one for the second query loop (guard 0x4bb9fd0, pads 0x4bba36c/0x4bba398).
The normal path disposes enumerator 1 (0x4bb9e7c), enumerator 2 (0x4bba118), list 2 (0x4bba178), and list 1
(0x4bba198): a using over the first list holding the first loop, the frozen tagging, and a using over the second list
holding the second loop and the destroy. The recovered C# had no try at all (its own note says the exception handling
was not reconstructed): on an exception the lists and enumerators were not disposed. Same normal path and order; only
an error path differs, and the Temp lists are reclaimed at frame end anyway, so nothing a player sees. The patch wraps
the same statements in four try/finally blocks whose finally holds the existing Dispose call. Found by shape inside
OnUpdate(ref SystemState): the one Temp list made with Allocator.Temp, the one while (true) loop and the enumerator
Dispose after it, the copy of the second list, the one MoveNext loop and the enumerator Dispose after it, and the two
list Dispose calls at the end.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 773
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong.Ballistics/Footlong/Ballistics/BallisticFreezeSystem.cs'
if not os.path.exists(path(P)):
    print(f'{N}: BallisticFreezeSystem not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public unsafe void OnUpdate\(ref SystemState \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: OnUpdate(ref SystemState) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]


def one(rx, text, what, start=0):
    ms = [x for x in re.finditer(rx, text) if x.start() >= start]
    if len(ms) != 1:
        raise SystemExit(f'{N}: {what} x{len(ms)} (expected 1)')
    return ms[0]


A = one(r'(?m)^(?P<i>\t+)(?P<l1>\w+) = new NativeList<Entity>\(Allocator\.Temp\);(?P<eol>\r?\n)', body, 'the first Temp list')
i, eol, l1 = A['i'], A['eol'], A['l1']
L1 = one(r'(?m)^' + i + r'while \(true\)\r?\n' + i + r'\{', body, 'the first query loop', A.end())
L1e = _block_end(body, L1.end() - 1)
D1 = re.match(r'\r?\n' + i + r'(?P<e>\w+)\.Dispose\(\);\r?\n', body[L1e:])
if not D1:
    raise SystemExit(f'{N}: the first enumerator Dispose does not follow the first loop')
C = one(r'(?m)^' + i + r'NativeList<Entity> (?P<l3>\w+) = (?P<l2>\w+);\r?\n', body, 'the copy of the second list', L1e)
if not re.search(r'NativeList<Entity> ' + C['l2'] + r' = new NativeList<Entity>\(\w+\);', body[L1e:C.start()]):
    raise SystemExit(f'{N}: the second list is not made just before its copy')
l3 = C['l3']
L2 = one(r'(?m)^' + i + r'while \((?P<en>\w+)\.MoveNext\(\)\)\r?\n' + i + r'\{', body, 'the second query loop', C.end())
L2e = _block_end(body, L2.end() - 1)
D2 = re.match(r'\r?\n' + i + r'\(\(InternalEntityQueryEnumerator\*\)\(&' + L2['en'] + r'\)\)->Dispose\(\);\r?\n', body[L2e:])
if not D2:
    raise SystemExit(f'{N}: the second enumerator Dispose does not follow the second loop')
E = one(r'(?m)^' + i + l3 + r'\.Dispose\(\);\r?\n' + i + l1 + r'\.Dispose\(\);\r?\n', body, 'the two list Dispose calls', L2e)
if E.start() < L2e + D2.end():
    raise SystemExit(f'{N}: the list Dispose calls are not after the second loop')


def ind(text, n):
    return ''.join(('\t' * n + ln) if ln.strip() else ln for ln in text.splitlines(True))


def trys(n, why):
    return f'{i}{chr(9) * n}try {TAG}: {why}{eol}{i}{chr(9) * n}{{{eol}'


def fin(n, stmt, why):
    t = chr(9) * n
    return f'{i}{t}}}{eol}{i}{t}finally {TAG}: {why}{eol}{i}{t}{{{eol}{i}{t}\t{stmt}{eol}{i}{t}}}{eol}'


d1s, d1e = L1e + D1.start(), L1e + D1.end()
d2s, d2e = L2e + D2.start(), L2e + D2.end()
new = (body[:A.end()]
       + trys(0, 'the using of the first Temp list (guard 0x4bb9bf8)')
       + ind(body[A.end():L1.start()], 1)
       + trys(1, 'the first query loop (guard 0x4bb9cc0)')
       + ind(body[L1.start():L1e] + eol, 2)
       + fin(1, f"{D1['e']}.Dispose();", 'the enumerator is disposed on every exit')
       + ind(body[d1e:C.end()], 1)
       + trys(1, 'the using of the second Temp list (guard 0x4bb9f64)')
       + ind(body[C.end():L2.start()], 2)
       + trys(2, 'the second query loop (guard 0x4bb9fd0)')
       + ind(body[L2.start():L2e] + eol, 3)
       + fin(2, f"((InternalEntityQueryEnumerator*)(&{L2['en']}))->Dispose();", 'the enumerator is disposed on every exit')
       + ind(body[d2e:E.start()], 2)
       + fin(1, f'{l3}.Dispose();', 'the second list is disposed on every exit')
       + fin(0, f'{l1}.Dispose();', 'the first list is disposed on every exit')
       + body[E.end():])
s = s[:a] + new + s[b:]
write(P, s)
print(f'{N}: BallisticFreezeSystem.OnUpdate disposes its two lists and two query enumerators in finally blocks (4 try/finally)')
