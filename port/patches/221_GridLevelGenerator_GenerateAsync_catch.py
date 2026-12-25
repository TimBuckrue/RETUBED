"""GridLevelGenerator.GenerateAsync: the outer catch of the async lowering (see port/REPAIRS.md #221). RUNTIME. After 103.

<GenerateAsync>d__63.MoveNext (0x4F87078) - Rewind: "exception handling not reconstructed: the landing pads of one try
region set up registers differently". The outer landing pad (-> 0x4F88A3C) catches System.Exception, sets state -2,
nulls <random>5__2 (+0x28), <clock_all>5__3 (+0x30), <clock_step>5__4 (+0x38), <holeCutters>5__5 (+0x40) and
<probes>5__6 (+0x48) - the fields the SetResult path nulls - and calls the builder's SetException (bl 0x4BEFAE0 at
0x4F88AF0). Without it an exception that reached GenerateAsync after its first suspension (a faulted PostGenerateLevel,
a room load, a modifier) escaped MoveNext into Unity's continuation runner: GenerateSafe (#103) never saw it, Generate
never finished and PROcclusion.skipAutoUpdates stayed true. Seen in the player: boot_w1_stilts.log line 15846, the
ArgumentNullException from SosigDamageRenderer.InitSkin (#222) thrown through Stilts.PostGenerateLevel ->
Awaitable.PropagateExceptionAndRelease -> GenerateAsync -> RaiseManagedCompletion. With the catch the exception
completes the Awaitable, GenerateSafe logs it (Debug.LogException) and Generate resets skipAutoUpdates, as compiled. The
level still does not finish (status stays at the failed step) - the same as the Quest build after such an exception.
The three inner catch blocks around the layout creation (0x4F87BB8), the layout modifiers (0x4F88908), and
PreBakeHallLighting (0x4F89038), which log before the rethrow reaches this catch, are put back by #683 (found by the
machine code comparison sweep, 2026-12-25).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = os.path.join('Footlong', 'Footlong', 'PCG', 'GridLevelGenerator.cs')
if not os.path.exists(path(P.replace(_resolve(P, os.sep), '/'))):
    print('221: GridLevelGenerator not in the tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #221)'
if _resolve(s, TAG) in s:
    print('221: already applied'); sys.exit(0)
d = s.find(_resolve(s, _anchor('A1:1182:1:2:58:d51cc8645c113d6f:d51cc8645c113d6fa6d7befa:33b09a7fbe14bcf25f8f0c64')))  # anchor: 1 line(s) of GridLevelGenerator.cs, CG_GenerateAsync_d__63
if d < 0: raise SystemExit('221: state machine not found')
end_sm = _block_end(s, s.index('{', d))
mn = s.find('private void MoveNext()', d)
sw = s.find('\t\t\t\tswitch (num)\n', mn)
if mn < 0 or sw < 0 or sw > end_sm: raise SystemExit('221: switch not found')
sw_end = _block_end(s, s.index('{', sw))
if not s.startswith('\n\t\t\t\tstatic ref readonly T ILSpyHelper_AsRefReadOnly<T>', sw_end): raise SystemExit('221: switch end not where expected')
body = s[sw:sw_end]
body = '\n'.join(('\t' + l) if l.strip() else l for l in body.split('\n'))
s = s[:sw] + f'''				try {TAG}: Roslyn's outer catch (landing pad -> 0x4F88A3C)
				{{
{body}
				}}
				catch (Exception CG_ex)
				{{
					CG__1__state = -2;
					CG_random_5__2 = null;
					CG_clock_all_5__3 = null;
					CG_clock_step_5__4 = null;
					CG_holeCutters_5__5 = null;
					CG_probes_5__6 = null;
					CG__t__builder.SetException(CG_ex);
					return;
				}}''' + s[sw_end:]
write(P, s)
print('221: GridLevelGenerator.GenerateAsync (outer catch)')
