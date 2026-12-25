"""Sirenix.Serialization TypeExtensions: two NaN values compare equal, and GetCastMethod's second loop disposes in a finally (see port/REPAIRS.md #816).

1. FloatEqualityComparer (v200609, 0x8c6e6c8) and DoubleEqualityComparer (0x8c6e708): the machine code masks the sign
   off each argument's bits and goes on to "return true" only when both are NaN (0x8c6e6cc..0x8c6e6f4,
   0x8c6e70c..0x8c6e734), else returns a == b. The recovered C# compared the first argument's magnitude with a NaN
   constant, which is always false, so two NaN values compared unequal where the game says equal (Odin's equality
   comparer delegate for float and double). Each test becomes "both are NaN"; found by shape inside each method: the
   one if that compares a magnitude with 0 / 0 and another with 1 / 0.
2. GetCastMethod (0x8c6d95c): the second loop over the target type's static methods ends in a finally: every landing
   pad stores the exception, the common exit disposes the enumerator through its interface (0x8c6df78..0x8c6dfd4) and
   rethrows the stored exception with the rethrow helper (0x8c6e04c..0x8c6e050). The recovered C# caught the
   exception, disposed later, and threw it again as a new throw, which resets its stack trace (only the text of an
   escaping exception's trace differed). The catch becomes a finally with the same dispose, and the later dispose and
   rethrow go with the stored exception locals; found by shape inside GetCastMethod: the catch that stores the
   exception and jumps to a label, and the block that disposes the second enumerator and tests the stored exception.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 816
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Sirenix.Serialization/Sirenix/Serialization/Utilities/TypeExtensions.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Sirenix.Serialization TypeExtensions not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)

# 1. both NaN compare equal
for kind, zero, one in (('float', r'0f / 0f', r'1f / 0f'), ('double', r'0\.0 / 0\.0', r'1\.0 / 0\.0')):
    meth = kind.capitalize() + 'EqualityComparer'
    m = re.search(r'private static bool ' + meth + r'\(' + kind + r' (?P<a>\w+), ' + kind + r' (?P<b>\w+)\)\s*\{', s)
    if not m:
        raise SystemExit(f'{N}: {meth} not found')
    a, b = m.end() - 1, _block_end(s, m.end() - 1)
    rx = re.compile(r'(?m)^(?P<i>\t+)if \(Math\.Abs\(' + m['a'] + r'\) >= ' + zero + r' && !\(Math\.Abs\(' + m['b']
                    + r'\) <= ' + one + r'\)\)(?P<eol>\r?\n)')
    ms = list(rx.finditer(s, a, b))
    if len(ms) != 1:
        raise SystemExit(f'{N}: the NaN test in {meth} x{len(ms)} (expected 1)')
    x = ms[0]
    new = f"{x['i']}if ({kind}.IsNaN({m['a']}) && {kind}.IsNaN({m['b']})) {TAG}: both NaN compare equal, as in the game{x['eol']}"
    s = s[:x.start()] + new + s[x.end():]

# 2. GetCastMethod's second loop ends in a finally
m = re.search(r'public static MethodInfo GetCastMethod\(this Type \w+, Type \w+, bool \w+ = false\)\s*\{', s)
if not m:
    m = re.search(r'public static MethodInfo GetCastMethod\(this Type \w+, Type \w+, bool \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: GetCastMethod(Type, Type, bool) not found')
a = m.end() - 1
e = _block_end(s, a)
body = s[a:e]
NL = r'\r?\n'
rc = re.compile(r'(?m)^(?P<i>\t+)catch \(Exception (?P<e>\w+)\)' + NL + r'(?P=i)\{' + NL
                + r'(?P=i)\t(?P<x2>\w+) = (?P=e);' + NL + r'(?P=i)\tgoto (?P<L>\w+);' + NL + r'(?P=i)\}' + NL
                + r'(?P=i)(?P=x2) = null;' + NL + r'(?P=i)goto (?P=L);(?P<eol>\r?\n)')
ms = list(rc.finditer(body))
if len(ms) != 1:
    raise SystemExit(f'{N}: the catch of the second loop x{len(ms)} (expected 1)')
c = ms[0]
x2, L = c['x2'], c['L']
rd = re.compile(r'(?m)^(?P<j>\t+)(?P<b>\w+) = (?P<b2>\w+);' + NL + r'(?P=j)(?P<en>\w+)\?\.Dispose\(\);' + NL
                + r'(?P=j)if \((?P<x3>\w+) == null\)' + NL + r'(?P=j)\{' + NL
                + r'(?P<body>(?:(?P=j)\t[^\r\n]*\r?\n)+?)(?P=j)\}' + NL + r'(?P=j)throw (?P=x3);(?P<eol>\r?\n)')
ds = list(rd.finditer(body))
if len(ds) != 1:
    raise SystemExit(f'{N}: the dispose and rethrow block x{len(ds)} (expected 1)')
d = ds[0]
x3, en = d['x3'], d['en']
if not re.search(r'(?m)^\t+' + en + r' = \w+;\r?\n\t+try\r?\n', body[:c.start()]):
    raise SystemExit(f'{N}: {en} is not the enumerator of the loop whose catch is rewritten')
inner = ''.join(ln[1:] if ln.startswith('\t') else ln for ln in d['body'].splitlines(True))
newd = f"{d['j']}{d['b']} = {d['b2']}; {TAG}: the enumerator is disposed in the finally above{d['eol']}" + inner
i, eol = c['i'], c['eol']
fin = (f"{i}finally {TAG}: the loop's enumerator, a finally as in the game{eol}"
       f"{i}{{{eol}"
       f"{i}\t{en}?.Dispose(); {TAG}{eol}"
       f"{i}}}{eol}"
       f"{i}goto {L}; {TAG}{eol}")
if d.start() < c.end():
    body = body[:d.start()] + newd + body[d.end():c.start()] + fin + body[c.end():]
else:
    body = body[:c.start()] + fin + body[c.end():d.start()] + newd + body[d.end():]
for rxs, want, what in ((r'(?m)^\t+' + x3 + r' = ' + x2 + r';\r?\n', 1, 'the stored exception copy'),
                        (r'(?m)^\t+' + x3 + r' = null;\r?\n', 1, 'the stored exception reset'),
                        (r'(?m)^\t+Exception ' + x2 + r';\r?\n', 1, 'the caught exception local'),
                        (r'(?m)^\t+Exception ' + x3 + r';\r?\n', 1, 'the stored exception local')):
    got = len(re.findall(rxs, body))
    if got != want:
        raise SystemExit(f'{N}: {what} x{got} (expected {want})')
    body = re.sub(rxs, '', body)
for name in (x2, x3):
    if re.search(r'\b' + name + r'\b', body):
        raise SystemExit(f'{N}: {name} is still used after the rewrite')
s = s[:a] + body + s[e:]
write(P, s)
print(f'{N}: TypeExtensions compares two NaN values equal (2 sites) and GetCastMethod disposes its second loop in a finally (1 site)')
