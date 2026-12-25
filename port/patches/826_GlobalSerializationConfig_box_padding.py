"""GlobalSerializationConfig.OnInspectorGUI: the help box style gets its 7-pixel padding (see port/REPAIRS.md #826).

The machine code (v200609, OnInspectorGUI 0x8c01cac) copies the skin's box style (0x8c01de4), builds a RectOffset of 7
on every side (0x8c01dec..0x8c01e08), and assigns it to the copied box style through GUIStyle.set_padding
(0x8c01e10..0x8c01e1c) before it copies the label style and opens the vertical box with that style. The recovered C#
builds the RectOffset and drops it, so the box around the inspector's help text kept the skin's default padding
(editor inspector drawing only). The assignment goes back right after the RectOffset is built; found by shape (the
copy of GUI.skin.box and the RectOffset(7, 7, 7, 7) local inside OnInspectorGUI), exactly one each.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 826
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Sirenix.Serialization.Config/Sirenix/Serialization/GlobalSerializationConfig.cs'
if not os.path.exists(path(P)):
    print(f'{N}: GlobalSerializationConfig not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private void OnInspectorGUI\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: OnInspectorGUI() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
box = list(re.compile(r'GUIStyle (?P<b>\w+) = GUI\.skin\.box;\s*GUIStyle (?P<g>\w+) = new GUIStyle\((?P=b)\);').finditer(s, a, b))
if len(box) != 1:
    raise SystemExit(f'{N}: the copy of the box style x{len(box)} (expected 1)')
rx = re.compile(r'(?m)^(?P<i>\t+)RectOffset (?P<p>\w+) = new RectOffset\(7, 7, 7, 7\);(?P<eol>\r?\n)')
ms = list(rx.finditer(s, box[0].end(), b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the RectOffset(7, 7, 7, 7) local x{len(ms)} (expected 1)')
x = ms[0]
ins = f"{x['i']}{box[0]['g']}.padding = {x['p']}; {TAG}: the box style's padding{x['eol']}"
write(P, s[:x.end()] + ins + s[x.end():])
print(f'{N}: GlobalSerializationConfig.OnInspectorGUI assigns the box padding (1 line)')
