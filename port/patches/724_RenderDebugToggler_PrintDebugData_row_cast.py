"""RenderDebugToggler.PrintDebugData: each stats table child is cast to a row before its hidden test (see port/REPAIRS.md #724).

The machine code (v200609, PrintDebugData 0x4f79d84) takes each child of the occlusion stats table from the enumerator
(0x4f79f98..0x4f79fa0) and casts it at once (0x4f79fac..0x4f79fd4, an inline class hierarchy test whose failure raises
InvalidCastException at 0x4f7a3ac), and only then calls Widget.isHidden on the cast result (0x4f79fe0); a hidden row
ends the loop. The recovered C# tested isHidden on the plain widget and cast only visible children, so a hidden child
that is not a row ended the loop quietly and logged the text where the Quest throws. The element is now cast where it
is taken, and the later cast of the same element goes. Found by shape inside PrintDebugData: the widget local taken
from the outer enumerator's Current and the one row cast of that local.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 724
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/TempScripts/RenderDebugToggler.cs'
if not os.path.exists(path(P)):
    print(f'{N}: RenderDebugToggler not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private void PrintDebugData\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: PrintDebugData() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
cur = list(re.finditer(r'(?m)^(?P<i>\t+)DebugUI\.Widget (?P<c>\w+) = (?P<e>\w+)\.Current;[ \t]*$', body))
cur = [x for x in cur if re.search(r'IEnumerator<DebugUI\.Widget> ' + x['e'] + r' = _\w+\.children\.GetEnumerator\(\);', body)]
if len(cur) != 1:
    raise SystemExit(f'{N}: the outer element local x{len(cur)} (expected 1)')
c = cur[0]
casts = list(re.finditer(r'\(\(DebugUI\.Table\.Row\)' + c['c'] + r'\)\.children', body))
hidden = list(re.finditer(r'if \(!' + c['c'] + r'\.isHidden\)', body))
if len(casts) != 1 or len(hidden) != 1 or not (c.end() < hidden[0].start() < casts[0].start()):
    raise SystemExit(f'{N}: the hidden test and the row cast of {c["c"]} do not have the expected shape')
cs = casts[0]
eol_at = body.find('\n', cs.end())
eol_at = len(body) if eol_at < 0 else eol_at
line_end = eol_at - 1 if body[eol_at - 1:eol_at] == '\r' else eol_at
body = (body[:cs.start()] + c['c'] + '.children' + body[cs.end():line_end]
        + f' {TAG}: the element was cast where it was taken' + body[line_end:])
new_cur = f"{c['i']}DebugUI.Table.Row {c['c']} = (DebugUI.Table.Row){c['e']}.Current; {TAG}: cast before the isHidden test (0x4f79fac..0x4f79fe0)"
body = body[:c.start()] + new_cur + body[c.end():]
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: RenderDebugToggler.PrintDebugData casts each table child before its hidden test (2 lines)')
