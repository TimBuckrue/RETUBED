"""SL_Manager.SetupStepButtons: the step button's component is fetched as SL_StepButton (see port/REPAIRS.md #610).

The machine code (v200609, SetupStepButtons 0x4d4d6c0) calls GameObject.GetComponent<T> (0x4d4d9a8) on the new button
and stores the result straight into the List<SL_StepButton> (0x4d4d9ec, no cast) before calling SetupButton on it: T is
SL_StepButton. The recovered C# asks for GetComponent<object>(), which Unity refuses (object is not a component), so
every lesson with steps stopped at its first step button. The type argument becomes SL_StepButton; found by shape (the
one GetComponent<object>() on an instantiated object in SetupStepButtons).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 610
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/SL_Manager.cs'
if not os.path.exists(path(P)):
    print(f'{N}: SL_Manager not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'(?:private|public|internal) void SetupStepButtons\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: SetupStepButtons() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<head>\t+object \w+ = UnityEngine\.Object\.Instantiate\([^;\n]*\)\.GetComponent<)object(?P<tail>>\(\);)(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: GetComponent<object>() on the new step button x{len(ms)} (expected 1)')
x = ms[0]
s = s[:x.start()] + f"{x['head']}SL_StepButton{x['tail']} {TAG}: GetComponent<SL_StepButton>{x['eol']}" + s[x.end():]
write(P, s)
print(f'{N}: SL_Manager.SetupStepButtons asks for SL_StepButton')
