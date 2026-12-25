"""GridShifterGraph: the up-edge rows and the gizmo columns advance on every path (see port/REPAIRS.md #744).

Three loops of the same kind as the one repair 608 fixed in the right-edge pass of ClosestPointOnEnabledGraphLocal:
- ClosestPointOnEnabledGraphLocal (0x4c2936c), up-edge pass: the row index is set to row + 1 both when cols > 0
  (0x4c294cc) and when it is not (0x4c2958c) before the end test (0x4c29590..0x4c2959c). The C# set it only when
  cols > 0, so with cols <= 0 the row loop never ended (in practice EnsureEdgeArraySizes throws first for such a grid).
- OnDrawGizmos (0x4c29840), right-edge pass: the column is set to column + 1 whether GetRightEdge is true (0x4c299f0) or
  false (0x4c29bb8) before the end test (0x4c29bbc..0x4c29bc8). The C# advanced only after an enabled edge, so a
  disabled right edge (a fresh grid has them all disabled) made the editor's gizmo drawing loop forever, or a stale
  column from an earlier row ended a row early.
- OnDrawGizmos, up-edge pass: the row is set to row + 1 both when cols > 0 (0x4c29c08) and when not (0x4c29df4); the C#
  only when cols > 0.
Each next index is computed before its test and the assignment inside the branch goes. Found by shape: in each method,
the loop test on cols (or on GetRightEdge) whose taken branch starts by setting the next index from the current one
plus one.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 744
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/GridShifterGraph.cs'
if not os.path.exists(path(P)):
    print(f'{N}: GridShifterGraph not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)


def method(sig):
    m = re.search(sig, s)
    if not m:
        raise SystemExit(f'{N}: {sig} not found')
    return m.end() - 1, _block_end(s, m.end() - 1)


def hoist(a, b, test, what, note):
    """the `if (<test>)` whose block starts (after plain local copies) with `<n> = <cur> + 1;`: that statement moves
    before the if"""
    global s
    rx = re.compile(r'(?m)^(?P<i>\t+)if \(' + test + r'\)(?P<eol>\r?\n)(?P=i)\{\r?\n'
                    r'(?P<pre>(?:(?P=i)\t\w+ \w+ = \w+;\r?\n)*)'
                    r'(?P<st>(?P=i)\t(?P<n>\w+) = (?P<cur>\w+) \+ 1;\r?\n)')
    ms = list(rx.finditer(s, a, b))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {what} x{len(ms)} (expected 1)')
    x = ms[0]
    if x.groupdict().get('c') and x['c'] != x['cur']:
        raise SystemExit(f'{N}: {what}: the next index is not built from the tested one')
    i, eol = x['i'], x['eol']
    line = f"{i}{x['n']} = {x['cur']} + 1; {TAG}: {note}{eol}"
    s = s[:x.start()] + line + s[x.start():x.start('st')] + s[x.end('st'):]


a, b = method(r'private Vector3 ClosestPointOnEnabledGraphLocal\(Vector3 \w+\)\s*\{')
hoist(a, b, r'\w+ > 0', 'the up-edge row step in ClosestPointOnEnabledGraphLocal', 'the row advances also when cols <= 0 (0x4c2958c)')
a, b = method(r'private void OnDrawGizmos\(\)\s*\{')
hoist(a, b, r'GetRightEdge\((?P<c>\w+), \w+\)', 'the right-edge column step in OnDrawGizmos', 'the column advances whether or not the edge is enabled (0x4c29bb8)')
a, b = method(r'private void OnDrawGizmos\(\)\s*\{')
hoist(a, b, r'\w+ > 0', 'the up-edge row step in OnDrawGizmos', 'the row advances also when cols <= 0 (0x4c29df4)')
write(P, s)
print(f'{N}: GridShifterGraph advances the index on every path (3 sites)')
