"""Sirenix DeepReflection.CreateWeakInstanceValueGetter<TResult>: the slow getter is stored in the closure, and the closure returns its value as TResult (see port/REPAIRS.md #847).

The generic CreateWeakInstanceValueGetter<TResult>(Type, string, bool) checks the root type, resolves the member path
with typeof(TResult), refuses a static root, stores CreateSlowDeepInstanceValueGetterDelegate(path) in the closure's
only field (del, +0x10), and returns the closure's lambda; the lambda calls del with the object and unboxes or casts the
result to TResult. Its shared generic code is not in the sweep's ledger (the ledger's row, 0x8c8da54, is the
non-generic overload: root check 0x8c8dab4, GetMemberPath 0x8c8dae8, static test 0x8c8daf0, the slow getter
0x8c8db0c, and the two throws). The decompiler left three placeholders that throw: a load of the method's generic
context at the start (its value was never used), the store of the slow getter, and, in the lambda, the call, the unbox,
and the copy of the result. Every call of the generic overload threw at its first line. A player could not see it: no
call in the recovered code reaches this overload, so it stays unreachable. The unused load is dropped, the store is put
back, and the lambda returns the delegate's result as TResult (a null delegate throws NullReferenceException as the
machine code's own check does).

Found by shape: the method by signature, its one generic-context placeholder line, its one store placeholder and the
member path local, and the closure's lambda by name in the closure class that holds the del field.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 847
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Sirenix.Utilities/Sirenix/Utilities/DeepReflection.cs'
if not os.path.exists(path(P)):
    print(f'{N}: DeepReflection not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
EOL = '\r\n' if '\r\n' in s else '\n'


def one(rx, text, what):
    ms = list(re.finditer(rx, text))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {what} x{len(ms)} (expected 1)')
    return ms[0]


# the method
m = one(r'public static Func<object, TResult> CreateWeakInstanceValueGetter<TResult>\(Type \w+, string \w+, bool \w+ = true\)\s*\{', s, 'CreateWeakInstanceValueGetter<TResult>')
b0 = m.end() - 1
b1 = _block_end(s, b0)
body = s[b0:b1]
obj = one(r'CG__c__DisplayClass11_0<TResult> (?P<v>\w+) = new CG__c__DisplayClass11_0<TResult>\(\);', body, 'the closure local')['v']
mp = one(r'List<PathStep> (?P<v>\w+) = GetMemberPath\(', body, 'the member path local')['v']
ctx = one(r'(?m)^(?P<i>\t+)long (?P<v>\w+) = __Rewind\.Opaque<long>\("__load8\(m0\)"\);(?P<eol>\r?\n)', body, 'the generic context placeholder')
if re.search(rf'\b{ctx["v"]}\b', body[:ctx.start()] + body[ctx.end():]):
    raise SystemExit(f'{N}: the generic context local is used')
body = body[:ctx.start()] + f"{ctx['i']}{TAG}: an unused load of the method's generic context dropped{ctx['eol']}" + body[ctx.end():]
st = one(r'(?m)^(?P<i>\t+)__Rewind\.Effect\("__store8\(\(t\d+ \+ 16L\), DeepReflection\.CreateSlowDeepInstanceValueGetterDelegate\(t\d+\)\)"\);(?P<eol>\r?\n)', body, 'the store placeholder')
body = body[:st.start()] + f"{st['i']}{obj}.del = CreateSlowDeepInstanceValueGetterDelegate({mp}); {TAG}: the slow getter stored in the closure{st['eol']}" + body[st.end():]
nt = one(r'(?m)^\t+__Rewind\.Note\("[^"\r\n]*"\);\r?\n', body, 'the method\'s not-recovered note')
body = body[:nt.start()] + body[nt.end():]
if '__Rewind.' in body:
    raise SystemExit(f'{N}: a placeholder is left in CreateWeakInstanceValueGetter<TResult>')
s = s[:b0] + body + s[b1:]

# the closure's lambda
c = one(r'private sealed class CG__c__DisplayClass11_0<TResult>\s*\{', s, 'the closure class')
c0 = c.end() - 1
c1 = _block_end(s, c0)
cls = s[c0:c1]
one(r'public Func<object, object> del;', cls, 'the closure\'s del field')
lm = one(r'internal TResult CG_CreateWeakInstanceValueGetter_b__0\(object (?P<p>\w+)\)\s*\{', cls, 'the closure\'s lambda')
l0 = lm.end() - 1
l1 = _block_end(cls, l0)
if '__Rewind.' not in cls[l0:l1]:
    raise SystemExit(f'{N}: the lambda holds no placeholder')
ind = re.search(r'(?m)^(\t*)internal TResult CG_CreateWeakInstanceValueGetter_b__0', cls).group(1)
new = (f'{{{EOL}{ind}\t{TAG}: the delegate\'s result returned as TResult{EOL}'
       f'{ind}\treturn (TResult)del({lm["p"]}); {TAG}{EOL}{ind}}}')
cls = cls[:l0] + new + cls[l1:]
s = s[:c0] + cls + s[c1:]
write(P, s)
print(f'{N}: DeepReflection.CreateWeakInstanceValueGetter<TResult> stores the slow getter and its lambda returns the value (3 placeholders, 1 note)')
