"""TypeExtensions (Sirenix.Utilities): two NaNs compare equal, and GetCastMethod's second loop disposes in a finally
(see port/REPAIRS.md #828).

FloatEqualityComparer (v200609, 0x8c82e0c): the absolute bit pattern of a is compared with the first NaN pattern
(0x8c82e0c..0x8c82e20, below it goes to the plain a == b compare), then b's (0x8c82e24..0x8c82e34, not above infinity
goes to the compare), and only when both are NaN does it return true (0x8c82e38). DoubleEqualityComparer (0x8c82e4c)
is the same with the double patterns (0x8c82e4c..0x8c82e78). The recovered C# compares the absolute value against a
NaN constant, which is always false, so two NaNs compared unequal (the equality delegates handed out for float and
double). The test becomes IsNaN of both.

GetCastMethod (0x8c82098): every landing pad of the second enumeration's calls (0x8c825ec..0x8c82688) goes to one
handler (0x8c827fc) that keeps the exception without a type test, disposes the enumerator when it is not null
(0x8c826b4..0x8c82710) and rethrows the same exception (0x8c82788, the end-of-finally rethrow); without an exception it
returns the current method when the last MoveNext gave true (found) and null otherwise (0x8c82714..0x8c82720). That is
a try/finally around the loop. The recovered C# turned it into a catch that keeps the exception and throws it again
after Dispose, which restarts the exception's stack trace in this method. The second loop is written back as the
try/finally with the same calls in the same order. Found by shape: each comparer's signature and its NaN-constant
test (exactly one each); in GetCastMethod the run of declarations after the first loop's finally and the switch on the
first loop's result, which must hold the catch, the rethrow, the case that returns the first loop's method, and the
default case (exactly one).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 828
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Sirenix.Utilities/Sirenix/Utilities/TypeExtensions.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Sirenix.Utilities TypeExtensions not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
eol = '\r\n' if '\r\n' in s else '\n'

# 1. The two NaN comparers.
for ty, nan, inf in (('float', r'0f / 0f', r'1f / 0f'), ('double', r'0\.0 / 0\.0', r'1\.0 / 0\.0')):
    name = 'FloatEqualityComparer' if ty == 'float' else 'DoubleEqualityComparer'
    m = re.search(r'private static bool ' + name + r'\(' + ty + r' (?P<a>\w+), ' + ty + r' (?P<b>\w+)\)\s*\{', s)
    if not m:
        raise SystemExit(f'{N}: {name} not found')
    a, b = m.end() - 1, _block_end(s, m.end() - 1)
    rx = re.compile(r'(?m)^(?P<i>\t+)if \(Math\.Abs\(' + m['a'] + r'\) >= ' + nan + r' && !\(Math\.Abs\(' + m['b']
                    + r'\) <= ' + inf + r'\)\)(?P<eol>\r?\n)')
    ms = list(rx.finditer(s, a, b))
    if len(ms) != 1:
        raise SystemExit(f'{N}: the NaN test in {name} x{len(ms)} (expected 1)')
    x = ms[0]
    new = f"{x['i']}if ({ty}.IsNaN({m['a']}) && {ty}.IsNaN({m['b']})) {TAG}: two NaNs are equal{x['eol']}"
    s = s[:x.start()] + new + s[x.end():]

# 2. GetCastMethod's second loop.
m = re.search(r'public static MethodInfo GetCastMethod\(this Type (?P<frm>\w+), Type (?P<to>\w+), bool (?P<req>\w+) = false\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: GetCastMethod(Type, Type, bool) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)IEnumerator<MethodInfo> \w+;\r?\n(?:\t+(?:bool|MethodInfo|Exception|byte) \w+;\r?\n)+'
                r'\t+switch \((?P<n>\w+)\)\r?\n\t+\{')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the declarations and the switch after the first loop x{len(ms)} (expected 1)')
d = ms[0]
sw_end = _block_end(s, d.end() - 1)
body = s[d.end():sw_end]
c5 = re.findall(r'case 5:\s*return (\w+);', body)
dft = re.findall(r'default:\s*\{\s*return \(MethodInfo\)(\w+);', body)
if len(c5) != 1 or len(dft) != 1 or 'catch (Exception ' not in body or len(re.findall(r'throw \w+;', body)) != 1 \
        or 'GetAllMembers<MethodInfo>' not in body or 'finally' in body:
    raise SystemExit(f'{N}: the switch after the first loop does not have the expected shape '
                     f'(case 5 x{len(c5)}, default x{len(dft)})')
i = d['i']
e = f'portEnumerator{N}'
c = f'portMethod{N}'
lines = [
    f'switch ({d["n"]})',
    '{',
    'case 0:',
    'case 6:',
    '{',
    f'\tIEnumerator<MethodInfo> {e} = {m["to"]}.GetAllMembers<MethodInfo>(BindingFlags.Static | BindingFlags.Public).GetEnumerator();',
    '\ttry',
    '\t{',
    f'\t\twhile ({e}.MoveNext())',
    '\t\t{',
    f'\t\t\tMethodInfo {c} = {e}.Current;',
    f'\t\t\tif (({c}.Name == "op_Implicit" || (!{m["req"]} && {c}.Name == "op_Explicit")) && {c}.GetParameters()[0].ParameterType.IsAssignableFrom({m["frm"]}) && {m["to"]}.IsAssignableFrom({c}.ReturnType))',
    '\t\t\t{',
    f'\t\t\t\treturn {c};',
    '\t\t\t}',
    '\t\t}',
    '\t}',
    '\tfinally',
    '\t{',
    f'\t\t{e}?.Dispose();',
    '\t}',
    '\treturn null;',
    '}',
    'case 5:',
    f'\treturn {c5[0]};',
    'default:',
    f'\treturn (MethodInfo){dft[0]};',
    '}',
]
new = eol.join(f'{i}{ln} {TAG}: the second loop is a try/finally' for ln in lines)
s = s[:d.start()] + new + s[sw_end:]
write(P, s)
print(f'{N}: TypeExtensions Float/DoubleEqualityComparer treat two NaNs as equal (2), GetCastMethod second loop in a try/finally (1)')
