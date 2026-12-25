"""SL_StepButton.LoadStep: the call on the parent lesson is back (see port/REPAIRS.md #769).

The machine code (v200609, LoadStep 0x4d4ed7c) loads parentLesson (+0x60), sends a null reference to the
NullReferenceException thrower (0x4d4ed80), and otherwise returns: what is left of an instance call on the parent
lesson to an empty method that was inlined away. SL_Lesson.LoadSceneStep(int) (0x4d457ac) is such a method, a bare
return, and matches the button's name and its step index; the other empty non-virtual methods of SL_Lesson would
compile to the same code, and all of them do nothing. The recovered C# body was empty, so a step button with no
parent lesson did nothing on PC where the Quest threw (a logged exception from the button's click event). The body
becomes the call on parentLesson with the button's step index. Found by shape: the empty LoadStep body.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 769
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/SL_StepButton.cs'
if not os.path.exists(path(P)):
    print(f'{N}: SL_StepButton not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
rx = re.compile(r'(?m)^(?P<i>\t+)public void LoadStep\(\)(?P<eol>\r?\n)(?P=i)\{\r?\n(?P=i)\}')
hs = list(rx.finditer(s))
if len(hs) != 1:
    raise SystemExit(f'{N}: the empty LoadStep x{len(hs)} (expected 1)')
if not re.search(r'public SL_Lesson parentLesson;', s) or not re.search(r'public int stepIndex;', s):
    raise SystemExit(f'{N}: parentLesson or stepIndex field not found')
h = hs[0]
i, eol = h['i'], h['eol']
s = (s[:h.start()] + f'{i}public void LoadStep(){eol}{i}{{{eol}'
     + f'{i}\tparentLesson.LoadSceneStep(stepIndex); {TAG}: the call on the parent lesson (its null check){eol}{i}}}'
     + s[h.end():])
write(P, s)
print(f'{N}: SL_StepButton.LoadStep calls the parent lesson (1 method)')
