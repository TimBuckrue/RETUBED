"""GoogleTranslation.GetQueryResult: the results test is a length sign test, not a placeholder (see port/REPAIRS.md #788).

The machine code (v200609, GetQueryResult 0x86bf020) loads the query's Results (0x86bf0b0), returns null when it is
null (0x86bf0b4), and otherwise tests bit 7 of the top byte of the array length (0x86bf0b8 ldrb [+0x1b], 0x86bf0bc
tbnz): it returns null only for a negative length, which never happens, and goes on to the language lookup. The
recovered C# called a throwing placeholder there, so every lookup of a query with results threw (ForceTranslate and
the real-time translation example). The test is now that the length is not negative, and the method's note line is
removed. Found by shape: the one placeholder in GetQueryResult masked with 0x80 after the null test of the results.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 788
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'I2.Runtime/I2/Loc/GoogleTranslation.cs'
if not os.path.exists(path(P)):
    print(f'{N}: GoogleTranslation not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public static string GetQueryResult\(string \w+, string \w+, Dictionary<string, TranslationQuery> \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: GetQueryResult not found')
b0 = m.end() - 1
b1 = _block_end(s, b0)
body = s[b0:b1]
ts = list(re.finditer(r'if \((?P<r>\w+) != null && \(__Rewind\.Opaque<int>\("__undefined\(\)"\) & 0x80\) == 0\)(?P<eol>\r?\n)', body))
if len(ts) != 1:
    raise SystemExit(f'{N}: the results test x{len(ts)} (expected 1)')
t = ts[0]
body = body[:t.start()] + f"if ({t['r']} != null && {t['r']}.Length >= 0) {TAG}: a sign test of the length{t['eol']}" + body[t.end():]
if '__Rewind.Opaque' in body:
    raise SystemExit(f'{N}: another placeholder is left in GetQueryResult')
notes = list(re.finditer(r'(?m)^[ \t]*__Rewind\.Note\("[^"\n]*"\);[ \t]*\r?\n', body))
if len(notes) != 1:
    raise SystemExit(f'{N}: the note line x{len(notes)} (expected 1)')
body = body[:notes[0].start()] + body[notes[0].end():]
s = s[:b0] + body + s[b1:]
write(P, s)
print(f'{N}: GoogleTranslation.GetQueryResult: 1 placeholder test replaced, note removed')
