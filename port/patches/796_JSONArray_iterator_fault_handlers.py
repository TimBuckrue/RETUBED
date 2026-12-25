"""JSONArray's two iterators run Dispose before the rethrow when their body throws (see port/REPAIRS.md #796).

The machine code (v200609) of <GetEnumerator>d__14::MoveNext (0x86f0528) and <get_Childs>d__13::MoveNext (0x86f0780)
sends every landing pad of the body to one catch-all (0x86f0678 / 0x86f08d0). It takes the managed exception, calls
the iterator's fault block (0x43d0860 / 0x43d0880: loads this from the frame, tests <>1__state against 1 and -3, and
tail-calls <>m__Finally1, which is the iterator's IDisposable.Dispose inlined) and rethrows the same exception
(0x48acf34). Rewind kept the fault block as a native effect placeholder (Rewind 0x43C4FC8 / 0x43C4FE8), which throws
NotSupportedException at run time: when the list changed during a foreach over a JSONArray (or m_List was null), the
caller got NotSupportedException in place of the real exception, and the wrapped list enumerator was not disposed.
The placeholder becomes the Dispose call, and each method's leftover note line goes (no placeholder is left in
either method). Found by shape: the one effect line naming each Rewind address, followed by the rethrow, and the one
note line naming the same address before it.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 796
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'I2.Runtime/I2/Loc/SimpleJSON/JSONArray.cs'
SITES = [('43C4FC8', '43d0860', 'GetEnumerator'), ('43C4FE8', '43d0880', 'Childs')]
if not os.path.exists(path(P)):
    print(f'{N}: JSONArray not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
lines = s.split('\n')
for old, new, what in SITES:
    k = [n for n, l in enumerate(lines) if l.lstrip('\t').startswith(f'__Rewind.Effect("__native_0x{old}(__frame(),')]
    if len(k) != 1:
        raise SystemExit(f'{N}: the effect 0x{old} x{len(k)} (expected 1)')
    k = k[0]
    if not re.fullmatch(r'\t*throw \w+;\r?', lines[k + 1]):
        raise SystemExit(f'{N}: the effect 0x{old} is not followed by the rethrow')
    ind = lines[k][:len(lines[k]) - len(lines[k].lstrip('\t'))]
    eol = '\r' if lines[k].endswith('\r') else ''
    lines[k] = f'{ind}((System.IDisposable)this).Dispose(); {TAG}: fault handler 0x{new} (Rewind 0x{old}) disposes the {what} iterator before the rethrow{eol}'
    notes = [n for n, l in enumerate(lines) if l.lstrip('\t').startswith('__Rewind.Note(') and f'native function 0x{old}' in l]
    if len(notes) != 1 or not 0 < k - notes[0] < 120:
        raise SystemExit(f'{N}: the note of 0x{old} x{len(notes)} (expected 1, in the same method)')
    del lines[notes[0]]
write(P, '\n'.join(lines))
print(f'{N}: JSONArray {len(SITES)} iterator fault handler(s) run Dispose before the rethrow')
