"""WienRpedia.ApplyState: the tag view's Initialize call is back (see port/REPAIRS.md #730).

The machine code (v200609, ApplyState 0x4f42174), in the first-time block, calls the home view's Initialize
(0x4f42248) and the page view's Initialize (0x4f42254), then loads _tagView (+0x88, 0x4f42258) and null checks it
(0x4f4225c, the NullReferenceException thrower) before it sets _initialized (0x4f42260..0x4f42264).
WienRpediaTagView.Initialize (0x4f4288c) is a bare return, so that check is the inlined call _tagView.Initialize().
The recovered C# dropped it: with an unassigned tag view the PC build set _initialized and went on (clearing the hover
state, loading a page) until a later tag view use threw, where the Quest throws before any of that. The call is put back
after the page view's. Found by shape inside ApplyState: the page view Initialize call right before the store of
_initialized = true.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 730
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/VendOS/WienRpedia/WienRpedia.cs'
if not os.path.exists(path(P)):
    print(f'{N}: WienRpedia not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'void ApplyState\(IAppState \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: ApplyState(IAppState) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)_pageView\.Initialize\(\);[ \t]*(?P<eol>\r?\n)(?P=i)_initialized = true;')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the page view Initialize before _initialized = true x{len(ms)} (expected 1)')
g = ms[0]
if '_tagView.Initialize()' in s[a:b]:
    raise SystemExit(f'{N}: ApplyState already calls _tagView.Initialize()')
at = g.end('eol')
s = s[:at] + f"{g['i']}_tagView.Initialize(); {TAG}: inlined to its null check (0x4f42258..0x4f4225c){g['eol']}" + s[at:]
write(P, s)
print(f'{N}: WienRpedia.ApplyState calls _tagView.Initialize() (1 line)')
