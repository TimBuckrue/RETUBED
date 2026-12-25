"""PlayerHitVFXController.HandlePlayerHit: the timer is reset after the vignette is written (see port/REPAIRS.md #765).

The machine code (v200609, HandlePlayerHit 0x4c69490) loads Vignette (+0x30) before it evaluates HitVFXCurve
(0x4c694b0), then checks Vignette against null (0x4c694b4, to the NullReferenceException thrower) and only after that
stores animTimer = 0 (0x4c694bc) and the vignette's strength (0x4c694c4); the null path stores nothing. The
recovered C# reset animTimer before the vignette store, so with no vignette it reset the timer and then threw. The
reset moves after the strength store (the two stores have no order a player could see). Found by shape inside
HandlePlayerHit: the animTimer reset just before the vignette's strength store.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 765
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/PlayerHitVFXController.cs'
if not os.path.exists(path(P)):
    print(f'{N}: PlayerHitVFXController not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public void HandlePlayerHit\(DamageSummary \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: HandlePlayerHit not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)animTimer = 0f;\r?\n(?P<st>\t+\w+\.strength = [^;\n]+;)(?P<eol>\r?\n)')
hs = list(rx.finditer(s, a, b))
if len(hs) != 1:
    raise SystemExit(f'{N}: the timer reset before the strength store x{len(hs)} (expected 1)')
h = hs[0]
s = s[:h.start()] + h['st'] + h['eol'] + f"{h['i']}animTimer = 0f; {TAG}: after the vignette's null check{h['eol']}" + s[h.end():]
write(P, s)
print(f'{N}: HandlePlayerHit resets animTimer after the vignette store (1 line moved)')
