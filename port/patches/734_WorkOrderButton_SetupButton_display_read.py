"""WorkOrderButton.SetupButton: the display's selected work order is read before the highlight test (see
port/REPAIRS.md #734).

The machine code (v200609, SetupButton 0x4ee0b08) stores workOrder and display, then reloads this.display (0x4ee0bcc)
and null checks it (0x4ee0bd0, the NullReferenceException thrower) on every path, before the objectiveIndex == -1 test
(0x4ee0bd8) and the workOrder null test (0x4ee0be0); only the load of currentSelectedWorkOrder (+0x70) is sunk onto the
path that compares it (0x4ee0be4). A compiler cannot make a conditional throw unconditional, so the original read
display.currentSelectedWorkOrder before the condition. The recovered C# read it last inside the condition, so with a
null display it set up an objective button (or switched the highlight and border) before failing, where the Quest throws
at once. The game always passes a display, so no run differs; the read is moved into a local before the condition.
Found by shape inside SetupButton: the display local and the one condition that compares its currentSelectedWorkOrder.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 734
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/WorkOrderButton.cs'
if not os.path.exists(path(P)):
    print(f'{N}: WorkOrderButton not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public void SetupButton\(WorkOrderDefinition\.WorkOrderData \w+, WorkOrderDisplay \w+, int \w+ = -1\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: SetupButton(...) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
loc = list(re.finditer(r'(?m)^(?P<i>\t+)WorkOrderDisplay (?P<d>\w+) = this\.display;[ \t]*(?P<eol>\r?\n)', s[a:b]))
if len(loc) != 1:
    raise SystemExit(f'{N}: the display local x{len(loc)} (expected 1)')
L = loc[0]
cond = list(re.finditer(r'&& ' + L['d'] + r'\.currentSelectedWorkOrder == ', s[a:b]))
if len(cond) != 1 or cond[0].start() < L.end():
    raise SystemExit(f'{N}: the currentSelectedWorkOrder compare x{len(cond)} (expected 1 after the local)')
var = f'portSelected{N}'
c = cond[0]
ca = a + c.start()
line_end = s.find('\n', ca)
line_end = line_end - 1 if s[line_end - 1] == '\r' else line_end
s = s[:ca] + f'&& {var} == ' + s[a + c.end():line_end] + f' {TAG}: compares the value read before the condition' + s[line_end:]
at = a + L.end()
s = (s[:at] + f"{L['i']}WorkOrderDefinition.WorkOrderData {var} = {L['d']}.currentSelectedWorkOrder; "
     f"{TAG}: display dereferenced on every path (0x4ee0bcc..0x4ee0bd0){L['eol']}" + s[at:])
write(P, s)
print(f'{N}: WorkOrderButton.SetupButton reads the selected work order before the condition (1 site)')
