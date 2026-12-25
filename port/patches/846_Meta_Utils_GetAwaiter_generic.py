"""Footlong.Platforms.Meta.Utils.GetAwaiter<T>: the completion source is stored in and read from the closure (see port/REPAIRS.md #846).

The generic GetAwaiter<T>(Request<T>) makes a closure object, makes an awaitable completion source, stores it in the
closure's only field (completionSource, +0x10), hands the closure's callback to the request's OnComplete, reads the
field back, and returns its awaitable's awaiter. Its shared generic code is not in the sweep's ledger (the ledger's
GetAwaiter row, 0x4c35110, is the non-generic overload, which does the same steps with Message: closure 0x4c351a8,
completion source 0x4c351bc, the store 0x4c351e8, the callback 0x4c3520c, OnComplete 0x4c35220, the load 0x4c35224,
the awaiter 0x4c35250). The decompiler read the store and the load of the generic copy but left them as placeholders,
which throw: every call of GetAwaiter<T> threw before the request got its callback. A player could not see it: no call
in the recovered code binds to this overload (an await on a Request<T> uses the platform SDK's own awaiter), so it
stays unreachable. The store and the load are put back as field accesses on the closure, and the two handle locals of
repair 052 that only fed the placeholders are dropped.

Found by shape: the method by signature, the closure and completion source locals, the one store placeholder, the one
load placeholder, and repair 052's handle local with the offset local made from it.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 846
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong.Platforms.Meta/Footlong/Platforms/Meta/Utils.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Meta Utils not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
EOL = '\r\n' if '\r\n' in s else '\n'

mm = list(re.finditer(r'public static Awaitable<Message<T>>\.Awaiter GetAwaiter<T>\(this Request<T> \w+\)\s*\{', s))
if len(mm) != 1:
    raise SystemExit(f'{N}: GetAwaiter<T> x{len(mm)} (expected 1)')
b0 = mm[0].end() - 1
b1 = _block_end(s, b0)
body = s[b0:b1]


def one(rx, what):
    ms = list(re.finditer(rx, body))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {what} x{len(ms)} (expected 1)')
    return ms[0]


obj = one(r'CG__c__DisplayClass2_0<T> (?P<v>\w+) = new CG__c__DisplayClass2_0<T>\(\);', 'the closure local')['v']
acs = one(r'AwaitableCompletionSource<Message<T>> (?P<v>\w+) = new AwaitableCompletionSource<Message<T>>\(\);', 'the completion source local')['v']
st = one(r'(?m)^(?P<i>\t+)__Rewind\.Effect\("__store8\(t\d+, o\d+\)"\);(?P<eol>\r?\n)', 'the store placeholder')
body = body[:st.start()] + f"{st['i']}{obj}.completionSource = {acs}; {TAG}: the closure's field set{st['eol']}" + body[st.end():]
ld = one(r'(?m)^(?P<pre>\t+Awaitable<Message<T>> \w+ = )__Rewind\.Opaque<AwaitableCompletionSource<Message<T>>>\("__load8\(t\d+\)"\)(?P<post>\.Awaitable;)', 'the load placeholder')
body = body[:ld.start()] + f"{ld['pre']}{obj}.completionSource{ld['post']} {TAG}: the closure's field read" + body[ld.end():]
h = one(r'(?m)^\t+long (?P<h>\w+) = 1L; // REPAIRED \(port/REPAIRS\.md #052\): object handle\r?\n', 'the 052 handle local')
body = body[:h.start()] + body[h.end():]
o = one(rf'(?m)^\t+long (?P<o>\w+) = {h["h"]} \+ 16L;\r?\n', 'the offset local')
body = body[:o.start()] + body[o.end():]
if re.search(rf'\b(?:{h["h"]}|{o["o"]})\b', body):
    raise SystemExit(f'{N}: the handle locals are still used')
nt = one(r'(?m)^\t+__Rewind\.Note\("[^"\r\n]*"\);\r?\n', 'the not-recovered note')
body = body[:nt.start()] + body[nt.end():]
if '__Rewind.' in body:
    raise SystemExit(f'{N}: a placeholder is left in GetAwaiter<T>')
s = s[:b0] + body + s[b1:]
write(P, s)
print(f'{N}: Meta Utils.GetAwaiter<T> stores and reads the closure\'s completion source (2 placeholders, 2 locals, 1 note)')
