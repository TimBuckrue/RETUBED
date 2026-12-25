"""JSONClass's two iterators run Dispose before the rethrow when their body throws (see port/REPAIRS.md #797).

The machine code (v200609) of <GetEnumerator>d__15::MoveNext (0x86f1d0c) and <get_Childs>d__14::MoveNext (0x86f1fd4)
sends every landing pad of the body to one catch-all (0x86f1e98 / 0x86f2138). It takes the managed exception, calls
the iterator's fault block (0x43d08e8 / 0x43d0908: loads this from the frame, tests <>1__state against 1 and -3, and
tail-calls <>m__Finally1, which is the iterator's IDisposable.Dispose inlined) and rethrows the same exception
(0x48acf34). Rewind kept the fault block as a native effect placeholder (Rewind 0x43C5050 / 0x43C5070), which throws
NotSupportedException at run time: when the dictionary changed during a foreach over a JSONClass (or m_Dict was null), the
caller got NotSupportedException in place of the real exception, and the wrapped dictionary enumerator was not disposed.
The placeholder becomes the Dispose call, and each method's leftover note line goes (no placeholder is left in
either method). Found by shape: the one effect line naming each Rewind address, followed by the rethrow, and the one
note line naming the same address before it.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 797
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'I2.Runtime/I2/Loc/SimpleJSON/JSONClass.cs'
SITES = [('43C5050', '43d08e8', 'GetEnumerator'), ('43C5070', '43d0908', 'Childs')]
if not os.path.exists(path(P)):
    print(f'{N}: JSONClass not in this tree - nothing to do'); sys.exit(0)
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
print(f'{N}: JSONClass {len(SITES)} iterator fault handler(s) run Dispose before the rethrow')
