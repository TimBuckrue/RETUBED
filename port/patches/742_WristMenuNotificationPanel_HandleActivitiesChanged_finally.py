"""WristMenuNotificationPanel.HandleActivitiesChanged: the saved activities loop disposes in a finally (see
port/REPAIRS.md #742).

The machine code (v200609, HandleActivitiesChanged 0x4d8227c) runs the second loop (over the activity tracker's
IReadOnlyList, GetEnumerator at 0x4d82504 outside the protected range) under one handler at 0x4d82800: it stores the
exception, disposes the enumerator through IDisposable when it is not null (0x4d82668..0x4d826cc), and rethrows the
stored exception (0x4d826d0 -> 0x4d827e8, Exception::Rethrow), the end of a finally. The recovered C# caught the
exception, disposed, and threw it again with a throw statement, which restarts its stack trace in this method: a
logged error pointed here instead of at the throw. Control flow, the Dispose call, and the exception were the same.
The catch, the label jumps, and the outer loop give way to a try / finally around the second loop; the first loop's
try / finally, the loop bodies, and the sort and rebuild statements are kept as they are (one tab less indented).
Found by shape inside HandleActivitiesChanged: the exception local and the endless loop after the first enumerator,
the second enumerator over the tracker's activities, its catch, and the rethrow at the end of the method.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 742
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/WristMenuNotificationPanel.cs'
if not os.path.exists(path(P)):
    print(f'{N}: WristMenuNotificationPanel not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
eol = '\r\n' if '\r\n' in s else '\n'
m = re.search(r'private void HandleActivitiesChanged\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: HandleActivitiesChanged() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)


def one(rx, lo, hi, what):
    ms = list(re.finditer(rx, s[lo:hi], re.M))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {what} x{len(ms)} (expected 1)')
    return ms[0], lo


def block_after(pos, word):
    """[start of the line with `word`, end of the block that follows it)"""
    ob = s.index('{', pos)
    return ob, _block_end(s, ob)


def dedent(text, n):
    out = []
    for ln in text.split(eol):
        if ln.strip() and not ln.startswith('\t' * n):
            raise SystemExit(f'{N}: unexpected indentation in a kept block')
        out.append(ln[n:] if ln.strip() else ln)
    return eol.join(out)


w, base = one(r'^(?P<i>\t+)Exception (?P<ex>\w+);\r?\n(?P=i)while \(true\)\r?\n(?P=i)\{\r?\n', a, b, 'the exception local and loop')
i = w['i']
wstart = base + w.start()
wob = base + w.end() - len(eol) - 1
wend = _block_end(s, wob)
# the first loop's try / finally: the first statement of the endless loop
tries = [x for x in re.finditer(r'(?m)^' + i + r'\ttry\r?\n', s[wob:wend])]
if len(tries) != 2:
    raise SystemExit(f'{N}: try statements directly in the loop body x{len(tries)} (expected 2)')
t1s = wob + tries[0].start()
ob1 = s.index('{', t1s)
cb1 = _block_end(s, ob1)
fin = re.match(r'\r?\n' + i + r'\tfinally\r?\n', s[cb1:])
if not fin:
    raise SystemExit(f'{N}: the first loop has no finally')
ob1f = s.index('{', cb1 + fin.end() - 1)
cb1f = _block_end(s, ob1f)
first = s[t1s:cb1f]
# the second enumerator over the tracker's activities, its loop, and its catch
act, _ = one(r'^\t+IReadOnlyList<SavedActivity> (?P<l>\w+) = Singleton<ActivityTracker>\.I\.Activities;\r?\n', wob, wend, 'the activities read')
en, _ = one(r'^\t+(?P<e>\w+) = ' + act['l'] + r'\.GetEnumerator\(\);\r?\n', wob, wend, 'the second GetEnumerator')
t2s = wob + tries[1].start()
ob2 = s.index('{', t2s)
cb2 = _block_end(s, ob2)
loop2 = s[ob2 + 1:cb2 - 1].strip('\r\n\t ')
if not loop2.startswith('while (' + en['e'] + '.MoveNext())'):
    raise SystemExit(f'{N}: the second try does not hold the enumerator loop')
c2 = re.match(r'\r?\n' + i + r'\tcatch \(Exception (?P<x>\w+)\)\r?\n', s[cb2:])
if not c2:
    raise SystemExit(f'{N}: the second loop has no catch (Exception)')
loop2_lines = s[ob2 + 1:cb2 - 1]
loop2_lines = loop2_lines[loop2_lines.index(eol) + len(eol):]  # drop the brace line's end
loop2_lines = loop2_lines.rstrip('\t')
# the sort and rebuild statements: the block run when no exception was stored
dis, _ = one(r'^\t+(?P<e>\w+)\?\.Dispose\(\);\r?\n\t+Exception (?P<x>\w+);\r?\n(?P<i2>\t+)if \((?P=x) == null\)\r?\n', wob, wend, 'the dispose and the no-exception test')
if dis['e'] != en['e']:
    raise SystemExit(f'{N}: the dispose is not on the second enumerator')
okb = wob + dis.end()
okob = s.index('{', okb - 1)
okcb = _block_end(s, okob)
ok = s[okob + 1:okcb - 1]
ok = ok[ok.index(eol) + len(eol):].rstrip('\t')
rt = re.search(r'(?m)^\t+return;\r?\n\Z', ok)
if not rt:
    raise SystemExit(f'{N}: the no-exception block does not end with return')
ok = ok[:rt.start()]
# what follows the loop: the rethrow and the method's end
tail = re.match(r'\r?\n' + i + r'throw ' + w['ex'] + r';\r?\n(?P<ci>\t*)\}', s[wend:])
if not tail or wend + tail.end() != b:
    raise SystemExit(f'{N}: the method does not end with the rethrow after the loop')
d1 = '\t' * (len(i) + 1)
new = (dedent(first, 1) + eol
       + f"{i}IReadOnlyList<SavedActivity> {act['l']} = Singleton<ActivityTracker>.I.Activities; {TAG}: the second loop, under a finally{eol}"
       + f"{i}IEnumerator<SavedActivity> {en['e']} = {act['l']}.GetEnumerator(); {TAG}: outside the protected range (0x4d82504){eol}"
       + f"{i}try {TAG}: handler 0x4d82800 disposes and rethrows{eol}"
       + f"{i}{{{eol}"
       + dedent(loop2_lines, 1)
       + f"{i}}}{eol}"
       + f"{i}finally {TAG}: the stored exception goes on unchanged (0x4d827e8){eol}"
       + f"{i}{{{eol}"
       + f"{d1}{en['e']}?.Dispose(); {TAG}: IDisposable.Dispose when not null (0x4d82668){eol}"
       + f"{i}}}{eol}"
       + dedent(ok, len(dis['i2']) - len(i) + 1))
s = s[:wstart] + new + s[wend + tail.start('ci'):]
write(P, s)
print(f'{N}: WristMenuNotificationPanel.HandleActivitiesChanged disposes the second enumerator in a finally (1 method)')
