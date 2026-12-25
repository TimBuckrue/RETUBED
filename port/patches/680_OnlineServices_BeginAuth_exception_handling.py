"""OnlineServices.BeginAuth: the lost exception handling of its state machine (see port/REPAIRS.md #680).

The machine code (v200609, <BeginAuth>d__28.MoveNext 0x4d5520c) has three handlers, all lost in the recovered C#
(Rewind: "exception handling not reconstructed: try region entered in several places"):
- Handler A (0x4d566a8), a System.Exception catch (0x4d566d8) over the authentication part: the Platform.IsInitialized
  wait and its resumed await (0x4d56220..0x4d56260), the services provider, TryBeginAuthenticate and its two log lines
  (0x4d564fc..0x4d565d0), the resumed auth response GetResult, the authenticated test, JObject.Parse, Guid.Parse,
  ToObject<UserProfileData>, Value<string> (0x4d5553c..0x4d55868), and the UserDisplayName store (0x4d55e64). It
  logs "Something went terribly wrong trying to authenticate" with the exception (0x4d5676c, Debug.LogError with one
  argument), sets _state to Offline (0x4d5679c), and completes (0x4d565e0, SetResult).
- Handler B (0x4d56048), a System.Exception catch (0x4d56078) over the display name and summary update: both resumed
  GetResult calls (0x4d55610, 0x4d55d48), GetDisplayName, UpdateUserName, GetPlatform, SerializeObject,
  UpdateSummaryFriendData, and both awaits (0x4d55a34..0x4d55e3c). It logs "Something went terribly wrong trying to
  update user profile data" with the exception (0x4d5610c) and completes without the _loggedInEvents invoke.
- The outer catch (0x4d56164) over everything else (the start, _state = Authenticated, EnableAutoReconnect, the
  _loggedInEvents invoke) and the two handlers' own calls: state -2, <>8__1 cleared, SetException (0x4d561d4).
  SetResult (0x4d56604) is outside every region.
Without them an exception (a malformed auth response, a profile id that is not a GUID) escaped MoveNext, _state stayed
Authenticating, and no log line was written. Not reachable on PC today: repair 077 sets _state to Offline before
Start, so BeginAuth returns at its first test; it matters if online services are enabled on PC. The C# is goto
shaped, with the resume points inside the regions, so each region is put back as several try statements with the
same handler, one per labeled piece: the statements between them are the resume copies and jumps, which cannot
throw, so the covered calls are exactly the machine code's. Declarations without a value that sat between a piece's
label and its first statement stay before its try. The handlers jump to the method's completion label, as a return
from the catch does. The outer try spans the whole body after the state copy; the SetResult call becomes a jump to a
label after the outer catch. Found by shape inside the d__28 state machine: the labeled block that starts with the
Platform.IsInitialized test (up to its jump at the same indentation), the labels it jumps to (the one with a bare
GetResult, the one starting with the auth response GetResult, and from that one the label it ends with, up to the
UserDisplayName store), the labeled block that starts with the state 2 test (to the method's end), the labels it
jumps to (two with a GetResult, one up to its jump at the same indentation), and the completion label.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 680
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/OnlineServices.cs'
if not os.path.exists(path(P)):
    print(f'{N}: OnlineServices not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
EOL = '\r\n' if '\r\n' in s else '\n'
E = re.escape(EOL)
DECL = re.compile(r'(?!goto |return\b)[\w.]+(?:<[\w.<>, ]+>)? \w+;$')


def indent(text):
    return EOL.join(('\t' + l) if l.strip() else l for l in text.split(EOL))


m = re.search(r'private struct CG_BeginAuth_d__28 : IAsyncStateMachine\s*\{', s)
if not m:
    raise SystemExit(f'{N}: the BeginAuth state machine not found')
mm = re.compile(r'private void MoveNext\(\)\s*\{').search(s, m.end(), _block_end(s, m.end() - 1))
if not mm:
    raise SystemExit(f'{N}: BeginAuth MoveNext not found')
A, B = mm.end() - 1, _block_end(s, mm.end() - 1)
close = s.rfind(EOL, A, B - 1) + len(EOL)  # start of the closing brace line


def one(rx, what):
    ms = [x for x in re.finditer(rx, s) if A <= x.start() and x.end() <= close]
    if len(ms) != 1:
        raise SystemExit(f'{N}: {what} x{len(ms)} (expected 1)')
    return ms[0]


def label(lab):
    """(indent, index just past the label line, the lines after it) for a label of the method."""
    g = one(r'(?m)^(?P<i>\t+)' + lab + r':' + E, f'the label {lab}')
    return g['i'], g.end()


def piece_to_jump(start, i, what):
    """From start (a line start) to the end of the first line at indent i that is a jump to a label."""
    e = re.compile(r'(?m)^' + i + r'goto (IL_\w+);' + E).search(s, start, close)
    if not e:
        raise SystemExit(f'{N}: {what}: no jump at its indentation')
    if re.search(r'(?m)^\t*IL_\w+:', s[start:e.start()]):
        raise SystemExit(f'{N}: {what}: a label inside the piece')
    return e.end()


def skip_decls(i, at):
    """Index of the first line after at that is not a declaration without a value at indent i."""
    while True:
        e = s.index(EOL, at)
        line = s[at:e]
        if line.startswith(i) and not line[len(i):].startswith('\t') and DECL.match(line[len(i):]):
            at = e + len(EOL)
            continue
        return at


def getresult_piece(lab, what):
    i, at = label(lab)
    at = skip_decls(i, at)
    g = re.compile(i + r'\w+\.GetResult\(\);' + E).match(s, at)
    if not g:
        raise SystemExit(f'{N}: {what}: no GetResult under {lab}')
    return (at, g.end(), i, [])


pieces = {}  # name -> (start, end, indent, hoisted declaration spans)

# region A
g = one(r'(?m)^(?P<i>\t+)(?P<l>IL_\w+):' + E + r'(?P=i)if \(!Platform\.IsInitialized\)' + E, 'the IsInitialized wait')
a2s = g.end('l') + 1 + len(EOL)
a2e = piece_to_jump(a2s, g['i'], 'the authentication start')
if 'TryBeginAuthenticate' not in s[a2s:a2e]:
    raise SystemExit(f'{N}: the authentication start has not the expected shape')
pieces['A2'] = (a2s, a2e, g['i'], [])
gr, res = [], []
for lab in sorted(set(re.findall(r'goto (IL_\w+);', s[a2s:a2e]))):
    i, at = label(lab)
    at2 = skip_decls(i, at)
    if re.compile(i + r'\w+\.GetResult\(\);' + E).match(s, at2):
        gr.append(lab)
    elif re.compile(i + r'string \w+ = \w+\.GetResult\(\);' + E).match(s, at):
        res.append(lab)
if len(gr) != 1 or len(res) != 1:
    raise SystemExit(f'{N}: the wait resume {gr} and the auth response {res} (expected one each)')
pieces['A1'] = getresult_piece(gr[0], 'the wait resume')
i, at = label(res[0])
a3e = piece_to_jump(at, i, 'the auth response')
if 'Guid.Parse' not in s[at:a3e]:
    raise SystemExit(f'{N}: the auth response piece has not the expected shape')
pieces['A3'] = (at, a3e, i, [])
nxt = re.findall(r'goto (IL_\w+);', s[a3e - 60:a3e])[-1]
i, at = label(nxt)
ud = re.compile(r'(?m)^' + i + r'UserDisplayName = [^\r\n]+;' + E).search(s, at, close)
if not ud or re.search(r'(?m)^\t*IL_\w+:', s[at:ud.start()]):
    raise SystemExit(f'{N}: the UserDisplayName store after {nxt} not found')
hoist = []
for x in re.finditer(r'(?m)^' + i + r'([^\t\r\n][^\r\n]*)' + E, s[at:ud.start()]):
    if DECL.match(x.group(1)):
        hoist.append((at + x.start(), at + x.end()))
pieces['A4'] = (at, ud.end(), i, hoist)

# region B
g = one(r'(?m)^(?P<i>\t+)(?P<l>IL_\w+):' + E + r'(?P=i)if \(\w+ != 2\)' + E, 'the state 2 test')
b4s = g.end('l') + 1 + len(EOL)
pieces['B4'] = (b4s, close, g['i'], [])
if 'GetDisplayName' not in s[b4s:close] or re.search(r'(?m)^\t*IL_\w+:', s[b4s:close]):
    raise SystemExit(f'{N}: the display name piece has not the expected shape')
grb, blk = [], []
for lab in sorted(set(re.findall(r'goto (IL_\w+);', s[b4s:close]))):
    i, at = label(lab)
    if re.compile(i + r'\w+\.GetResult\(\);' + E).match(s, skip_decls(i, at)):
        grb.append(lab)
    else:
        blk.append(lab)
if len(grb) != 2 or len(blk) != 1:
    raise SystemExit(f'{N}: the update resumes {grb} and the summary block {blk} (expected two and one)')
pieces['B1'] = getresult_piece(grb[0], 'an update resume')
pieces['B3'] = getresult_piece(grb[1], 'an update resume')
i, at = label(blk[0])
b2e = piece_to_jump(at, i, 'the summary update')
if 'UpdateSummaryFriendData' not in s[at:b2e]:
    raise SystemExit(f'{N}: the summary update piece has not the expected shape')
pieces['B2'] = (at, b2e, i, [])

# the completion label
done = one(r'(?m)^(?P<i>\t+)(?P<l>IL_\w+):' + E + r'(?P=i)CG__8__1 = null;' + E + r'(?P=i)CG__1__state = -2;' + E
           + r'(?P=i)CG__t__builder\.SetResult\(\);' + E + r'(?P=i)return;' + E, 'the completion label')
DONE = done['l']

spans = sorted((v[0], v[1], k) for k, v in pieces.items())
for (s1, e1, k1), (s2, e2, k2) in zip(spans, spans[1:]):
    if e1 > s2:
        raise SystemExit(f'{N}: pieces {k1} and {k2} overlap')
if done.start() < close and any(st <= done.start() < en for st, en, _ in spans):
    raise SystemExit(f'{N}: the completion label is inside a piece')

HANDLER = {
    'A': ['Debug.LogError("[OnlineServices] Something went terribly wrong trying to authenticate:\\n" + CG_authEx);',
          '_state = AuthState.Offline;', f'goto {DONE};'],
    'B': ['Debug.LogError("[OnlineServices] Something went terribly wrong trying to update user profile data:\\n" + CG_authEx);',
          f'goto {DONE};'],
}
WHAT = {'A': 'the authentication', 'B': 'the profile data update'}

for st, en, k in sorted(spans, reverse=True):
    _, _, i, hoist = pieces[k]
    body = s[st:en]
    decls = ''
    for hs, he in sorted(hoist, reverse=True):
        decls = s[hs:he] + decls
        body = body[:hs - st] + body[he - st:]
    r = k[0]
    new = (decls + f'{i}try {TAG}: {WHAT[r]} catch{EOL}{i}{{{EOL}' + indent(body) + f'{i}}}{EOL}'
           f'{i}catch (Exception CG_authEx) {TAG}: logs, as compiled{EOL}{i}{{{EOL}'
           + ''.join(f'{i}\t{l}{EOL}' for l in HANDLER[r]) + f'{i}}}{EOL}')
    s = s[:st] + new + s[en:]

# the outer catch
m = re.search(r'private struct CG_BeginAuth_d__28 : IAsyncStateMachine\s*\{', s)
mm = re.compile(r'private void MoveNext\(\)\s*\{').search(s, m.end(), _block_end(s, m.end() - 1))
A, B = mm.end() - 1, _block_end(s, mm.end() - 1)
close = s.rfind(EOL, A, B - 1) + len(EOL)
st = [x for x in re.finditer(r'(?m)^(?P<i>\t+)int \w+ = CG__1__state;' + E, s) if A < x.start() < close]
if len(st) != 1:
    raise SystemExit(f'{N}: the state copy x{len(st)} (expected 1)')
st = st[0]
i = st['i']
region = s[st.end():close]
sr = list(re.finditer(r'(?m)^(?P<j>\t+)CG__t__builder\.SetResult\(\);' + E + r'(?P=j)return;' + E, region))
if len(sr) != 1 or 'SetException' in region:
    raise SystemExit(f'{N}: SetResult x{len(sr)} (expected 1) or a SetException already there')
j = sr[0]['j']
SR = f'CG_portSetResult{N}'
region = region[:sr[0].start()] + f'{j}goto {SR}; {TAG}: SetResult runs after the catch{EOL}' + region[sr[0].end():]
body = (f'{i}try {TAG}: the async method\'s outer catch{EOL}{i}{{{EOL}{indent(region)}{i}}}{EOL}'
        f'{i}catch (Exception CG_ex) {TAG}: state -2, <>8__1 cleared, and SetException, as compiled{EOL}{i}{{{EOL}'
        f'{i}\tCG__1__state = -2;{EOL}{i}\tCG__8__1 = null;{EOL}{i}\tCG__t__builder.SetException(CG_ex);{EOL}{i}\treturn;{EOL}{i}}}{EOL}'
        f'{i}{SR}:{EOL}{i}CG__t__builder.SetResult(); {TAG}: outside the try, as compiled{EOL}')
s = s[:st.end()] + body + s[close:]
write(P, s)
print(f'{N}: OnlineServices.BeginAuth (authentication catch in 4 pieces, profile update catch in 4 pieces, outer catch)')
