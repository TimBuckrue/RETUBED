"""SL_Lesson.LessonScript: the step's update condition is cast to ICondition, not tested with as (see port/REPAIRS.md #768).

The machine code (v200609, the LessonScript iterator's MoveNext 0x4d459cc) loads the current step's
OnStepUpdateCheckCondition (+0xc8, 0x4d46cb0), tests it against ICondition (0x4d46ccc), and sends a failed test to the
InvalidCastException thrower (0x4d46cd0 to 0x4d48efc, 0x48ad2bc): a cast. The recovered C# used as, so a component
that is not an ICondition gave null and the next call threw a NullReferenceException instead. Both end the lesson
coroutine at the same point; only the exception and its log line differ, and only for a misconfigured step. The as
becomes a cast. Found by shape: the one OnStepUpdateCheckCondition read with as ICondition.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 768
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/SL_Lesson.cs'
if not os.path.exists(path(P)):
    print(f'{N}: SL_Lesson not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
rx = re.compile(r'(?P<pre>ICondition \w+ = )(?P<src>\w+\.OnStepUpdateCheckCondition) as ICondition;(?P<eol>\r?\n)')
hs = list(rx.finditer(s))
if len(hs) != 1:
    raise SystemExit(f'{N}: the condition read with as x{len(hs)} (expected 1)')
h = hs[0]
s = s[:h.start()] + f"{h['pre']}(ICondition){h['src']}; {TAG}: a cast, as the machine code" + h['eol'] + s[h.end():]
write(P, s)
print(f'{N}: LessonScript casts the step\'s update condition to ICondition (1 site)')
