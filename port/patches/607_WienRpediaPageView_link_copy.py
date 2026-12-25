"""WienRpediaPageView.UpdateVisibleDefs: each link's info is copied whole (see port/REPAIRS.md #607).

The machine code (v200609, UpdateVisibleDefs 0x4f450c4) copies the 40-byte text info link element as a plain struct
into the two locals (0x4f45240..0x4f45258: `ldp q1, q0` and two `stp` pairs), with no cast helper in the loop. The
recovered C# rebuilt the copy field by field through a tuple whose first item is a string, so it cast the link's text
component (a TMP_Text) to string and threw at the first link of any page with one (and it also left one copy's link id
start at 0): the visible definitions were never updated. The field-by-field block becomes two whole-element copies;
the tuple local the definitions code below still uses stays declared. Found by shape inside UpdateVisibleDefs: the
block from the text component read of the current link to the raw link id store into the second copy.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 607
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/VendOS/WienRpedia/WienRpediaPageView.cs'
if not os.path.exists(path(P)):
    print(f'{N}: WienRpediaPageView not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private void UpdateVisibleDefs\(Vector2 \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: UpdateVisibleDefs(Vector2) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
start = list(re.finditer(r'(?m)^(?P<i>\t+)TMP_Text \w+ = (?P<src>(?P<o>_\w+)\.textInfo\.linkInfo\[(?P<k>\w+)\])\.textComponent;\r?\n', s[:b]))
start = [x for x in start if x.start() > a]
if len(start) != 1:
    raise SystemExit(f'{N}: the first field read of the link x{len(start)} (expected 1)')
st = start[0]
end = list(re.finditer(r'(?m)^\t+global::Footlong\.PortCompat\.PortRaw_Footlong\.Of\(ref (?P<l2>\w+)\)\.linkID = \w+;(?P<eol>\r?\n)', s[st.end():b]))
if len(end) != 1:
    raise SystemExit(f'{N}: the link id store into the second copy x{len(end)} (expected 1)')
en = end[0]
block = s[st.start():st.end() + en.end()]
c1 = re.findall(r'(?m)^\t+(\w+)\.textComponent = [^;\n]+;', block)
tup = re.findall(r'(?m)^\t+\(string, int\) (\w+) = ', block)
if len(c1) != 2 or c1[1] != en['l2'] or len(tup) != 1 or block.count('\n') > 24:
    raise SystemExit(f'{N}: the field-by-field copy does not have the expected shape')
first, second = c1[0], c1[1]
i, eol = st['i'], en['eol']
new = (f"{i}{first} = {st['src']}; {TAG}: the link element copied whole{eol}"
       f"{i}{second} = {first}; {TAG}: the same element, the second copy{eol}"
       f"{i}(string, int) {tup[0]} = default; {TAG}: kept for the definitions below{eol}")
s = s[:st.start()] + new + s[st.end() + en.end():]
write(P, s)
print(f'{N}: WienRpediaPageView.UpdateVisibleDefs copies each link whole')
