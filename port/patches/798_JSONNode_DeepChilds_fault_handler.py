"""JSONNode's DeepChilds iterator runs Dispose before the rethrow when its body throws (see port/REPAIRS.md #798).

The machine code (v200609) of <get_DeepChilds>d__19::MoveNext (0x86ef304) sends every landing pad of the body to one
catch-all (0x86ef708). It takes the managed exception (a null one returns false, 0x86ef720), calls the fault block
0x43d0854 (loads this from the frame and tail-calls the iterator's IDisposable.Dispose, 0x86ef258, which runs
<>m__Finally2 and <>m__Finally1 and disposes both wrapped child enumerators) and rethrows the same exception
(0x48acf34). Rewind kept the fault block as a native effect placeholder (Rewind 0x43C4FBC), which throws
NotSupportedException at run time: when a child's enumeration threw during DeepChilds (a child list changed during
the foreach, a null child), the caller got NotSupportedException in place of the real exception, and neither wrapped
enumerator was disposed. The placeholder becomes the Dispose call, and the method's leftover note line goes (no
placeholder is left in it). Found by shape: the one effect line naming the Rewind address, followed by the rethrow,
and the one note line naming the same address before it.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 798
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'I2.Runtime/I2/Loc/SimpleJSON/JSONNode.cs'
OLD, NEW = '43C4FBC', '43d0854'
if not os.path.exists(path(P)):
    print(f'{N}: JSONNode not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
lines = s.split('\n')
k = [n for n, l in enumerate(lines) if l.lstrip('\t').startswith(f'__Rewind.Effect("__native_0x{OLD}(__frame(),')]
if len(k) != 1:
    raise SystemExit(f'{N}: the effect 0x{OLD} x{len(k)} (expected 1)')
k = k[0]
if not re.fullmatch(r'\t*throw( \w+)?;\r?', lines[k + 1]):
    raise SystemExit(f'{N}: the effect 0x{OLD} is not followed by the rethrow')
ind = lines[k][:len(lines[k]) - len(lines[k].lstrip('\t'))]
eol = '\r' if lines[k].endswith('\r') else ''
lines[k] = f'{ind}((System.IDisposable)this).Dispose(); {TAG}: fault handler 0x{NEW} (Rewind 0x{OLD}) disposes the DeepChilds iterator before the rethrow{eol}'
notes = [n for n, l in enumerate(lines) if l.lstrip('\t').startswith('__Rewind.Note(') and f'native function 0x{OLD}' in l]
if len(notes) != 1 or not 0 < k - notes[0] < 120:
    raise SystemExit(f'{N}: the note of 0x{OLD} x{len(notes)} (expected 1, in the same method)')
del lines[notes[0]]
write(P, '\n'.join(lines))
print(f'{N}: JSONNode DeepChilds fault handler runs Dispose before the rethrow (1 site, 1 note removed)')
