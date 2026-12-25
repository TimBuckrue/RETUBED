"""ColumnGroupAttribute.CombineValuesWith casts the other attribute once, before it reads Columns (see port/REPAIRS.md #800).

The machine code (v200609, CombineValuesWith 0x8bfbd58) casts `other` to ColumnGroupAttribute at entry: for a non-null
`other` it compares its class hierarchy entry with ColumnGroupAttribute (0x8bfbdc0..0x8bfbde4) and throws
InvalidCastException on a mismatch (0x8bfbecc), before it reads Columns (0x8bfbde8); the loop and the final List.Add
then use that one cast value (x19). The recovered C# cast inside the loop, after Columns.Count and the element's
ColumnId, and again at the Add, so an `other` of another type with Columns null or a null first element threw
NullReferenceException where the game throws InvalidCastException. PropertyGroupAttribute.Combine rejects an `other`
of another type before it calls this method, so no player could see it; the order is put back so the code matches.
A local holds the cast, taken first, and both cast sites use it. Found by shape: the CombineValuesWith override of
ColumnGroupAttribute and its two casts of the parameter.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 800
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Sirenix.OdinInspector.Attributes/Sirenix/OdinInspector/ColumnGroupAttribute.cs'
if not os.path.exists(path(P)):
    print(f'{N}: ColumnGroupAttribute not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'protected override void CombineValuesWith\(PropertyGroupAttribute (?P<o>\w+)\)\s*\{(?P<eol>\r?\n)', s)
if not m:
    raise SystemExit(f'{N}: CombineValuesWith not found')
o, eol = m['o'], m['eol']
b0 = s.index('{', m.start())
b1 = _block_end(s, b0)
body = s[m.end():b1]
cast = re.compile(r'\(\(ColumnGroupAttribute\)' + o + r'\)(?=\.)|\(ColumnGroupAttribute\)' + o + r'\b')
ms = list(cast.finditer(body))
if len(ms) != 2:
    raise SystemExit(f'{N}: casts of {o} x{len(ms)} (expected 2)')
first = re.match(r'(?P<i>\t+)\S', body)
if not first:
    raise SystemExit(f'{N}: no first statement')
var = f'portOther{N}'
lines_out = []
for ln in body.split('\n'):
    if cast.search(ln):
        ln2 = cast.sub(var, ln)
        cr = '\r' if ln2.endswith('\r') else ''
        ln = ln2.rstrip('\r') + f' {TAG}: the cast taken once at entry' + cr
    lines_out.append(ln)
body = '\n'.join(lines_out)
body = f"{first['i']}ColumnGroupAttribute {var} = (ColumnGroupAttribute){o}; {TAG}: cast before Columns is read{eol}" + body
s = s[:m.end()] + body + s[b1:]
write(P, s)
print(f'{N}: ColumnGroupAttribute.CombineValuesWith casts the other attribute once at entry (2 sites)')
