"""SutherlandHodgmanModified.ClipPolygonInverted: each edge case adds its points with List.Add (see port/REPAIRS.md #761).

The machine code (v200609, ClipPolygonInverted 0x4efc558) sorts each polygon edge by the signed distances of its two
points to the clipping plane and adds with inlined List<MyVector2>.Add (version, size check, store, or AddWithResize
0x6cd7864 when full): both distances not negative (0x4efc7a0..0x4efc7e8, 0x4efc834) adds the edge's second point to
the kept list; both negative (0x4efc7ec..0x4efc830) adds it to the clipped piece; first negative and second not
(0x4efc848..0x4efca64) adds the intersection point to the piece and to the kept list and then the second point to
the kept list (0x4efca44 and 0x4efca64 branch back into the first case's add); first not negative and second
negative (0x4efc904..0x4efcb34) adds the intersection and the second point to the piece and the intersection to the
kept list. The recovered C# rebuilt those inlined adds with raw list fields and could not rebuild the element store:
the first two cases (and the end of the third) formed a reference four elements before the end and ran store and
class placeholders that throw, so the method threw on almost every polygon, and the hand-built adds counted the
list version twice on their grow paths. The edge cases become an if chain with List.Add, each in the machine code's
order (the NaN cases fall through all four, as before); the intersection statements are kept as they were, and the
loop's tail moves after the chain. The method's "not recovered" note goes. Found by shape inside
ClipPolygonInverted: from the both-not-negative test to the end of the placeholder store block.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 761
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Habrador_Computational_Geometry/SutherlandHodgmanModified.cs'
if not os.path.exists(path(P)):
    print(f'{N}: SutherlandHodgmanModified not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
eol = '\r\n' if '\r\n' in s else '\n'
m = re.search(r'public static List<List<MyVector2>> ClipPolygonInverted\(List<MyVector2> \w+, List<Plane2> \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: ClipPolygonInverted not found')
ma, mb = m.end() - 1, _block_end(s, m.end() - 1)

st = list(re.compile(r'(?m)^(?P<i>\t+)if \(0f <= (?P<d1>\w+) && 0f <= (?P<d2>\w+)\)\r?\n').finditer(s, ma, mb))
if len(st) != 1:
    raise SystemExit(f'{N}: the both-not-negative test x{len(st)} (expected 1)')
st = st[0]
i, d1, d2 = st['i'], st['d1'], st['d2']
en = list(re.compile(r'(?m)^\t+IL_\w+:\r?\n(?:\t+__Rewind\.Effect\("__store4\([^\n]*\r?\n){2}\t+goto (?P<tail>IL_\w+);\r?\n').finditer(s, st.end(), mb))
if len(en) != 1:
    raise SystemExit(f'{N}: the placeholder store block x{len(en)} (expected 1)')
en = en[0]
region = s[st.start():en.end()]


def block_lines(head_rx, what):
    hs = list(re.finditer(head_rx, region))
    if len(hs) != 1:
        raise SystemExit(f'{N}: {what} x{len(hs)} (expected 1)')
    a = hs[0].end() - 1
    b = _block_end(region, a)
    return [ln.strip() for ln in region[a + 1:b - 1].splitlines() if ln.strip()]


e1 = re.escape(d1); e2 = re.escape(d2)
int1 = block_lines(rf'if \({e1} < 0f && 0f <= {e2}\)\s*\{{', 'the entering case')
int2 = block_lines(rf'if \(0f <= {e1} && {e2} < 0f\)\s*\{{', 'the leaving case')
# entering case: six statements, ending with the intersection added to the piece and to the kept list, then a goto
if len(int1) != 7 or not int1[6].startswith('goto '):
    raise SystemExit(f'{N}: the entering case does not have the expected shape')
a1 = re.fullmatch(r'(?P<l4>\w+)\.Add\((?P<p>\w+)\);', int1[4]); a2 = re.fullmatch(r'(?P<l3>\w+)\.Add\((?P<p>\w+)\);', int1[5])
if not a1 or not a2 or a1['p'] != a2['p'] or a1['l4'] == a2['l3']:
    raise SystemExit(f'{N}: the entering case\'s two adds not found')
l4, l3 = a1['l4'], a2['l3']
b1 = re.fullmatch(rf'{l4}\.Add\((?P<p2>\w+)\);', int2[4]); b2 = re.fullmatch(rf'{l4}\.Add\((?P<mv2>\w+)\);', int2[5])
if not b1 or not b2:
    raise SystemExit(f'{N}: the leaving case\'s two adds to the piece not found')
p2, mv2 = b1['p2'], b2['mv2']
int1, int2 = int1[:6], int2[:6]
# the loop tail after its label
tl = list(re.finditer(rf'(?m)^\t+{re.escape(en["tail"])}:\r?\n', region))
if len(tl) != 1:
    raise SystemExit(f'{N}: the loop tail label x{len(tl)} (expected 1)')
rest = region[tl[0].end():]
tail = []
for ln in rest.splitlines():
    tail.append(ln.strip())
    if ln.strip() == 'continue;':
        break
if not tail or tail[-1] != 'continue;' or 'break;' not in tail or len(tail) > 12:
    raise SystemExit(f'{N}: the loop tail does not have the expected shape')
# the tail's own nesting: re-indent by braces
out = []
j = i + '\t'
out.append(f'{i}if (0f <= {d1} && 0f <= {d2})')
out.append(f'{i}{{')
out.append(f'{j}{l3}.Add({mv2}); {TAG}: both points kept')
out.append(f'{i}}}')
out.append(f'{i}else if ({d1} < 0f && {d2} < 0f) {TAG}: both points clipped')
out.append(f'{i}{{')
out.append(f'{j}{l4}.Add({mv2}); {TAG}: the second point to the piece')
out.append(f'{i}}}')
out.append(f'{i}else if ({d1} < 0f && 0f <= {d2}) {TAG}: entering')
out.append(f'{i}{{')
out += [f'{j}{x}' for x in int1]
out.append(f'{j}{l3}.Add({mv2}); {TAG}: then the second point kept')
out.append(f'{i}}}')
out.append(f'{i}else if (0f <= {d1} && {d2} < 0f) {TAG}: leaving')
out.append(f'{i}{{')
out += [f'{j}{x}' for x in int2]
out.append(f'{j}{l3}.Add({p2}); {TAG}: the intersection kept')
out.append(f'{i}}}')
depth = 0
for x in tail:
    if x.startswith('}'):
        depth -= 1
    out.append(f'{i}{chr(9) * depth}{x}')
    if x.startswith('{'):
        depth += 1
if depth != 0:
    raise SystemExit(f'{N}: the loop tail\'s braces do not balance')
s = s[:st.start()] + eol.join(out) + eol + s[en.end():]
# the "not recovered" note of the method goes when no placeholder is left in it
m = re.search(r'public static List<List<MyVector2>> ClipPolygonInverted\(List<MyVector2> \w+, List<Plane2> \w+\)\s*\{', s)
ma, mb = m.end() - 1, _block_end(s, m.end() - 1)
body = s[ma:mb]
notes = list(re.finditer(r'(?m)^\t+__Rewind\.Note\("[^\n]*\r?\n', body))
if len(notes) != 1:
    raise SystemExit(f'{N}: the method\'s note x{len(notes)} (expected 1)')
body = body[:notes[0].start()] + body[notes[0].end():]
if '__Rewind.' in body or 'IL_' in body:
    raise SystemExit(f'{N}: a placeholder or label is left in ClipPolygonInverted')
s = s[:ma] + body + s[mb:]
write(P, s)
print(f'{N}: ClipPolygonInverted adds with List.Add in all four edge cases')
