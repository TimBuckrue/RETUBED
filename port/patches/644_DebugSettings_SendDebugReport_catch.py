"""DebugSettings.SendDebugReport: the report's catch, the builder's catch, and both loops' finally are back (see port/REPAIRS.md #644).

The machine code (v200609, <SendDebugReport>d__14.MoveNext 0x4d09764) has, by its call-site table:
  * a user catch: every call from CaptureScreenshot (0x4d09a00) through SendForumMessages (0x4d0a3c0) and the task
    awaiter's GetResult (0x4d0a3ec) lands at 0x4d0a5cc, which tests for System.Exception (0x4d0a5f4), logs the exception
    with Debug.LogError (0x4d0a638), calls LogWatcher.ForceFlushLog (0x4d0a640), and then completes normally (0x4d0a3f0:
    state -2, SetResult);
  * the builder's catch: an exception inside that handler (pads 0x4d0a674 / 0x4d0a678 / 0x4d0a68c) reaches 0x4d0a690,
    which tests for System.Exception, sets the state to -2, and calls SetException (0x4d0a6f4);
  * the foreach over the message files: a finally (0x4d0a204..0x4d0a274) disposes the files enumerator when the local
    state is negative and it is not null; the foreach over the messages: a finally (0x4d0a344..0x4d0a360) disposes the
    list enumerator when the local state is negative.
The recovered C# had none of these, so a failing report (the screenshot, a network fault in SendForumMessages) threw
out of MoveNext instead of being logged and flushed, and the enumerators were disposed only on the normal path. Nothing
in the game calls SendDebugReport (private, no call site in the machine code), so no player sees it; the structure is
put back as the machine code has it. The MoveNext body is rebuilt around the statements of the tree, which are kept as
they are (the report text, the screenshot file, the file renames, the forum message call).
Found by shape: the one MoveNext of CG_SendDebugReport_d__14 (the screenshot awaiter, the two enumerators, the forum
message awaiter), which must have no try.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 644
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/DebugSettings.cs'
if not os.path.exists(path(P)):
    print(f'{N}: DebugSettings not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
ms = list(re.finditer(r'private struct CG_SendDebugReport_d__14 : IAsyncStateMachine\s*\{', s))
if len(ms) != 1:
    raise SystemExit(f'{N}: the CG_SendDebugReport_d__14 state machine x{len(ms)} (expected 1)')
sa = ms[0].end() - 1
sb = _block_end(s, sa)
mm = list(re.finditer(r'(?m)^(?P<i>\t+)private void MoveNext\(\)\n(?P=i)\{\n', s[sa:sb]))
if len(mm) != 1:
    raise SystemExit(f'{N}: MoveNext of CG_SendDebugReport_d__14 x{len(mm)} (expected 1)')
m0 = mm[0]
ba = sa + m0.end() - 2
bb = _block_end(s, ba)
old = s[ba:bb]
if re.search(r'(?m)^\s*try\s*$', old):
    raise SystemExit(f'{N}: SendDebugReport already has a try')


def one(rx, what, start=0):
    xs = list(re.compile(rx).finditer(old, start))
    if len(xs) != 1:
        raise SystemExit(f'{N}: SendDebugReport: {what} x{len(xs)} (expected 1)')
    return xs[0]


shot = one(r'(?m)^\t+\w+ = (CaptureScreenshot\(\)\.GetAwaiter\(\));\n', 'the screenshot awaiter')
res = one(r'(?m)^\t+byte\[\] \w+ = (?P<a>\w+)\.GetResult\(\);\n', 'the screenshot result')
en = one(r'(?m)^(?P<i>\t+)List<DiscordWebhookMessageContent>\.Enumerator (?P<e>\w+) = \w+\.GetEnumerator\(\);\n'
         r'(?P=i)while \((?P=e)\.MoveNext\(\)\)\n(?P=i)\{\n', 'the message enumerator')
mid = old[res.start():en.start()]
e1 = en['e']
ow_open = en.end() - 2                      # the '{' of the message loop
ow_end = _block_end(old, ow_open)
loop = old[ow_open + 2:ow_end - 1]          # the message loop's body, without its braces
fe = re.search(r'(?m)^(?P<i>\t+)IEnumerator<DiscordWebhookMessageContent\.FileParameter> (?P<e>\w+) = \w+\.GetEnumerator\(\);\n', loop)
if not fe:
    raise SystemExit(f'{N}: SendDebugReport: the files enumerator not found')
e2 = fe['e']
iw = re.compile(r'(?m)^(?P<i>\t+)while \(' + e2 + r'\.MoveNext\(\)\)\n(?P=i)\{\n').search(loop, fe.end())
if not iw or iw.start() != fe.end():
    raise SystemExit(f'{N}: SendDebugReport: the files loop does not follow its enumerator')
iw_end = _block_end(loop, iw.end() - 2) + 1   # past the '}' and its newline
d2 = re.compile(r'(?m)^(?P<i>\t+)if \(0 > \w+\)\n(?P=i)\{\n(?P=i)\t' + e2 + r'\?\.Dispose\(\);\n(?P=i)\}\n\t*$').match(loop, iw_end)
if not d2:
    raise SystemExit(f'{N}: SendDebugReport: the files enumerator Dispose does not have the expected shape')
d1 = re.compile(r'(?m)^(?P<i>\t+)if \(0 > \w+\)\n(?P=i)\{\n(?P=i)\t' + e1 + r'\.Dispose\(\);\n(?P=i)\}\n').match(old, ow_end + 1)
if not d1:
    raise SystemExit(f'{N}: SendDebugReport: the message enumerator Dispose does not follow the loop')
send = one(r'(?m)^\t+\w+ = (DiscordWebhook\.SendForumMessages\([^\n]*\)\.GetAwaiter\(\));\n', 'the forum message awaiter', d1.end())
if not re.match(r'(?m)\t+if \(16 == 16\)\n', old[d1.end():]):
    raise SystemExit(f'{N}: SendDebugReport: the forum message block does not follow the loops')


def indent(text, k):
    return ''.join(('\t' * k + ln + '\n') if ln.strip() else '\n' for ln in text.rstrip('\n').split('\n'))


I = m0['i']
T = '\t'
pre = loop[:fe.end()]          # files read and the files enumerator, at the loop's indentation
inner = loop[iw.start():iw_end]
out = []
def add(depth, text):
    out.append(I + T * depth + text + '\n')

add(1, f'int num = CG__1__state; {TAG}: rebuilt with the user catch (0x4d0a5cc), the builder catch (0x4d0a690), and the loops\' finally')
add(1, 'try')
add(1, '{')
add(2, 'TaskAwaiter awaiter;')
add(2, f'try {TAG}: CaptureScreenshot (0x4d09a00) through GetResult (0x4d0a3ec) land in 0x4d0a5cc')
add(2, '{')
add(3, 'Awaitable<byte[]>.Awaiter ' + res['a'] + ';')
add(3, 'if (num != 0)')
add(3, '{')
add(4, 'if (num == 1)')
add(4, '{')
add(5, 'awaiter = CG__u__2;')
add(5, 'CG__u__2 = default;')
add(5, 'num = (CG__1__state = -1);')
add(5, 'goto IL_result;')
add(4, '}')
add(4, f'{res["a"]} = {shot.group(1)};')
add(4, f'if (!{res["a"]}.IsCompleted)')
add(4, '{')
add(5, 'num = (CG__1__state = 0);')
add(5, f'CG__u__1 = {res["a"]};')
add(5, f'CG__t__builder.AwaitOnCompleted(ref {res["a"]}, ref this);')
add(5, 'return;')
add(4, '}')
add(3, '}')
add(3, 'else')
add(3, '{')
add(4, f'{res["a"]} = CG__u__1;')
add(4, 'CG__u__1 = default;')
add(4, 'num = (CG__1__state = -1);')
add(3, '}')
head = ''.join(out)
# the kept statements were at the method body's indentation (I + 1 tab): two more tabs put them in the user try
body = head + indent(mid, 2) + indent(old[en.start():en.end() - len(en['i']) - 2].rstrip('\n').split('\n')[0] + '\n', 2)
out = []
add(3, 'try')
add(3, '{')
add(4, f'while ({e1}.MoveNext())')
add(4, '{')
body += ''.join(out) + indent(pre, 3)
out = []
add(5, 'try')
add(5, '{')
body += ''.join(out) + indent(inner, 4)
out = []
add(5, '}')
add(5, f'finally {TAG}: the files enumerator\'s finally (0x4d0a204..0x4d0a274)')
add(5, '{')
add(6, f'if (num < 0 && {e2} != null)')
add(6, '{')
add(7, f'{e2}.Dispose();')
add(6, '}')
add(5, '}')
add(4, '}')
add(3, '}')
add(3, f'finally {TAG}: the message enumerator\'s finally (0x4d0a344..0x4d0a360)')
add(3, '{')
add(4, 'if (num < 0)')
add(4, '{')
add(5, f'{e1}.Dispose();')
add(4, '}')
add(3, '}')
add(3, f'awaiter = {send.group(1)};')
add(3, 'if (!awaiter.IsCompleted)')
add(3, '{')
add(4, 'num = (CG__1__state = 1);')
add(4, 'CG__u__2 = awaiter;')
add(4, 'CG__t__builder.AwaitUnsafeOnCompleted(ref awaiter, ref this);')
add(4, 'return;')
add(3, '}')
add(3, 'IL_result:')
add(3, 'awaiter.GetResult();')
add(2, '}')
add(2, f'catch (Exception message) {TAG}: System.Exception: logged, the log flushed, then the normal end (0x4d0a638, 0x4d0a640)')
add(2, '{')
add(3, "UnityEngine.Debug.LogError(message);")
add(3, 'LogWatcher.ForceFlushLog();')
add(2, '}')
add(1, '}')
add(1, f'catch (Exception exception) {TAG}: state -2, SetException (0x4d0a6e4..0x4d0a6f4)')
add(1, '{')
add(2, 'CG__1__state = -2;')
add(2, 'CG__t__builder.SetException(exception);')
add(2, 'return;')
add(1, '}')
add(1, 'CG__1__state = -2;')
add(1, 'CG__t__builder.SetResult();')
body += ''.join(out)
new = '{\n' + body + I + '}'
s = s[:ba] + new + s[bb:]
write(P, s)
print(f'{N}: DebugSettings.SendDebugReport - MoveNext rebuilt with its two catches and both loops\' finally (1 method)')
