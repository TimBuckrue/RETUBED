"""ScoreSync.PrimeInternalAsync: a failed prime is logged as a warning, and the builder's own catch is back (see port/REPAIRS.md #780).

The machine code (v200609, <PrimeInternalAsync>d__4.MoveNext 0x4c2ee78) covers the PrimeAsync call (0x4c2ef04), the
awaiter's IsCompleted, AwaitUnsafeOnCompleted, GetResult, and the SyncState tier store with a handler (0x4c2f020) that
tests for System.Exception (0x4c2f038..0x4c2f050), concatenates the "[sync] " literal with the exception's ToString
(null gives an empty part, 0x4c2f070..0x4c2f0b8), logs it with Debug.LogWarning (0x4c2f0e0), and then joins the normal
end: state -2 and SetResult (0x4c2efd0..0x4c2eff0), the tier left as it was. An outer handler (0x4c2f128/0x4c2f13c)
over the inner handler's calls is the async builder's catch: state -2 and SetException (0x4c2f190..0x4c2f1bc). The
recovered C# had neither (its note says the try inside a catch was not reconstructed): a faulted prime escaped
MoveNext with no warning and the task never completed. ScoreSync is only called by MetaPlatform, the Quest platform
layer, so this does not run on PC. The awaiting statements are wrapped in the inner try with the warning catch, that
in the builder's catch, and the note goes. Found by shape inside <PrimeInternalAsync>d__4.MoveNext: the awaiter
declaration through the tier store, then the state -2 and SetResult that end the method.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 780
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong.Platforms.Meta/ScoreSync.cs'
if not os.path.exists(path(P)):
    print(f'{N}: ScoreSync not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
st = re.search(r'private struct CG_PrimeInternalAsync_d__4\b', s)
if not st:
    raise SystemExit(f'{N}: the PrimeInternalAsync state machine not found')
m = re.compile(r'private void MoveNext\(\)\s*\{').search(s, st.end())
if not m:
    raise SystemExit(f'{N}: its MoveNext not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
t = s[a:b]
if '__Rewind.' in re.sub(r'(?m)^\t+__Rewind\.Note\([^\n]*\n', '', t):
    raise SystemExit(f'{N}: the method holds a placeholder')
nt = list(re.finditer(r'(?m)^\t+__Rewind\.Note\("\d+ part\(s\) of this method were not recovered[^\n]*\r?\n', t))
if len(nt) != 1:
    raise SystemExit(f'{N}: the note x{len(nt)} (expected 1)')
A = list(re.finditer(r'(?m)^(?P<i>\t+)TaskAwaiter<SyncTier> \w+;(?P<eol>\r?\n)', t))
Z = list(re.finditer(r'(?m)^(?P<i>\t+)SyncState\.Tier = \w+\.GetResult\(\);\r?\n(?P=i)CG__1__state = -2;\r?\n(?P=i)CG__t__builder\.SetResult\(\);\r?\n', t))
if len(A) != 1 or len(Z) != 1 or A[0]['i'] != Z[0]['i'] or Z[0].start() < A[0].end():
    raise SystemExit(f'{N}: the awaiting statements do not have the expected shape')
i, eol = A[0]['i'], A[0]['eol']
tier_end = t.index('\n', Z[0].start()) + 1
inner = t[A[0].start():tier_end]
tail = t[tier_end:Z[0].end()]
if t[Z[0].end():].strip() != '}':
    raise SystemExit(f'{N}: SetResult does not end the method')


def ind(text, n):
    return ''.join(('\t' * n + ln) if ln.strip() else ln for ln in text.splitlines(True))


ex1, ex2 = f'port{N}Ex', f'port{N}Exception'
new = (f'{i}try {TAG}: the async builder\'s catch{eol}{i}{{{eol}'
       f'{i}\ttry {TAG}: the prime and its tier store{eol}{i}\t{{{eol}'
       + ind(inner, 2)
       + f'{i}\t}}{eol}{i}\tcatch (Exception {ex1}) {TAG}: a failed prime is a warning, the tier stays{eol}{i}\t{{{eol}'
       f'{i}\t\tUnityEngine.Debug.LogWarning("[sync] " + {ex1}); {TAG}{eol}{i}\t}}{eol}'
       f'{i}}}{eol}{i}catch (Exception {ex2}) {TAG}{eol}{i}{{{eol}'
       f'{i}\tCG__1__state = -2; {TAG}{eol}{i}\tCG__t__builder.SetException({ex2}); {TAG}{eol}{i}\treturn; {TAG}{eol}{i}}}{eol}'
       + tail)
t = t[:A[0].start()] + new + t[Z[0].end():]
t = t[:t.index(nt[0].group(0))] + t[t.index(nt[0].group(0)) + len(nt[0].group(0)):]
s = s[:a] + t + s[b:]
write(P, s)
print(f'{N}: ScoreSync.PrimeInternalAsync logs a failed prime and faults the task through the builder (2 try/catch)')
