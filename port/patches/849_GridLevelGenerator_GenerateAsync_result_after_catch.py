"""GridLevelGenerator.GenerateAsync: the final state, the field clears, and SetResult run after the outer catch (see
port/REPAIRS.md #849).

The call-site table of the state machine's MoveNext (v200609, 0x4fa1b0c) covers the last statement of the body (the
"Done" status text, its write barrier at 0x4fa6cc8 still goes to the outer handler through 0x4fa6d78) but not the
range [0x4fa6cd0, 0x4fa6d38): the state -2 store (0x4fa6cdc), the five hoisted-local clears (0x4fa6ce0..0x4fa6d18),
and SetResult (0x4fa6d30) have no landing pad. That is Roslyn's layout: they come after the try / catch. #221 put
Roslyn's outer catch back around the whole body and left them inside it, so an exception from SetResult (a
continuation run inline) was caught and turned into SetException on a completed builder. The last path now jumps out of
the try to these statements, placed after the outer catch, as #683 does for the other state machines of this file.
Found by shape (machine code comparison sweep, third pass).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 849
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/PCG/GridLevelGenerator.cs'
if not os.path.exists(path(P)):
    print(f'{N}: GridLevelGenerator not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
LABEL = f'CG_portSetResult{N}'
t = list(re.finditer(r'(?m)^(?P<i>\t+)try // REPAIRED \(port/REPAIRS\.md #221\): Roslyn\'s outer catch[^\n]*\n', s))
if len(t) != 1:
    raise SystemExit(f'{N}: #221\'s outer try x{len(t)} (expected 1)')
t = t[0]
ob = s.index('{', t.end())
tb = _block_end(s, ob)
c = re.compile(r'\s*catch \(Exception (?P<e>\w+)\)\s*\{').match(s, tb)
if not c:
    raise SystemExit(f'{N}: the outer catch does not follow the try')
cb = _block_end(s, c.end() - 1)
tail = list(re.finditer(r'(?m)^(?P<i>\t+)\w+\.statusText = "Done";\r?\n(?P<blk>(?P=i)CG__1__state = -2;\r?\n'
                        r'(?:(?P=i)CG_\w+_5__\d+ = null;\r?\n){5}(?P=i)CG__t__builder\.SetResult\(\);\r?\n)(?P=i)break;(?P<e>\r?\n)', s[ob:tb]))
if len(tail) != 1:
    raise SystemExit(f'{N}: the final block inside the try x{len(tail)} (expected 1)')
x = tail[0]
blk = x['blk']
ci = re.match(r'[ \t]*', s[s.rfind('\n', 0, t.start()) + 1:]).group(0)
moved = ''.join(f"{ci}{ln.strip()} {TAG}: after the outer catch, as compiled{x['e']}" for ln in blk.splitlines())
# other paths reach the end of the try (the compiler sees it as reachable): they return as before, without SetResult
after = f"{x['e']}{ci}return; {TAG}: every other path that leaves the try ends here, as before{x['e']}{ci}{LABEL}:{x['e']}" + moved.rstrip('\r\n')
s = s[:cb] + after + s[cb:]
st, en = ob + x.start('blk'), ob + x.end()
s = s[:st] + f"{x['i']}goto {LABEL}; {TAG}: state -2, the clears, and SetResult run after the catch{x['e']}" + s[en:]
write(P, s)
print(f'{N}: GridLevelGenerator.GenerateAsync sets its result after the outer catch')
