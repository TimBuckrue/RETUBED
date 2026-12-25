"""AIManager.SosigPreload.Release: the async method's catch and the loop's finally are back (see port/REPAIRS.md #636).

The machine code (v200609, <Release>d__4.MoveNext 0x4d06cdc) has two handlers, read from its call-site table:
  * the loop's try/finally: the calls from the awaiter's GetResult through AwaitUnsafeOnCompleted (0x4d06e50..0x4d06ed4,
    and the null handle's thrower 0x4d06f54) land at 0x4d06f7c, which keeps the exception, runs the finally at 0x4d06ee0
    (the list enumerator's Dispose when the local state is negative) and rethrows (0x4d06f58);
  * the method's catch: the GetEnumerator call (0x4d06dcc), the finally's Dispose, and that rethrow land at 0x4d06f64 ->
    0x4d06fb0, which tests the type against System.Exception, sets the state to -2, and hands the exception to
    AsyncVoidMethodBuilder.SetException (0x4d07010), then returns.
The rest is the usual foreach over the load requests with an await on each: a null request list ends at once (state
-2, SetResult, 0x4d06db8), a resume (state 0) skips the list test and the enumerator and takes the stored awaiter, each
request's handle is released after its await, and at the end the enumerator is cleared (0x4d06f20), the state set to
-2, and SetResult called. The recovered C# had no try at all: an exception in a release (a null handle, or a handle
released twice) escaped MoveNext into the caller of SosigPreload.Release (the sosig extruder's spawn step or its
teardown loop) instead of being reported through the builder, and on a resumed step it left the builder unfinished.
The MoveNext body is rebuilt as the machine code runs it; the request awaiter's instantiation (repair #069) is kept.
Found by shape: the one MoveNext of the CG_Release_d__4 state machine, recognized by its release call and its lack of
any try.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 636
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/AIManager.cs'
if not os.path.exists(path(P)):
    print(f'{N}: AIManager not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
ms = list(re.finditer(r'private struct CG_Release_d__4 : IAsyncStateMachine\s*\{', s))
if len(ms) != 1:
    raise SystemExit(f'{N}: the CG_Release_d__4 state machine x{len(ms)} (expected 1)')
sa = ms[0].end() - 1
sb = _block_end(s, sa)
mm = list(re.finditer(r'(?m)^(?P<i>\t+)private unsafe void MoveNext\(\)\n(?P=i)\{\n', s[sa:sb]))
if len(mm) != 1:
    raise SystemExit(f'{N}: MoveNext of CG_Release_d__4 x{len(mm)} (expected 1)')
m0 = mm[0]
a = sa + m0.end() - 2
b = _block_end(s, a)
old = s[a:b]
need = [r'\.GetResult\(\)\.Release\(\);', r'\bCG__7__wrap1\.MoveNext\(\)', r'\bCG__t__builder\.AwaitUnsafeOnCompleted\(ref \w+, ref this\);',
        r'\bCG__t__builder\.SetResult\(\);', r'\._requests\.GetEnumerator\(\)']
if any(not re.search(p, old) for p in need) or re.search(r'(?m)^\s*try\s*$', old):
    raise SystemExit(f'{N}: MoveNext of CG_Release_d__4 does not have the expected shape (or already has a try)')
ga = re.search(r'= \(\(IContentLoadRequest<GameObject>\)CG__7__wrap1\.Current\)\.GetAwaiter<GameObject>\(\);(?P<c> // REPAIRED \(port/REPAIRS\.md #069\)[^\n]*)\n'
               r'(?P<k>[ \t]*// \(unused class-initialization read dropped: port/REPAIRS\.md #107\))?', old)
if not ga:
    raise SystemExit(f'{N}: the request awaiter call (repair #069) not found')
CALL = re.search(r'= [^;]+;', ga.group(0)).group(0)
I = m0['i']
T = '\t'
lines = [
    f'{{',
    f'{T}int num = CG__1__state; {TAG}: rebuilt with its catch and the loop\'s finally (0x4d06f7c, 0x4d06f64)',
    f'{T}try',
    f'{T}{{',
    f'{T}{T}if (num != 0)',
    f'{T}{T}{{',
    f'{T}{T}{T}SosigPreload sosigPreload = CG__4__this;',
    f'{T}{T}{T}if (sosigPreload._requests == null)',
    f'{T}{T}{T}{{',
    f'{T}{T}{T}{T}goto IL_end;',
    f'{T}{T}{T}}}',
    f'{T}{T}{T}CG__7__wrap1 = sosigPreload._requests.GetEnumerator();',
    f'{T}{T}}}',
    f'{T}{T}try',
    f'{T}{T}{{',
    f'{T}{T}{T}ContentLoadRequestAwaiter<GameObject> awaiter;',
    f'{T}{T}{T}if (num == 0)',
    f'{T}{T}{T}{{',
    f'{T}{T}{T}{T}awaiter = CG__u__1;',
    f'{T}{T}{T}{T}CG__u__1 = default;',
    f'{T}{T}{T}{T}num = (CG__1__state = -1);',
    f'{T}{T}{T}{T}goto IL_release;',
    f'{T}{T}{T}}}',
    f'{T}{T}{T}goto IL_next;',
    f'{T}{T}{T}IL_release:',
    f'{T}{T}{T}awaiter.GetResult().Release();',
    f'{T}{T}{T}IL_next:',
    f'{T}{T}{T}if (CG__7__wrap1.MoveNext())',
    f'{T}{T}{T}{{',
    f'{T}{T}{T}{T}awaiter {CALL}{ga["c"]}',
] + ([f'{T}{T}{T}{T}{ga["k"].strip()}'] if ga['k'] else []) + [
    f'{T}{T}{T}{T}if (!awaiter.IsCompleted)',
    f'{T}{T}{T}{T}{{',
    f'{T}{T}{T}{T}{T}num = (CG__1__state = 0);',
    f'{T}{T}{T}{T}{T}CG__u__1 = awaiter;',
    f'{T}{T}{T}{T}{T}CG__t__builder.AwaitUnsafeOnCompleted(ref awaiter, ref this);',
    f'{T}{T}{T}{T}{T}return;',
    f'{T}{T}{T}{T}}}',
    f'{T}{T}{T}{T}goto IL_release;',
    f'{T}{T}{T}}}',
    f'{T}{T}}}',
    f'{T}{T}finally',
    f'{T}{T}{{',
    f'{T}{T}{T}if (num < 0) {TAG}: the finally at 0x4d06ee0',
    f'{T}{T}{T}{{',
    f'{T}{T}{T}{T}CG__7__wrap1.Dispose();',
    f'{T}{T}{T}}}',
    f'{T}{T}}}',
    f'{T}{T}CG__7__wrap1 = default;',
    f'{T}}}',
    f'{T}catch (Exception exception) {TAG}: the catch at 0x4d06fb0: state -2, SetException',
    f'{T}{{',
    f'{T}{T}CG__1__state = -2;',
    f'{T}{T}CG__t__builder.SetException(exception);',
    f'{T}{T}return;',
    f'{T}}}',
    f'{T}IL_end:',
    f'{T}CG__1__state = -2;',
    f'{T}CG__t__builder.SetResult();',
    f'}}',
]
new = '\n'.join(lines[:1] + [I + x for x in lines[1:]])
s = s[:a] + new + s[b:]
write(P, s)
print(f'{N}: AIManager.SosigPreload.Release - MoveNext rebuilt with its catch and finally (1 method)')
