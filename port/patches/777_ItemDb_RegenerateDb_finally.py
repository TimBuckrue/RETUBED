"""ItemDb.RegenerateDb: both item loops dispose their enumerator in a finally (see port/REPAIRS.md #777).

The machine code (v200609, RegenerateDb 0x4be7a28) makes each of its two loops a try/finally: the catch-all landing
pads (0x4be84b4 for the item loop, 0x4be8438 for the spawner folder loop) store the exception and run the finally
body, a null-tested IDisposable.Dispose of the enumerator (0x4be7fac..0x4be8010, 0x4be8290..0x4be82ec); after it a
stored exception is rethrown with Exception::Rethrow (0x4be83e0 via 0x4be8014 / 0x4be82f0), which keeps its original
stack trace. On the normal path the Stopwatch is stopped and the time logged (0x4be831c..0x4be837c). The recovered C#
turned each finally into a catch of Exception, a jump, and a throw of the caught object at the end of the method,
which on Mono restarts the exception's stack trace at RegenerateDb: an exception thrown while the item database is
built (a duplicate item in the dictionary, a fault in a property) was logged without its inner frames. Control flow,
the Dispose calls, and the log are unchanged. The patch rebuilds the two loops as try/finally blocks around the same
loop statements, with the same Dispose in the finally, and the time log after them. Found by shape inside
RegenerateDb(): the item enumerator, the two try blocks with their catches of Exception, the spawner folder
enumerator, the time log's block, and the throw of the stored exception that ends the method.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 777
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong.Content.Definitions/Footlong/Content/ItemDb.cs'
if not os.path.exists(path(P)):
    print(f'{N}: ItemDb not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private static void RegenerateDb\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: RegenerateDb() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
eol = '\r\n' if '\r\n' in body else '\n'


def one(rx, text, what):
    ms = list(re.finditer(rx, text))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {what} x{len(ms)} (expected 1)')
    return ms[0]


def block_lines(text, start):
    """the lines inside the block whose keyword line starts at start (keyword line, '{' line, ..., '}' line)"""
    op = text.index('{', start)
    cl = _block_end(text, op)
    lines = text[start:cl].splitlines()
    return lines[2:-1], cl


def reindent(lines, frm, to):
    out = []
    for ln in lines:
        if not ln.strip():
            out.append('')
            continue
        if not ln.startswith('\t' * frm):
            raise SystemExit(f'{N}: a moved line is not indented as expected')
        out.append('\t' * to + ln[frm:])
    return out


E1 = one(r'(?m)^(?P<i>\t+)IEnumerator<ItemDef> (?P<e1>\w+) = \w+\.GetEnumerator\(\);\r?\n', body, 'the item enumerator')
i, e1 = E1['i'], E1['e1']
d = len(i)
R = one(r'(?m)^' + i + r'throw (?P<x>\w+);\r?\n', body, 'the throw of the stored exception')
if body[R.end():].strip() != '}':
    raise SystemExit(f'{N}: the throw does not end the method')
region = body[E1.end():R.end()]
if len(re.findall(r'catch \(Exception \w+\)', region)) != 2:
    raise SystemExit(f'{N}: the two catches of Exception are not there')
if not re.match(i + r'Exception \w+;\r?\n' + i + r'try\r?\n' + i + r'\{', region):
    raise SystemExit(f'{N}: the item loop try does not follow its enumerator')
T1 = region.index(i + 'try')
loop1, _ = block_lines(region, T1)
A2 = one(r'(?m)^\t+IEnumerable<ItemSpawnerFolder> (?P<a2>\w+) = [^;\n]+;\r?\n', region, 'the spawner folder source')
G2 = one(r'(?m)^(?P<j>\t+)(?P<e2>\w+) = ' + A2['a2'] + r'\.GetEnumerator\(\);\r?\n', region, 'the spawner folder enumerator')
e2 = G2['e2']
one(r'(?m)^\t+IEnumerator<ItemSpawnerFolder> ' + e2 + r';\r?\n', region, 'the spawner folder enumerator declaration')
one(r'(?m)^\t+' + e1 + r'\?\.Dispose\(\);\r?\n', region, 'the item enumerator Dispose')
one(r'(?m)^\t+' + e2 + r'\?\.Dispose\(\);\r?\n', region, 'the spawner folder enumerator Dispose')
T2 = one(r'(?m)^(?P<k>\t+)try\r?\n(?P=k)\{', region[G2.end():], 'the spawner folder loop try')
if T2.start() != 0:
    raise SystemExit(f'{N}: the spawner folder loop try does not follow its enumerator')
loop2, _ = block_lines(region, G2.end())
LG = one(r'(?m)^(?P<k>\t+)if \(\w+ == 11 \|\| \w+ == 0\)\r?\n(?P=k)\{', region, 'the time log block')
log, _ = block_lines(region, LG.start())
if not any('Stopwatch' in ln or '.Stop()' in ln for ln in log) or not any('Debug.Log(' in ln for ln in log):
    raise SystemExit(f'{N}: the time log block does not have the expected shape')

a2line = region[A2.start():A2.end()].rstrip('\r\n').lstrip('\t')
out = []
out.append(f'{i}try {TAG}: foreach over the items, its finally at 0x4be84b4')
out.append(f'{i}{{')
out += reindent(loop1, d + 1, d + 1)
out.append(f'{i}}}')
out.append(f'{i}finally {TAG}: the enumerator is disposed, an exception goes on with its own trace')
out.append(f'{i}{{')
out.append(f'{i}\t{e1}?.Dispose();')
out.append(f'{i}}}')
out.append(f'{i}{a2line}')
out.append(f'{i}IEnumerator<ItemSpawnerFolder> {e2} = {A2["a2"]}.GetEnumerator(); {TAG}: the folder enumerator, as before')
out.append(f'{i}try {TAG}: foreach over the spawner folders, its finally at 0x4be8438')
out.append(f'{i}{{')
out += reindent(loop2, len(T2['k']) + 1, d + 1)
out.append(f'{i}}}')
out.append(f'{i}finally {TAG}: the enumerator is disposed, an exception goes on with its own trace')
out.append(f'{i}{{')
out.append(f'{i}\t{e2}?.Dispose();')
out.append(f'{i}}}')
out += reindent(log, len(LG['k']) + 1, d)
new = body[:E1.end()] + eol.join(out) + eol + body[R.end():]
s = s[:a] + new + s[b:]
write(P, s)
print(f'{N}: ItemDb.RegenerateDb runs its two loops as try/finally ({len(loop1)} and {len(loop2)} loop lines, the time log after them)')
