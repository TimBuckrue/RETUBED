"""LanguageSourceData: Import_CSV reads its cells and returns its result, UnloadLanguage lets exceptions through, and
GetSourcePlayerPrefName converts the owner with as (see port/REPAIRS.md #790).

Machine code, v200609:
- Import_CSV(string, List<string[]>, eSpreadsheetUpdateMode) (0x86d43f8). The language header loop reads the header
  row's cell at the first language column plus the loop index (0x86d480c..0x86d4824, again at 0x86d4854) for the empty
  test, the "$" prefix test, Substring(1), and the coded language name. The translation loop reads the row's cell at
  the first language column plus its index (0x86d4e90..0x86d4ea4, again at 0x86d4ed8) for the empty test and the
  translation ("-" gives string.Empty, "" gives null). The method returns string.Empty after an import (0x86d4fa8) and
  the bad-format literal when the header check fails (0x86d46ec). The recovered C# had throwing placeholders for both
  cells and for the return value, so every spreadsheet import threw. The language count is also read before the term
  count (0x86d4a00 null check of mLanguages before mTerms, the Count load sunk into the branch); the C# read it only
  inside the term loop's guard.
- UnloadLanguage (0x86d7d40). The term loop is a plain foreach: its landing pad (0x86d7ed0) stores the exception,
  disposes the enumerator, and rethrows (0x43d0200), and the Flags |= 4 store (0x86d7f10) runs only when the loop ends
  normally. The recovered C# swallowed an exception in the loop and still flagged the language as unloaded.
- GetSourcePlayerPrefName (0x86d5c88). Both reads of the owner's name test its class inline and branch to the null
  reference thrower on a mismatch (0x86d5d04..0x86d5d24, 0x86d5d88..0x86d5da8), an as conversion; the C# cast.

The patch puts the cell reads, the two return values, the order of the count reads, the try/finally of the term loop,
and the two as conversions back, and removes the two methods' note lines once no placeholder is left. Each site is
found by shape inside its method (signature first): the placeholder address lines and their loads, the statics and
literal-slot placeholders of the return, the list local of mLanguages before mTerms.Count, the enumerator loop with
an empty catch, and the two casts of the owner to UnityEngine.Object.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 790
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'I2.Runtime/I2/Loc/LanguageSourceData.cs'
if not os.path.exists(path(P)):
    print(f'{N}: LanguageSourceData not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
eol = '\r\n' if '\r\n' in s else '\n'
BAD = '"Bad Spreadsheet Format.\\nFirst columns should be \'Key\', \'Type\' and \'Desc\'"'


def one(rx, text, what, flags=0):
    ms = list(re.finditer(rx, text, flags))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {what} x{len(ms)} (expected 1)')
    return ms[0]


def method(sig):
    m = one(sig, s, sig[:60])
    return m.end() - 1, _block_end(s, m.end() - 1)


def sub_n(rx, rep, text, n, what):
    new, k = re.subn(rx, rep, text)
    if k != n:
        raise SystemExit(f'{N}: {what} x{k} (expected {n})')
    return new


def drop_note(body, what):
    if re.search(r'__Rewind\.(?:Opaque|Effect|Reference)\b', body):
        raise SystemExit(f'{N}: a placeholder is left in {what}')
    nt = one(r'(?m)^[ \t]*__Rewind\.Note\("[^"\n]*"\);[ \t]*\r?\n', body, f'{what} note')
    return body[:nt.start()] + body[nt.end():]


counts = {}

# ---- Import_CSV ---------------------------------------------------------------------------------------------------
b0, b1 = method(r'public string Import_CSV\(string \w+, List<string\[\]> \w+, eSpreadsheetUpdateMode \w+ = eSpreadsheetUpdateMode\.Replace\)\s*\{')
body = s[b0:b1]
hdr = one(r'string\[\] (?P<a>\w+) = \w+\[0\];', body, 'header row local')['a']
col = one(r'ulong \w+ = \(uint\)(?P<c>\w+);\r?\n[ \t]*int \w+ = \w+ - (?P=c);', body, 'first language column')['c']
store = one(r'(?P<arr>\w+)\[(?P<i>\w+)\] = (?P<v>\w+);\r?\n[ \t]*long \w+ = (?P=i) \+ 1L;', body, 'language index store')
idx = store['i']
row = one(r'if \((?P<r>\w+)\.Length - \w+ > (?P<j>\w+)\)', body, 'row cell guard')
rowarr, rowidx = row['r'], row['j']
addr = list(re.finditer(r'(?m)^(?P<i>[ \t]*)long \w+ = __Rewind\.Opaque<long>\("__address\([^\n]*\);[ \t]*\r?\n', body))
if len(addr) != 2:
    raise SystemExit(f'{N}: Import_CSV cell address placeholders x{len(addr)} (expected 2)')
unpack = body.find('GoogleLanguages.UnPackCodeFromLanguageName(', addr[0].end())
settr = body.find('.SetTranslation(', addr[1].end())
if unpack < 0 or settr < 0 or not (addr[0].end() < unpack < addr[1].start() < settr):
    raise SystemExit(f'{N}: Import_CSV loop layout differs')
# the translation loop first (later in the text), so the header window's offsets stay valid
cell = f'portRowCell{N}'
w = body[addr[1].start():settr]
w = (f"{addr[1]['i']}string {cell} = {rowarr}[{col} + {rowidx}]; {TAG}: the row's cell at the first language column plus the index{eol}"
     + w[addr[1].end() - addr[1].start():])
w = sub_n(r'string\.IsNullOrEmpty\(__Rewind\.Opaque<string>\("__load8\(\w+\)"\)\)(?P<rest>[^\n]*?)(?=[ \t]*\r?\n)', lambda m: f'string.IsNullOrEmpty({cell})' + m['rest'] + f' {TAG}', w, 1, 'row cell empty test')
lm = one(r'(?m)^[ \t]*long (?P<b>\w+) = __Rewind\.Opaque<long>\("__load8\(\w+\)"\);[ \t]*\r?\n', w, 'row cell load')
w = w[:lm.start()] + w[lm.end():]
tm = one(r'(?m)^(?P<i>[ \t]*)string (?P<t>\w+) = \(\(!\(__Rewind\.Reference<string>\(' + lm['b'] + r'\) == "-"\)\) \? [^\n]*;(?=[ \t]*\r?\n)', w, 'translation')
w = (w[:tm.start()] + f"{tm['i']}string {tm['t']} = ((!({cell} == \"-\")) ? ((!({cell} == \"\")) ? {cell} : null) : string.Empty); {TAG}: from the row's cell"
     + w[tm.end():])
if '__Rewind' in w:
    raise SystemExit(f'{N}: a placeholder is left in the translation loop')
body = body[:addr[1].start()] + w + body[settr:]
counts['row cell'] = 1
# the header loop
cell = f'portHeaderCell{N}'
w = body[addr[0].start():unpack]
w = (f"{addr[0]['i']}string {cell} = {hdr}[{col} + {idx}]; {TAG}: the header cell at the first language column plus the index{eol}"
     + w[addr[0].end() - addr[0].start():])
w = sub_n(r'string\.IsNullOrEmpty\(__Rewind\.Opaque<string>\("__load8\(\w+\)"\)\)(?P<rest>[^\n]*?)(?=[ \t]*\r?\n)', lambda m: f'string.IsNullOrEmpty({cell})' + m['rest'] + f' {TAG}', w, 1, 'header cell empty test')
lm = one(r'(?m)^[ \t]*long (?P<b>\w+) = __Rewind\.Opaque<long>\("__load8\(\w+\)"\);[ \t]*\r?\n', w, 'header cell load')
w = w[:lm.start()] + w[lm.end():]
w = sub_n(r'__Rewind\.Reference<string>\(' + lm['b'] + r'\)(?P<rest>[^\n]*?;)', lambda m: cell + m['rest'] + f' {TAG}', w, 3, 'header cell uses')
if '__Rewind' in w:
    raise SystemExit(f'{N}: a placeholder is left in the header loop')
body = body[:addr[0].start()] + w + body[unpack:]
counts['header cell'] = 1
# the return value
st = one(r'(?m)^(?P<i>[ \t]*)(?P<v>\w+) = __Rewind\.Opaque<long>\("__statics\(\)"\);(?=[ \t]*\r?\n)', body, 'success return placeholder')
v = st['v']
body = body[:st.start()] + f"{st['i']}{v} = string.Empty; {TAG}: an import returns string.Empty" + body[st.end():]
body = sub_n(r'(?m)^(?P<i>[ \t]*)long ' + v + r';(?=[ \t]*\r?\n)', lambda m: f"{m['i']}string {v}; {TAG}: the returned text", body, 1, f'declaration of {v}')
body = sub_n(r'(?m)^(?P<i>[ \t]*)' + v + r' = \d+L;(?=[ \t]*\r?\n)', lambda m: f"{m['i']}{v} = {BAD}; {TAG}: the bad-format text", body, 1, 'bad-format return')
body = sub_n(r'(?m)^(?P<i>[ \t]*)return __Rewind\.Opaque<string>\("__load8\(\w+\)"\);(?=[ \t]*\r?\n)', lambda m: f"{m['i']}return {v}; {TAG}", body, 1, 'return placeholder')
counts['return'] = 1
# mLanguages.Count before mTerms.Count
cm = one(r'(?m)^(?P<i>[ \t]*)List<LanguageData> (?P<l>\w+) = mLanguages;(?P<e>\r?\n)(?P<mid>[ \t]*int (?P<c>\w+) = mTerms\.Count;\r?\n[ \t]*if \((?P=c) >= 1\)\r?\n[ \t]*\{\r?\n)(?P<cnt>[ \t]*int \w+ = (?P=l)\.Count;)[ \t]*\r?\n', body, 'language count read')
body = (body[:cm.start()] + cm.group(0)[:cm.end('e') - cm.start()]
        + f"{cm['i']}{cm['cnt'].strip()} {TAG}: read before the term count{cm['e']}" + cm['mid'] + body[cm.end():])
counts['count order'] = 1
body = drop_note(body, 'Import_CSV')
s = s[:b0] + body + s[b1:]

# ---- UnloadLanguage -----------------------------------------------------------------------------------------------
b0, b1 = method(r'public void UnloadLanguage\(int \w+\)\s*\{')
body = s[b0:b1]
um = one(r'(?P<i>[ \t]*)List<TermData>\.Enumerator (?P<e>\w+) = mTerms\.GetEnumerator\(\);\r?\n'
         r'[ \t]*while \(true\)\r?\n[ \t]*\{\r?\n[ \t]*try\r?\n[ \t]*\{\r?\n'
         r'[ \t]*if \(!(?P=e)\.MoveNext\(\)\)\r?\n[ \t]*\{\r?\n[ \t]*break;\r?\n[ \t]*\}\r?\n'
         r'[ \t]*(?P<stmt>(?P=e)\.Current\.Languages\[\w+\] = null;)\r?\n[ \t]*continue;\r?\n[ \t]*\}\r?\n'
         r'[ \t]*catch \(Exception\)\r?\n[ \t]*\{\r?\n[ \t]*\}\r?\n[ \t]*break;\r?\n[ \t]*\}\r?\n'
         r'[ \t]*(?P=e)\.Dispose\(\);[ \t]*\r?\n', body, 'UnloadLanguage term loop')
i, e = um['i'], um['e']
rep = (f"{i}List<TermData>.Enumerator {e} = mTerms.GetEnumerator();{eol}"
       f"{i}try {TAG}: a foreach, exceptions propagate and leave the language unflagged{eol}{i}{{{eol}"
       f"{i}\twhile ({e}.MoveNext()) {TAG}{eol}{i}\t{{{eol}{i}\t\t{um['stmt']}{eol}{i}\t}}{eol}{i}}}{eol}"
       f"{i}finally {TAG}{eol}{i}{{{eol}{i}\t{e}.Dispose();{eol}{i}}}{eol}")
body = body[:um.start()] + rep + body[um.end():]
body = drop_note(body, 'UnloadLanguage')
s = s[:b0] + body + s[b1:]
counts['unload finally'] = 1

# ---- GetSourcePlayerPrefName --------------------------------------------------------------------------------------
b0, b1 = method(r'private string GetSourcePlayerPrefName\(\)\s*\{')
body = s[b0:b1]
casts = list(re.finditer(r'\(\(UnityEngine\.Object\)(?P<x>\w+)\)\.name(?P<rest>[^\n]*?)(?=[ \t]*\r?\n)', body))
if len(casts) != 2:
    raise SystemExit(f'{N}: owner casts x{len(casts)} (expected 2)')
for c in reversed(casts):
    body = body[:c.start()] + f"({c['x']} as UnityEngine.Object).name{c['rest']} {TAG}: as, not a cast" + body[c.end():]
s = s[:b0] + body + s[b1:]
counts['owner as'] = 2

write(P, s)
print(f'{N}: LanguageSourceData: ' + ', '.join(f'{k} {n}' for k, n in counts.items()))
