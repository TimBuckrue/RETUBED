"""FacilitySosig.GrindAndReplace: errors are logged and the async method completes (see port/REPAIRS.md #702).

The machine code (v200609, <GrindAndReplace>d__22.MoveNext 0x4f91b8c) covers the whole body, from the null check of
the owner before the ReplaceQueued test (0x4f91c94) through get_Alive, HasBehavior, CreateInstance, AddBehavior, the
frame await, and ReExtrude (0x4f91d2c), with the landing pads that lead to 0x4f91dbc: a catch of System.Exception
(0x4f91de8) that logs Debug.LogError of a fixed message (0x4f91e34) and Debug.LogException of the exception
(0x4f91e40), then completes normally (0x4f91e48 -> state -2, SetResult), skipping the ReplaceQueued reset and
ReExtrude. The handler's own calls are covered by the async builder's catch (0x4f91e90..0x4f91ef4: state -2,
SetException). The recovered C# had neither: an exception (for example a queued spawn with no sosig yet, whose brain
read throws) escaped MoveNext into Facility's repopulate loop on the first step, or out of the frame await's
continuation later, with other log text, and the Awaitable never completed. The body is now inside the two tries,
with the normal end (state -2, SetResult) after them.

Found by shape: inside the GrindAndReplace state machine's MoveNext, the line that takes the owner from
CG__4__this, and the SetResult end block just before the method's closing brace.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 702
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/ProcGen/FacilitySosig.cs'
if not os.path.exists(path(P)):
    print(f'{N}: FacilitySosig not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private struct CG_GrindAndReplace_d__\d+ : IAsyncStateMachine\s*\{', s)
if not m:
    raise SystemExit(f'{N}: the GrindAndReplace state machine not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
mv = re.compile(r'private void MoveNext\(\)\s*\{').search(s, a, b)
if not mv:
    raise SystemExit(f'{N}: MoveNext not found in the state machine')
ma, mb = mv.end() - 1, _block_end(s, mv.end() - 1)
body = s[ma:mb]
if re.search(r'(?m)^\s*try\b', body) or re.search(r'\bcatch\s*\(', body):
    raise SystemExit(f'{N}: MoveNext already has a try or catch')
st = list(re.finditer(r'(?m)^(?P<i>\t+)FacilitySosig \w+ = CG__4__this;(?P<eol>\r?\n)', body))
if len(st) != 1:
    raise SystemExit(f'{N}: the owner line x{len(st)} (expected 1)')
st = st[0]
i, eol = st['i'], st['eol']
en = re.search(r'(?m)^(?P<i>\t+)(?P<l>IL_\w+):\r?\n(?P=i)CG__1__state = -2;\r?\n(?P=i)CG__t__builder\.SetResult\(\);\r?\n(?P<close>\t+\})$', body)
if not en or en['i'] != i:
    raise SystemExit(f'{N}: the SetResult end block is not just before the closing brace')
new = (body[:st.end()]
       + f'{i}try {{ {TAG}: the async builder\'s catch{eol}'
       + f'{i}try {{ {TAG}: the method\'s own catch, around the whole body{eol}'
       + body[st.end():en.start()]
       + f'{i}}} catch (System.Exception ex) {{ Debug.LogError("Error during GrindAndReplace."); Debug.LogException(ex); }} {TAG}: then completes normally{eol}'
       + f'{i}}} catch (System.Exception CG_ex) {{ CG__1__state = -2; CG__t__builder.SetException(CG_ex); return; }} {TAG}: state -2 and SetException{eol}'
       + body[en.start():])
s = s[:ma] + new + s[mb:]
write(P, s)
print(f'{N}: FacilitySosig.GrindAndReplace has its catch and the builder catch')
