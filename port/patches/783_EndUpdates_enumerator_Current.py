"""EndUpdates: the two query enumerators' Current return the resolved chunk's element (see port/REPAIRS.md #783).

The machine code (v200609) of IFE_159654093_0.Enumerator.get_Current (0x4c41148) and IFE_159654093_1.Enumerator.get_Current
(0x4c41168) loads _currentEntityIndex (+0x138), takes the address of _resolvedChunk (+0x128), and tail-calls a copy of
that query's ResolvedChunk.Get (0x4c50aa0 and 0x4c50b6c). The recovered C# left a throwing placeholder in both getters
and a note that the callee was not identified. OnUpdate reads the enumerators' fields directly, so no player saw it;
a caller through the enumerator interface would have thrown. Both getters now return _resolvedChunk.Get with
_currentEntityIndex, as the third query's enumerator in the same file already does. Found by shape: the getter of a
Current property whose body is a note line and a placeholder that names _resolvedChunk and _currentEntityIndex.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 783
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'FootlongAI/Footlong/AI/EndUpdates.cs'
if not os.path.exists(path(P)):
    print(f'{N}: EndUpdates not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
rx = re.compile(r'(?P<i>[ \t]*)__Rewind\.Note\("[^"\n]*"\);[ \t]*\r?\n'
                r'(?P<j>[ \t]*)return __Rewind\.Opaque<[^\n]*?\(&this\._resolvedChunk, conv\.u8\(this\._currentEntityIndex\)[^\n]*\);(?P<eol>\r?\n)')
ms = list(rx.finditer(s))
if len(ms) != 2:
    raise SystemExit(f'{N}: the Current placeholders x{len(ms)} (expected 2)')
for m in reversed(ms):
    s = s[:m.start()] + f"{m['j']}return _resolvedChunk.Get(_currentEntityIndex); {TAG}: the resolved chunk's element{m['eol']}" + s[m.end():]
write(P, s)
print(f'{N}: EndUpdates enumerators: {len(ms)} Current getters return the resolved chunk element')
