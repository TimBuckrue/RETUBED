"""EventTracker.IsEventValid: the sosig filter as v200609 runs it (see port/REPAIRS.md #600).

The machine code (v200609, IsEventValid 0x4d0c028) finds the sosig in the event's data, then makes the profile
comparison (the virtual Equals at 0x4d0cbd4) or the family comparison (System.Enum.Equals at 0x4d0cf4c) and never reads
either result: both paths go to 0x4d0cf58, where the filter is invalid when a sosig was found and the preposition is 7
(IsNot); with no sosig the other path makes it invalid when the preposition is 6 (Is). The C# here is repair #069's
rebuild from older builds (v200584), which branched on the comparison: a found sosig that did not match was treated as
no sosig (invalid for Is, valid for IsNot), the opposite of v200609 for every sosig that does not match. The rebuilt
comparison and its branch become the jump the machine code makes (the comparison has no effect, so it is not made).
Found by the rebuild's own comment (ours, repair #069) and the comparison's shape after it.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 600
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/EventTracker.cs'
if not os.path.exists(path(P)):
    print(f'{N}: EventTracker not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
rx = re.compile(r'(?m)^(?P<i>\t+)// REBUILT \(port/REPAIRS\.md #069, v200584\): the comparison\'s result and its branch were lost[^\n]*\n'
                r'(?:(?P=i)//[^\n]*\n)*'
                r'(?P=i)bool (?P<v>\w+) = \([^\n]*\.Equals\([^\n]*;\r?\n'
                r'(?P=i)if \(!(?P=v)\)\r?\n(?P=i)\{\r?\n(?P=i)\tgoto (?P<no>IL_\w+);\r?\n(?P=i)\}\r?\n'
                r'(?P=i)goto (?P<yes>IL_\w+);(?P<eol>\r?\n)')
ms = list(rx.finditer(s))
if len(ms) != 1:
    raise SystemExit(f'{N}: repair #069\'s sosig comparison x{len(ms)} (expected 1)')
x = ms[0]
new = (f"{x['i']}{TAG}: v200609 makes the profile or family comparison and ignores its result: a found sosig goes on to\n"
       f"{x['i']}// the IsNot test (0x4d0cf58), whether it matches or not\n"
       f"{x['i']}goto {x['yes']}; {TAG}{x['eol']}")
if x['eol'] == '\r\n':
    new = new.replace('\n', '\r\n').replace('\r\r\n', '\r\n')
s = s[:x.start()] + new + s[x.end():]
write(P, s)
print(f'{N}: EventTracker.IsEventValid - a found sosig goes on to the IsNot test, as in v200609')
