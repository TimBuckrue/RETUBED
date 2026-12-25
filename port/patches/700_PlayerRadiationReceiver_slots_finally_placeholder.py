"""PlayerRadiationReceiver.UpdateRadiationIntensity: the wearable slot loop's finally without a placeholder (see port/REPAIRS.md #700).

The machine code (v200609, <UpdateRadiationIntensity>d__17.MoveNext 0x4d84054) disposes the wearable slot
enumerator in the foreach's finally only when it is not null (0x4d844cc, `cbz` skips IDisposable.Dispose) and does
nothing else on that path; then it rethrows a kept exception (0x4d84534) or stores the intensity (0x4d84544). The
recovered C# had an else branch with an unrecovered frame placeholder, which throws at run time. The else branch and
the method's not-recovered note go. Only a null enumerator from AllSlots reached it, which the iterator never returns.

Found by shape: inside the UpdateRadiationIntensity state machine's MoveNext, the one `if (x != null) x.Dispose();`
whose else branch assigns a __Rewind.Opaque value.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 700
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/PlayerRadiationReceiver.cs'
if not os.path.exists(path(P)):
    print(f'{N}: PlayerRadiationReceiver not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private sealed class CG_UpdateRadiationIntensity_d__\d+ : [^{;]*\{', s)
if not m:
    raise SystemExit(f'{N}: the UpdateRadiationIntensity iterator not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
mv = re.compile(r'private bool MoveNext\(\)\s*\{').search(s, a, b)
if not mv:
    raise SystemExit(f'{N}: MoveNext not found in the iterator')
ma, mb = mv.end() - 1, _block_end(s, mv.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)if \((?P<e>\w+) != null\)\r?\n(?P=i)\{\r?\n(?P=i)\t(?P=e)\.Dispose\(\);\r?\n(?P=i)\}(?P<eol>\r?\n)'
                r'(?P=i)else\r?\n(?P=i)\{\r?\n(?P=i)\t\w+ = __Rewind\.Opaque<\w+>\([^\n]*\);\r?\n(?P=i)\}\r?\n')
ms = list(rx.finditer(s, ma, mb))
if len(ms) != 1:
    raise SystemExit(f'{N}: the Dispose with a placeholder else x{len(ms)} (expected 1)')
g = ms[0]
i, eol, e = g['i'], g['eol'], g['e']
new = f'{i}if ({e} != null){eol}{i}{{{eol}{i}\t{e}.Dispose();{eol}{i}}} {TAG}: no else, a null enumerator only skips Dispose{eol}'
s = s[:g.start()] + new + s[g.end():]
# the method's not-recovered note named only that placeholder
ma2, mb2 = mv.end() - 1, _block_end(s, mv.end() - 1)
if '__Rewind.Opaque' in s[ma2:mb2]:
    raise SystemExit(f'{N}: another placeholder is left in MoveNext')
nt = list(re.finditer(r'(?m)^\t+__Rewind\.Note\("1 part\(s\) of this method were not recovered: [^\n]*"\);\r?\n', s[ma2:mb2]))
if len(nt) != 1:
    raise SystemExit(f'{N}: the not-recovered note x{len(nt)} (expected 1)')
s = s[:ma2 + nt[0].start()] + s[ma2 + nt[0].end():]
write(P, s)
print(f'{N}: PlayerRadiationReceiver.UpdateRadiationIntensity: placeholder else and its note removed')
