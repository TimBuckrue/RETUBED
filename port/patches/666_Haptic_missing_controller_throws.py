"""Haptic: a missing controller or clip player throws on the Quest paths, as in the machine code (see port/REPAIRS.md #666).

The machine code (v200609):
- PlayHaptic(float, float, Handedness) 0x4d154ec gets the controller through the Input System (0x4d15668), builds the
  impulse command (0x4d15684), and then null-checks the device with a branch to the NullReferenceException thrower
  (0x4d15698 cbz -> 0x4d156ec, after the stack canary compare). There is no path that skips the command. The kept
  Quest branch of #069's rewrite had a null test around the command, so a missing controller was skipped silently
  where the Quest throws to the caller. The test is removed: the command call on a missing device throws. The PC
  branch (#069, #351: OpenXR impulses) is not touched.
- StopHaptics 0x4d156f4 is a bare call of the clip player's Stop with an implicit null check (0x4d156f8 cbz ->
  0x4d15708, the thrower). The C# returned silently when the player was null. The player is null by design only on
  PC without Meta's haptics runtime (#192, with #571's PortStop before it), so the guard is kept for that state
  alone; with the runtime (the Quest path) a missing player throws as on Quest.

Found by shape: inside PlayHaptic(float, float, Handedness), the null test of the Input System device that wraps the
command; inside StopHaptics, the null test of the player field before its Stop call.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
sys.path.append(os.path.join(os.getcwd(), 'port', 'patches'))
from _lib import read, write, path, _block_end

N = 666
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/Haptic.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Haptic not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
nl = '\r\n' if '\r\n' in s else '\n'

# 1. PlayHaptic(float, float, Handedness): the Quest branch's device null test
m = re.search(r'public void PlayHaptic\(float \w+, float \w+, Player\.Handedness \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: PlayHaptic(float, float, Handedness) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
rx = re.compile(r'(?m)^(?P<i>\t+)if \((?P<d>\w+) != null\)\r?\n(?P=i)\{\r?\n'
                r'(?P<c>(?P=i)\t(?P<cmd>SendHapticImpulseCommand \w+ = SendHapticImpulseCommand\.Create\([^;\n]+\);))\r?\n'
                r'(?P=i)\t(?P<ex>(?P=d)\.ExecuteCommand\(ref \w+\);)\r?\n(?P=i)\}\r?\n')
ms = list(rx.finditer(body))
if len(ms) != 1:
    raise SystemExit(f'{N}: the device null test around the impulse command x{len(ms)} (expected 1)')
g = ms[0]
if not re.search(r'XRController ' + re.escape(g['d']) + r' = InputSystem\.GetDevice<XRController>\(', body[:g.start()]):
    raise SystemExit(f'{N}: the device is not the Input System controller')
i = g['i']
new = (f"{i}{g['cmd']} {TAG}: built before the device is used, as on Quest{nl}"
       f"{i}{g['ex']} {TAG}: no null test, a missing controller throws as on Quest (0x4d15698){nl}")
body = body[:g.start()] + new + body[g.end():]
s = s[:a] + body + s[b:]

# 2. StopHaptics: the null guard only for #192's state
m = re.search(r'public void StopHaptics\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: StopHaptics() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
rx = re.compile(r'(?m)^(?P<i>\t+)if \((?P<f>player) == null\)(?P<eol>\r?\n)(?=(?P=i)\{\r?\n(?P=i)\treturn;\r?\n(?P=i)\}\r?\n(?P=i)(?P=f)\.Stop\(\);)')
ms = list(rx.finditer(body))
if len(ms) != 1:
    raise SystemExit(f'{N}: the player null guard before Stop x{len(ms)} (expected 1)')
g = ms[0]
body = (body[:g.start()] + f"{g['i']}if ({g['f']} == null && !UseMetaRuntime) {TAG}: only without Meta's runtime (#192); "
        f"otherwise a missing player throws as on Quest (0x4d156f8){g['eol']}" + body[g.end():])
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: Haptic: the Quest impulse branch has no device null test (1), StopHaptics guards only #192\'s state (1)')
