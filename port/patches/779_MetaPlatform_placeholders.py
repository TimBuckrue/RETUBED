"""MetaPlatform: the decompiler's leftover placeholders become what the machine code does (see port/REPAIRS.md #779).

Each placeholder throws at run time. MetaPlatform is the Quest platform layer: the PC build runs PCVRPlatform, so none
of these sites runs on PC; they are repaired so the code is the Quest's.
- BeginInstallDlc's state machine (MoveNext 0x4c31aec): the matching asset file is added to the hoisted list with an
  inlined List.Add (the list field read at 0x4c31fe0, then the new item, _version and the store or AddWithResize at
  0x4c32008..0x4c32060); the count for the found-files log is the list's size (0x4c32150); the download loop
  enumerates the list (0x4c322cc). The progress loop (0x4c3265c..0x4c326e4) takes the awaited download update (typed
  object in the C#): when its asset id equals the item's (0x4c32670), a transferred count of -1 sets the item's progress
  to 0 (0x4c326b0), a completed update sets IsComplete and progress 1 (0x4c32698, 0x4c3269c), and otherwise progress is
  transferred / total (0x4c326b8..0x4c326cc, the total through double); then the progress is summed and IsComplete
  joined (0x4c326d0..0x4c326e0). Its outer catch faults the builder with the caught exception (0x4c328f8).
- InitializeAsync's state machine (MoveNext 0x4c32af8): the four type tests before the stores into the log line's
  object array (0x4c344bc, 0x4c344f0, 0x4c34528, 0x4c34560) are the array store's own covariance check, which a C#
  store into an object array makes itself; the outer catch sets the state to -2 and faults the builder (0x4c34b9c,
  0x4c34ba0); every completing path sets the state to -2 and completes the builder (0x4c346d4, 0x4c346dc). An else
  branch of the catch that cannot run (its test is a constant 1) held more placeholders and goes.
- ThreadWorker (0x4c2f508): on a signature mismatch the coroutine is started on this (0x4c2fa00..0x4c2fa10).
- GetOVRHandTracking (0x4c302ec): both hand states are converted on this (0x4c3057c, 0x4c30598).
The methods' notes that parts were not recovered go once no placeholder is left. Found by shape: each placeholder by
its pseudo-operation and the offsets it names (the fields listed above), inside its own method.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 779
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong.Platforms.Meta/Footlong/Platforms/Meta/MetaPlatform.cs'
if not os.path.exists(path(P)):
    print(f'{N}: MetaPlatform not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
NOTE = r'(?m)^\t+__Rewind\.Note\("\d+ part\(s\) of this method were not recovered[^\n]*\n'
count = 0


def block(sig, what, start=0):
    m = re.compile(sig).search(s, start)
    if not m:
        raise SystemExit(f'{N}: {what} not found')
    return m.end() - 1, _block_end(s, m.end() - 1)


def sub1(rx, rep, t, what, n=1):
    global count
    ms = list(re.finditer(rx, t))
    if len(ms) != n:
        raise SystemExit(f'{N}: {what} x{len(ms)} (expected {n})')
    for g in reversed(ms):
        t = t[:g.start()] + (rep(g) if callable(rep) else g.expand(rep)) + t[g.end():]
    count += n
    return t


def drop_note(t, what):
    if re.search(r'__Rewind\.(?!Note\b)', t):
        raise SystemExit(f'{N}: {what} still holds a placeholder')
    return sub1(NOTE, '', t, f'the note of {what}')


# ---- BeginInstallDlc's state machine
st = re.search(r'private struct CG_BeginInstallDlc_d__46\b', s)
if not st:
    raise SystemExit(f'{N}: the BeginInstallDlc state machine not found')
a, b = block(r'private unsafe void MoveNext\(\)\s*\{', 'BeginInstallDlc MoveNext', st.end())
t = s[a:b]
L = 'CG_thisDlc_5__2'
if not re.search(r'private List<AssetFileDownloadData> ' + L + ';', s[st.end():a]):
    raise SystemExit(f'{N}: the hoisted list field is not there')


def add_rep(g):
    mid = g['mid']
    names = re.findall(r'(?m)^\t+(?:long|int) (\w+) = ', mid)
    if len(names) != 3 or not all('__Rewind.' in ln or re.match(r'\t+long \w+ = \w+;$', ln) for ln in mid.splitlines()):
        raise SystemExit(f'{N}: the inlined List.Add does not have the expected shape')
    add_rep.names = names
    i, e = g['i'], g['eol']
    return (f'{i}List<AssetFileDownloadData> port{N}ThisDlc = {L}; {TAG}: the list field, read before the item is made{e}'
            + g['new']
            + f"{i}port{N}ThisDlc.Add({g['item']}); {TAG}: List.Add, inlined in the machine code{e}")


t = sub1(r'(?m)^(?P<i>\t+)long (?P<bits>\w+) = __Rewind\.Opaque<long>\("__load8\(local157\)"\);(?P<eol>\r?\n)'
         r'(?P<new>\t+AssetFileDownloadData (?P<item>\w+) = new AssetFileDownloadData\(\w+\);\r?\n)'
         r'(?P<mid>(?:\t+[^\n]*\r?\n){4})'
         r'\t+__Rewind\.Reference<List<AssetFileDownloadData>>\((?P=bits)\)\.Add\((?P=item)\);\r?\n', add_rep, t,
         'the inlined List.Add')
for nm in add_rep.names:
    if re.search(r'\b' + nm + r'\b', t):
        raise SystemExit(f'{N}: {nm} of the inlined List.Add is still used')
t = sub1(r'(?m)^(?P<i>\t+)int (?P<n>\w+) = __Rewind\.Opaque<int>\("__load4\(\(__load8\(local157\) \+ 24L\)\)"\);(?P<e>\r?\n)',
         r'\g<i>int \g<n> = ' + L + r'.Count; ' + TAG + r': the list size, for the found-files log\g<e>', t, 'the list count')
t = sub1(r'__Rewind\.Opaque<List<AssetFileDownloadData>>\("__load8\(local157\)"\)\.GetEnumerator\(\);(?P<e>[^\n]*?)(?P<eol>\r?\n)',
         L + r'.GetEnumerator(); ' + TAG + r': the list itself\g<eol>', t, 'the download loop enumerator')
R = list(re.finditer(r'(?m)^(?P<i>\t+)object (?P<r>\w+) = (?P<aw>\w+)\.GetResult\(\);(?P<e>\r?\n)', t))
if len(R) != 1:
    raise SystemExit(f'{N}: the awaited download update x{len(R)} (expected 1)')
upd = R[0]['r']
t = sub1(r'(?m)^(?P<i>\t+)object (?P<r>' + upd + r') = (?P<aw>\w+)\.GetResult\(\);(?P<e>\r?\n)',
         r'\g<i>AssetFileDownloadUpdate \g<r> = \g<aw>.GetResult(); ' + TAG + r': the update, typed\g<e>', t, 'the update')
C = list(re.finditer(r'(?m)^(?P<i>\t+)object (?P<c>\w+) = (?P<en>\w+)\.Current;(?P<e>\r?\n)', t))
if len(C) != 1:
    raise SystemExit(f'{N}: the progress loop item x{len(C)} (expected 1)')
cur = C[0]['c']
t = sub1(r'(?m)^(?P<i>\t+)object (?P<c>' + cur + r') = (?P<en>\w+)\.Current;(?P<e>\r?\n)',
         r'\g<i>\g<c> = \g<en>.Current; ' + TAG + r': the item, typed (declared before the loop)\g<e>', t, 'the item')
# the loop body after the try reads the item too: it is declared before the progress loop's while (true)
W = [x for x in re.finditer(r'(?m)^(?P<i>\t+)while \(true\)(?P<e>\r?\n)', t) if x.start() < C[0].start()]
if not W or t.count('\n', W[-1].end(), C[0].start()) > 8:
    raise SystemExit(f'{N}: the progress loop does not start just before the item read')
w = W[-1]
t = (t[:w.start()] + f"{w['i']}AssetFileDownloadData {cur} = null; {TAG}: the item of the progress loop, typed{w['e']}"
     + t[w.start():])
first = list(re.finditer(r'if \(__Rewind\.Opaque<long>\("[^"\n]*\((?P<tu>t\d+) \+ 24L\)[^"\n]*"\) != '
                         r'__Rewind\.Opaque<long>\("[^"\n]*\((?P<tc>t\d+) \+ 16L\)[^"\n]*"\)\)', t))
if len(first) != 1:
    raise SystemExit(f'{N}: the asset id test of the progress loop x{len(first)} (expected 1)')
first = first[0]
tu, tc = first['tu'], first['tc']
E = r'(?P<e>\r?\n)'


def OPQ(tv, off, ty):
    return r'__Rewind\.Opaque<' + ty + r'>\("[^"\n]*\(' + tv + r' \+ ' + off + r'L\)[^"\n]*"\)'


def F(tv, off, val):
    return r'__Rewind\.Effect\("__store\d\([^"\n]*\(' + tv + r' \+ ' + off + r'L\)\)\), ' + val + r'\)"\);'


t = sub1(r'if \(' + OPQ(tu, '24', 'long') + r' != __Rewind\.Opaque<long>\("[^"\n]*\(' + tc + r' \+ 16L\)[^"\n]*"\)\)' + E,
         f'if ({upd}.AssetId != {cur}.AssetDetails.AssetId) {TAG}: the update is for this item\\g<e>', t, 'the asset id test')
t = sub1(r'(?m)^(?P<i>\t+)(?P<b>\w+) = \(byte\)\(\(\(' + OPQ(tc, '28', 'byte') + r' != 0\) \? 1u : 0u\) & \(uint\)(?P=b)\);' + E,
         r'\g<i>\g<b> = (byte)((' + cur + r'.IsComplete ? 1u : 0u) & (uint)\g<b>); ' + TAG + r': every item complete\g<e>', t,
         'the IsComplete join')
t = sub1(r'(?m)^(?P<i>\t+)int (?P<v>\w+) = ' + OPQ(tc, '24', 'int') + r';\r?\n(?P=i)(?P<p>\w+) = BitConverter\.Int32BitsToSingle\((?P=v)\);' + E,
         r'\g<i>\g<p> = ' + cur + r'.Progress; ' + TAG + r': the progress of the item\g<e>', t, 'the progress read')
t = sub1(r'(?m)^(?P<i>\t+)long (?P<n>\w+) = ' + OPQ(tu, '40', 'long') + r';' + E,
         r'\g<i>long \g<n> = ' + upd + r'.BytesTransferred; ' + TAG + r'\g<e>', t, 'the transferred count')
t = sub1(r'if \(' + OPQ(tu, '48', 'byte') + r' != 0\)' + E,
         f'if ({upd}.Completed) {TAG}\\g<e>', t, 'the completed test')
t = sub1(r'(?m)^(?P<i>\t+)' + F(tc, '28', '1') + E,
         r'\g<i>' + cur + r'.IsComplete = true; ' + TAG + r'\g<e>', t, 'the IsComplete store')
t = sub1(r'(?m)^(?P<i>\t+)' + F(tc, '24', '1065353216') + E,
         r'\g<i>' + cur + r'.Progress = 1f; ' + TAG + r'\g<e>', t, 'the progress 1 store')
t = sub1(r'(?m)^(?P<i>\t+)float (?P<q>\w+) = \(float\)(?P<n>\w+) / \(float\)\(double\)\(ulong\)' + OPQ(tu, '32', 'long') + r';' + E,
         r'\g<i>float \g<q> = (float)\g<n> / (float)(double)' + upd + r'.BytesTotal; ' + TAG + r': the total through double\g<e>', t,
         'the progress division')
q = re.search(r'float (\w+) = \(float\)\w+ / \(float\)\(double\)' + upd + r'\.BytesTotal;', t).group(1)
t = sub1(r'(?m)^(?P<i>\t+)' + F(tc, '24', r't\d+') + E,
         r'\g<i>' + cur + r'.Progress = ' + q + r'; ' + TAG + r'\g<e>', t, 'the progress store')
t = sub1(r'(?m)^(?P<i>\t+)' + F(tc, '24', '0') + E,
         r'\g<i>' + cur + r'.Progress = 0f; ' + TAG + r'\g<e>', t, 'the progress 0 store')
t = sub1(r'(?m)^(?P<i>\t+)catch \(Exception\)(?P<e>\r?\n)(?P<body>(?P=i)\{\r?\n\t+CG__1__state = -2;\r?\n\t+' + L
         + r' = null;\r?\n\t+CG_completionSource_5__3 = null;\r?\n)(?P<j>\t+)__Rewind\.Effect\("__native_0x[0-9A-Fa-f]+\(&this\.<>t__builder[^\n]*\n',
         lambda g: (f"{g['i']}catch (Exception port{N}Exception) {TAG}: the caught exception{g['e']}" + g['body']
                    + f"{g['j']}CG__t__builder.SetException(port{N}Exception); {TAG}: faults the install{g['e']}"), t,
         'the outer catch')
t = drop_note(t, 'BeginInstallDlc MoveNext')
s = s[:a] + t + s[b:]

# ---- InitializeAsync's state machine
st = re.search(r'private struct CG_InitializeAsync_d__8\b', s)
if not st:
    raise SystemExit(f'{N}: the InitializeAsync state machine not found')
a, b = block(r'private unsafe void MoveNext\(\)\s*\{', 'InitializeAsync MoveNext', st.end())
t = s[a:b]
t = sub1(r'(?m)^(?P<i>\t+)if \((?P<v>\w+) != null\)\r?\n(?P=i)\{\r?\n\t+long (?P<n>\w+) = __Rewind\.Opaque<long>\("__IsInst\(t\d+\)"\);\r?\n'
         r'\t+if \((?P=n) == 0L\)\r?\n\t+\{\r?\n\t+\w+ = \(nint\)[^\n]*;\r?\n\t+throw new ArrayTypeMismatchException\(\);\r?\n\t+\}\r?\n(?P=i)\}' + E,
         r'\g<i>' + TAG + r': the store into the object array below makes its own type check (always passes)\g<e>', t,
         'the array store type tests', n=4)
cm = list(re.finditer(r'(?m)^(?P<i>\t+)catch \(Exception (?P<ex>\w+)\)\r?\n(?P=i)\{', t))
cm = [g for g in cm if re.search(r'__Rewind\.Effect\("__store4\(__undefined\(\), -2\)"\)', t[g.end():_block_end(t, g.end() - 1)])]
if len(cm) != 1:
    raise SystemExit(f'{N}: the outer catch of InitializeAsync x{len(cm)} (expected 1)')
c0, c1 = cm[0].end() - 1, _block_end(t, cm[0].end() - 1)
ex = cm[0]['ex']
ct = t[c0:c1]
ct = sub1(r'(?m)^(?P<i>\t+)__Rewind\.Effect\("__store4\(__undefined\(\), -2\)"\);\r?\n(?P=i)__Rewind\.Effect\("__native_0x[0-9A-Fa-f]+\(\(__undefined\(\) \+ 8L\)[^\n]*?(?P<e>\r?\n)',
          r'\g<i>CG__1__state = -2; ' + TAG + r': the state machine is done\g<e>\g<i>CG__t__builder.SetException(' + ex + r'); '
          + TAG + r': faults the initialization\g<e>', ct, 'the outer catch placeholders')
ct = sub1(r'(?m)^(?P<i>\t+)\}\r?\n(?P=i)else\r?\n(?P=i)\{\r?\n(?:\t+[^\n]*__Rewind\.[^\n]*\r?\n){3}(?P=i)\}' + E,
          r'\g<i>} ' + TAG + r': the else that cannot run (its test is the constant 1) removed\g<e>', ct, 'the dead else')
t = t[:c0] + ct + t[c1:]
t = sub1(r'(?m)^(?P<i>\t+)(?P<r>\w+)\.CG__1__state = -2;\r?\n(?P=i)__Rewind\.Effect\("__native_0x[0-9A-Fa-f]+\(&\*m\d+\.<>t__builder[^\n]*?(?P<e>\r?\n)',
         r'\g<i>\g<r>.CG__1__state = -2;\g<e>\g<i>\g<r>.CG__t__builder.SetResult(); ' + TAG + r': completes the initialization\g<e>', t,
         'the completion')
t = drop_note(t, 'InitializeAsync MoveNext')
s = s[:a] + t + s[b:]

# ---- ThreadWorker
a, b = block(r'public void ThreadWorker\(\)\s*\{', 'ThreadWorker')
t = s[a:b]
t = sub1(r'StartCoroutine\(__Rewind\.Reference<MetaPlatform>\([^;\n]*?\)\.GetObjectOrItemDescription\(\)\);(?P<e>\r?\n)',
         r'StartCoroutine(GetObjectOrItemDescription()); ' + TAG + r': started on this\g<e>', t, 'the coroutine start')
if '__Rewind.' in t:
    raise SystemExit(f'{N}: ThreadWorker still holds a placeholder')
s = s[:a] + t + s[b:]

# ---- GetOVRHandTracking
a, b = block(r'private void GetOVRHandTracking\(\)\s*\{', 'GetOVRHandTracking')
t = s[a:b]
t = sub1(r'__Rewind\.Opaque<MetaPlatform>\("__frame\(\)"\)\.ConvertHandPose\((?P<args>\w+, \w+)\);(?P<e>\r?\n)',
         r'ConvertHandPose(\g<args>); ' + TAG + r': converted on this\g<e>', t, 'the hand pose conversions', n=2)
t = drop_note(t, 'GetOVRHandTracking')
s = s[:a] + t + s[b:]

write(P, s)
print(f'{N}: MetaPlatform placeholders replaced ({count} sites in BeginInstallDlc, InitializeAsync, ThreadWorker, GetOVRHandTracking)')
