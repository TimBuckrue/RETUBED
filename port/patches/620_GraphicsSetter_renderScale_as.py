"""GraphicsSetter.delayedSetting: the render pipeline asset is taken with 'as', not a cast (see port/REPAIRS.md #620).

The machine code (v200609, <delayedSetting>d__7.MoveNext 0x49a1910) gets the current render pipeline (0x49a1aa8),
tests it inline against the URP asset's class (0x49a1ab0..0x49a1ae0), and sends a failed test to the same
NullReferenceException thrower as a null pipeline (0x49a1d28) before set_renderScale (0x49a1aec): that is an 'as'
whose null result is then dereferenced. The recovered C# casts, so a pipeline asset of another type threw
InvalidCastException instead of NullReferenceException. The coroutine stops at the same statement either way; only
the logged exception type differed. The cast becomes 'as'. Found by shape: the one renderScale store through a cast
of GraphicsSettings.currentRenderPipeline in the file.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 620
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Assembly-CSharp/GraphicsSetter.cs'
if not os.path.exists(path(P)):
    print(f'{N}: GraphicsSetter not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
rx = re.compile(r'(?m)^(?P<i>\t+)\(\((?P<t>UniversalRenderPipelineAsset)\)GraphicsSettings\.currentRenderPipeline\)\.renderScale = (?P<v>\w+);(?P<eol>\r?\n)')
ms = list(rx.finditer(s))
if len(ms) != 1:
    raise SystemExit(f'{N}: the renderScale store through a cast x{len(ms)} (expected 1)')
x = ms[0]
new = f"{x['i']}(GraphicsSettings.currentRenderPipeline as {x['t']}).renderScale = {x['v']}; {TAG}: 'as', not a cast{x['eol']}"
write(P, s[:x.start()] + new + s[x.end():])
print(f'{N}: GraphicsSetter.delayedSetting takes the pipeline asset with as (1 site)')
