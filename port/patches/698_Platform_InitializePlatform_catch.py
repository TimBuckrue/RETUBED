"""Platform.InitializePlatform: a failed platform start is logged and the async method completes (see port/REPAIRS.md #698).

The machine code (v200609, <InitializePlatform>d__13.MoveNext 0x4d6767c) tests IsInitialized first (0x4d676f0,
outside any user try) and returns through SetResult when it is set. The await of InitializePlatformAsync
(InitializePlatformAsync 0x4d67700, GetAwaiter 0x4d6770c, IsCompleted 0x4d6771c, AwaitOnCompleted 0x4d677a0, and the
GetResult 0x4d67748 on both the first and the resumed step) is covered by the landing pad 0x4d677d8: a catch of
System.Exception (0x4d67808) that logs Debug.LogError of the literal prefix plus the exception's Message (virtual slot
5, 0x4d67834; String.Concat 0x4d67858; LogError 0x4d67880) and then completes normally (0x4d67888 -> state -2,
SetResult). A second handler (0x4d678cc) is the async builder's own catch: state -2 and SetException (0x4d6792c).
The recovered C# had neither: an exception from the platform start escaped MoveNext (out of OnAwake, or out of the
await's continuation after the first frame) without the game's log line, and the builder never completed. MoveNext
is rebuilt in the compiler's layout with both catches.

Found by shape: the MoveNext of the InitializePlatform state machine (the IsInitialized test, the await of
InitializePlatformAsync, and the SetResult end), replaced whole.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 698
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/Platform.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Platform not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
NL = '\r\n' if '\r\n' in s else '\n'
m = re.search(r'private struct CG_InitializePlatform_d__\d+ : IAsyncStateMachine\s*\{', s)
if not m:
    raise SystemExit(f'{N}: the InitializePlatform state machine not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
mv = re.compile(r'(?m)^(?P<i>\t+)private void MoveNext\(\)\s*\{').search(s, a, b)
if not mv:
    raise SystemExit(f'{N}: MoveNext not found in the state machine')
ma, mb = mv.end() - 1, _block_end(s, mv.end() - 1)
body = s[ma:mb]
need = [r'if \(IsInitialized\)', r'(?P<p>\w+)\.InitializePlatformAsync\(\)\.GetAwaiter\(\);', r'CG__t__builder\.AwaitOnCompleted\(ref \w+, ref this\);',
        r'CG__u__1 = default;', r'\w+\.GetResult\(\);', r'CG__t__builder\.SetResult\(\);']
for rxs in need:
    if len(re.findall(rxs, body)) != 1:
        raise SystemExit(f'{N}: MoveNext does not have the expected shape ({rxs})')
if re.search(r'\bcatch\s*\(', body) or body.count('\n') > 40:
    raise SystemExit(f'{N}: MoveNext already has a catch or is not the expected size')
i = mv['i']
t = i + '\t'
L = [
    f'{{ {TAG}: rebuilt with the user catch and the builder catch',
    f'{t}int num = CG__1__state; {TAG}',
    f'{t}Platform platform = CG__4__this; {TAG}',
    f'{t}try {TAG}',
    f'{t}{{ {TAG}',
    f'{t}\tif (num != 0 && IsInitialized) {TAG}: tested outside the user try',
    f'{t}\t{{ {TAG}',
    f'{t}\t\tgoto IL_done; {TAG}',
    f'{t}\t}} {TAG}',
    f'{t}\ttry {TAG}',
    f'{t}\t{{ {TAG}',
    f'{t}\t\tAwaitable.Awaiter awaiter; {TAG}',
    f'{t}\t\tif (num != 0) {TAG}',
    f'{t}\t\t{{ {TAG}',
    f'{t}\t\t\tawaiter = platform.InitializePlatformAsync().GetAwaiter(); {TAG}',
    f'{t}\t\t\tif (!awaiter.IsCompleted) {TAG}',
    f'{t}\t\t\t{{ {TAG}',
    f'{t}\t\t\t\tCG__1__state = 0; {TAG}',
    f'{t}\t\t\t\tCG__u__1 = awaiter; {TAG}',
    f'{t}\t\t\t\tCG__t__builder.AwaitOnCompleted(ref awaiter, ref this); {TAG}',
    f'{t}\t\t\t\treturn; {TAG}',
    f'{t}\t\t\t}} {TAG}',
    f'{t}\t\t}} {TAG}',
    f'{t}\t\telse {TAG}',
    f'{t}\t\t{{ {TAG}',
    f'{t}\t\t\tawaiter = CG__u__1; {TAG}',
    f'{t}\t\t\tCG__u__1 = default; {TAG}',
    f'{t}\t\t\tCG__1__state = -1; {TAG}',
    f'{t}\t\t}} {TAG}',
    f'{t}\t\tawaiter.GetResult(); {TAG}',
    f'{t}\t}} {TAG}',
    f'{t}\tcatch (Exception ex) {TAG}: the user catch (landing pad 0x4d677d8)',
    f'{t}\t{{ {TAG}',
    f'{t}\t\tDebug.LogError("Failed to initialize platform: " + ex.Message); {TAG}',
    f'{t}\t}} {TAG}',
    f'{t}}} {TAG}',
    f'{t}catch (Exception CG_ex) {TAG}: the builder catch (landing pad 0x4d678cc)',
    f'{t}{{ {TAG}',
    f'{t}\tCG__1__state = -2; {TAG}',
    f'{t}\tCG__t__builder.SetException(CG_ex); {TAG}',
    f'{t}\treturn; {TAG}',
    f'{t}}} {TAG}',
    f'{t}IL_done: {TAG}',
    f'{t}CG__1__state = -2; {TAG}',
    f'{t}CG__t__builder.SetResult(); {TAG}',
    f'{i}}}',
]
s = s[:ma] + NL.join(L) + s[mb:]
write(P, s)
print(f'{N}: Platform.InitializePlatform has its catch and the builder catch (MoveNext rebuilt)')
