"""StartupLoadingScreen.LoadingSequence: the catch around the whole sequence is back (see port/REPAIRS.md #721).

The machine code (v200609, <LoadingSequence>d__8.MoveNext 0x4d2e090) covers every call of the body, from the first
WaitForSecondsAsync on (landing pads 0x4d2e344..0x4d2e358 and 0x4d2eaf0..0x4d2ebd8), with a handler at 0x4d2ebe0 that
tests for System.Exception (0x4d2ec08, the same class the builder's own catch at 0x4d2ed1c tests), builds the text from
the literal 'Loading screen failed: ' and the exception's ToString (virtual slot 3, skipped for null, 0x4d2ec44),
logs it with Debug.Log (0x4d2ec9c), and completes the method normally (0x4d2eca4 -> state -2, SetResult). Repair 074
re-lifted the method without that handler, so an exception anywhere in the boot sequence (content load, a bad initial
scene reference, the scene transition) escaped the async void method to Unity's synchronization context as an
unhandled error instead of one info line in the log. The body is wrapped in try with catch (Exception) and that
Debug.Log. Found by shape: the body of the async void LoadingSequence().
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 721
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/StartupLoadingScreen.cs'
if not os.path.exists(path(P)):
    print(f'{N}: StartupLoadingScreen not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
eol = '\r\n' if '\r\n' in s else '\n'
ms = list(re.finditer(r'(?m)^(?P<i>\t+)private async void LoadingSequence\(\)\r?\n(?P=i)\{', s))
if len(ms) != 1:
    raise SystemExit(f'{N}: async void LoadingSequence() x{len(ms)} (expected 1)')
m = ms[0]
i = m['i']
open_ = m.end() - 1
close = _block_end(s, open_) - 1
body = s[open_ + 1:close]
if re.search(r'\bcatch\s*\(', body) or 'await ' not in body or body.count('\n') > 40:
    raise SystemExit(f'{N}: the body of LoadingSequence does not have the expected shape')
lines = body.split('\n')
# lines[0] is the rest of the '{' line (empty), the last element is the indentation before the closing '}'
if lines[0].strip() or lines[-1].strip():
    raise SystemExit(f'{N}: unexpected text next to the braces of LoadingSequence')
inner = [('\t' + l) if l.strip() else l for l in lines[1:-1]]
ii = i + '\t'
new_body = (eol + f'{ii}try {TAG}: the handler at 0x4d2ebe0 covers the whole sequence' + eol + f'{ii}{{' + '\n'
            + '\n'.join(inner) + '\n'
            + f'{ii}}}' + eol
            + f'{ii}catch (Exception ex) {TAG}' + eol
            + f'{ii}{{' + eol
            + f'{ii}\tDebug.Log("Loading screen failed: " + ex); {TAG}: logged, then the method completes' + eol
            + f'{ii}}}' + eol + i)
s = s[:open_ + 1] + new_body + s[close:]
write(P, s)
print(f'{N}: StartupLoadingScreen.LoadingSequence catches and logs a failed boot (1 handler)')
