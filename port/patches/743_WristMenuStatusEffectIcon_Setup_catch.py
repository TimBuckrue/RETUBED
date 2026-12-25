"""WristMenuStatusEffectIcon.Setup: the sprite load runs inside its try / catch (Exception), in the async builder's
catch (see port/REPAIRS.md #743).

The machine code (v200609, <Setup>d__7.MoveNext 0x4d890d4; LSDA through _analysis/tools/lsda.py) covers every call of
the body, from the material instance test (class init 0x4d891a8, op_Equality, Instantiate, the material setter
0x4d89210), the status effect store, GetHandleAsync (0x4d89268), the awaiter calls, GetResult (0x4d892f4), and the
sprite setter (0x4d89324), with their null throws, by one handler at 0x4d893b8: it tests the thrown object against
System.Exception (0x4d893e4), logs the literal concatenated with the exception's ToString through Debug.LogError
(0x4d89478), and goes on to the end of the method (0x4d89328: state -2, SetResult). Calls inside that handler land in
the builder's own catch at 0x4d894d0 (state -2, AsyncVoidMethodBuilder.SetException at 0x4d89534). The recovered C#
had no try at all (its note says the exception handling was not reconstructed): when the sprite failed to load, or the
status effect's definition or the image was missing, the exception left Setup into its caller before the first await
(WristMenuStatusEffects then skipped the rest of its handler) or into the content loader after it, where the Quest
logs one error and finishes quietly. The body from the awaiter local to the sprite store is put in try / catch
(Exception) with the log, and the whole in the builder's catch (Exception) with SetException, as the machine code has
it; the note goes. Found by shape: the one MoveNext of the Setup state machine with the note, from its awaiter local to
the state -2 store before SetResult.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 743
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/WristMenuStatusEffectIcon.cs'
if not os.path.exists(path(P)):
    print(f'{N}: WristMenuStatusEffectIcon not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
eol = '\r\n' if '\r\n' in s else '\n'
st = re.search(r'private struct CG_Setup_d__\d+ : IAsyncStateMachine\s*\{', s)
if not st:
    raise SystemExit(f'{N}: the Setup state machine not found')
sa, sb = st.end() - 1, _block_end(s, st.end() - 1)
m = list(re.finditer(r'private void MoveNext\(\)\s*\{', s[sa:sb]))
if len(m) != 1:
    raise SystemExit(f'{N}: MoveNext in the Setup state machine x{len(m)} (expected 1)')
a = sa + m[0].end() - 1
b = _block_end(s, a)
note = list(re.finditer(r'(?m)^\t+__Rewind\.Note\("[^"\n]*exception handling not reconstructed[^"\n]*"\);\r?\n', s[a:b]))
if len(note) != 1:
    raise SystemExit(f'{N}: the note in MoveNext x{len(note)} (expected 1)')
aw = list(re.finditer(r'(?m)^(?P<i>\t+)ContentLoadRequestAwaiter<Sprite> \w+;\r?\n', s[a:b]))
end = list(re.finditer(r'(?m)^(?P<i>\t+)CG__1__state = -2;\r?\n(?P=i)CG__t__builder\.SetResult\(\);\r?\n', s[a:b]))
if len(aw) != 1 or len(end) != 1:
    raise SystemExit(f'{N}: the awaiter local x{len(aw)} / the final state and SetResult x{len(end)} (expected 1 each)')
i = aw[0]['i']
bs, be = a + aw[0].start(), a + end[0].start()
body = s[bs:be]
if 'awaiter.GetResult()' not in body.replace(' ', '') and '.GetResult()' not in body:
    raise SystemExit(f'{N}: the body does not hold the GetResult call')
if not re.search(r'\._image\.sprite = ', body):
    raise SystemExit(f'{N}: the body does not end with the sprite store')
ind = []
for ln in body.split(eol):
    ind.append(('\t\t' + ln) if ln.strip() else ln)
body2 = eol.join(ind)
lit = 'Failed to load status effect icon sprite'
new = (f"{i}try {TAG}: the builder's catch (0x4d894d0){eol}"
       f"{i}{{{eol}"
       f"{i}\ttry {TAG}: handler 0x4d893b8 covers the body{eol}"
       f"{i}\t{{{eol}"
       + body2 +
       f"{i}\t}}{eol}"
       f"{i}\tcatch (System.Exception ex) {TAG}: class test against System.Exception (0x4d893e4){eol}"
       f"{i}\t{{{eol}"
       f"{i}\t\tUnityEngine.Debug.LogError(\"{lit}\" + ex); {TAG}: 0x4d89450 String.Concat, 0x4d89478 LogError{eol}"
       f"{i}\t}}{eol}"
       f"{i}}}{eol}"
       f"{i}catch (System.Exception exception) {TAG}{eol}"
       f"{i}{{{eol}"
       f"{i}\tCG__1__state = -2; {TAG}: 0x4d8952c{eol}"
       f"{i}\tCG__t__builder.SetException(exception); {TAG}: 0x4d89534{eol}"
       f"{i}\treturn; {TAG}{eol}"
       f"{i}}}{eol}")
s = s[:bs] + new + s[be:]
s = s[:a + note[0].start()] + s[a + note[0].end():]
write(P, s)
print(f'{N}: WristMenuStatusEffectIcon.Setup runs its body in the try / catch and the builder\'s catch (1 method)')
