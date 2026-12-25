"""SL_Category.UpdateLessonButtons: the sub-category length is read before the header flag is tested (see port/REPAIRS.md #767).

The machine code (v200609, UpdateLessonButtons 0x4d422b8) reads the button's subCategoryID (+0x30) with its null
check (0x4d42b54, 0x4d42b58) and its length (0x4d42b5c) on every path, then reads isSubCategoryHeader (+0x68,
0x4d42b60) and selects false for a header (csel 0x4d42b74) as SetupButton's hasSubCategory. A throwing null check
cannot be moved ahead of a short-circuit test, so the length is evaluated first. The recovered C# tested the header
flag first and skipped the length for header buttons. The value is the same; only a header button with a null
sub-category would differ, and the same iteration already reads that length earlier, so nothing a player sees
changes. The two operands swap. Found by shape: the one SetupButton argument that tests the header flag and then
the sub-category length.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 767
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/SL_Category.cs'
if not os.path.exists(path(P)):
    print(f'{N}: SL_Category not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public (?:unsafe )?void UpdateLessonButtons\(string \w+ = "", string \w+ = ""\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: UpdateLessonButtons not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'!(?P<h>\w+) && 0 < (?P<len>\w+\.subCategoryID\.Length)(?P<rest>[^\n]*?\);)(?P<eol>\r?\n)')
hs = [x for x in rx.finditer(s, a, b) if '.SetupButton(' in s[s.rfind('\n', 0, x.start()):x.start()]]
if len(hs) != 1:
    raise SystemExit(f'{N}: the hasSubCategory argument x{len(hs)} (expected 1)')
h = hs[0]
s = s[:h.start()] + f"0 < {h['len']} && !{h['h']}" + h['rest'] + f' {TAG}: the length first' + h['eol'] + s[h.end():]
write(P, s)
print(f'{N}: UpdateLessonButtons reads the sub-category length before the header flag (1 argument)')
