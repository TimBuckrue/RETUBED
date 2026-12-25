"""Path.GetDrawPoints: the waypoint count is read before the path type test (see port/REPAIRS.md #625).

The machine code (v200609, GetDrawPoints 0x4b6a168) loads p.wps and null-checks it (0x4b6a1a4..0x4b6a1a8, to the
NullReferenceException thrower) before it tests the path type (0x4b6a1ac..0x4b6a1b0, a Linear path returns wps): the
original reads wps.Length first, so a Linear path with no waypoint array throws. The recovered C# read the length only
in the non-linear branch and returned null for that path. Its only caller needs a finalized path, which always has
its waypoints, so no player sees a difference; the length is now read before the type test and used for the point
count. Found by shape: the wps local of GetDrawPoints and the one count computed from its Length.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 625
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'DOTween/DG/Tweening/Plugins/Core/PathCore/Path.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Path not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'internal static Vector3\[\] GetDrawPoints\(Path (?P<p>\w+), int (?P<d>\w+)\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: GetDrawPoints(Path, int) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
w = list(re.compile(r'(?m)^(?P<i>\t+)Vector3\[\] (?P<a>\w+) = ' + m['p'] + r'\.wps;(?P<eol>\r?\n)').finditer(s, a, b))
if len(w) != 1:
    raise SystemExit(f'{N}: the wps local x{len(w)} (expected 1)')
w = w[0]
c = list(re.compile(r'(?m)^(?P<i>\t+)int (?P<n>\w+) = ' + w['a'] + r'\.Length \* ' + m['d'] + r';(?P<eol>\r?\n)').finditer(s, w.end(), b))
if len(c) != 1:
    raise SystemExit(f'{N}: the point count from the wps Length x{len(c)} (expected 1)')
c = c[0]
var = f'portWpCount{N}'
s2 = (s[:w.end()] + f"{w['i']}int {var} = {w['a']}.Length; {TAG}: read before the type test{w['eol']}"
      + s[w.end():c.start()] + f"{c['i']}int {c['n']} = {var} * {m['d']}; {TAG}: the count read above{c['eol']}" + s[c.end():])
write(P, s2)
print(f'{N}: Path.GetDrawPoints reads the waypoint count before the type test (2 lines)')
