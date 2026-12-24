"""MagazineCarrierLifter.ReadAnimation: past the last middle keyframe (see port/REPAIRS.md #242). RETIRED in game
build v200609: the method, the nested Animation / Keyframe types and the rearwardAnimation / forwardAnimation fields left
the game; the lifter now reads FireControlGroup.KnownComponentRelativePositioning (_rearwardAnimation /
_forwardAnimation), recovered without gaps. The patch checks that and stops on a build that still has ReadAnimation.
History (v200584 to v200599):

0x4E5DCA8 (the round carrier / lifter animation of tube- and box-fed guns). The loop (0x4E5DCD4) counts the middle
keyframes whose pos is below posNrm; when all are (index == Length, 0x4E5DCF8..0x4E5DD54):
`x9 = (Length << 32) - (1 << 32); x8 = middle + (x9 asr 29); ldp s5, s1, [x8, #0x20]` - s5 = middle[Length - 1].pos,
s1 = middle[Length - 1].value (Keyframe = { pos, value }, 8 bytes) - then
t = (pos != 1) ? clamp01((posNrm - pos) / (1 - pos)) : 0, result = value + (animation.pos1 [x1+0x10] - value) * max(t, 0).
Rewind left the element address and its two loads as opaques (the arithmetic after them was right), which threw
whenever the lifter was driven past its last keyframe. Repaired: the two fields of middle[num - 1]. The other paths
(no middle keyframes, before the first, between two) were checked against the same function.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/MagazineCarrierLifter.cs'
if not os.path.exists(path(P)):
    print('242: Footlong not in this tree'); sys.exit(0)
s = read(P)
if 'ReadAnimation(' in s:
    raise SystemExit('242: ReadAnimation is in this build again: the v200599 repair (git history) has to be re-fitted')
if '_rearwardAnimation' not in s or '_forwardAnimation' not in s:
    raise SystemExit('242: neither ReadAnimation nor the v200609 _rearwardAnimation / _forwardAnimation fields were found')
print('242: retired - ReadAnimation left the game in v200609 (the lifter reads KnownComponentRelativePositioning)')
