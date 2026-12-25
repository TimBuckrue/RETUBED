"""CutMeshWithPlane: CutMesh and FillHoles pass the triangle's real corners, not never-set locals (see port/REPAIRS.md
#747).

CutMesh (v200609, 0x4f00e84) builds the three corner vertices of each mesh triangle with the MyMeshVertex constructor
(first corner at sp+0x400, 0x4f01508; second at sp+0x3e0, 0x4f01528; third at sp+0x3c0, 0x4f01548) and passes only
copies of these three: all corners outside or all inside, AddTriangleToMesh(first, second, third) into the outer or
the inner mesh (0x4f015a8..0x4f01618); one corner outside, CutTriangleOneOutside with that corner first and the other
two in triangle order (0x4f01644, 0x4f016c8, 0x4f01758); two outside, CutTriangleTwoOutside with the two outside
corners first in triangle order and the inside one last (0x4f01690, 0x4f01700, 0x4f01790). Every argument list is a
rotation of (first, second, third). The recovered C# filled one or two places of each list from locals that are
declared as default and never assigned, so every copied or cut triangle had corners collapsed to the origin with zero
normals. Each such place now takes the corner its rotation needs (worked out from the corner the list already names),
and the never-set locals go.
FillHoles (0x4f02ce0) builds the cap triangle's corners with the plane normal (0x4f032b0 the first corner, 0x4f032d8
the second, 0x4f03300 the third) and passes them in that order to AddTriangleToMesh for the inner mesh
(0x4f03408..0x4f03434). The recovered C# passed two never-assigned default locals as the first two, and the two built
corners went unused: the inner cap had two corners at the origin. The call takes the two built corners, and the two
never-set locals go.
Found by shape: in CutMesh, the three corner constructions in the triangle loop, the three call shapes, and their
argument assignments; in FillHoles, the three corner constructions with the plane normal and the one call whose third
argument is the third corner.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 747
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Habrador_Computational_Geometry/CutMeshWithPlane.cs'
if not os.path.exists(path(P)):
    print(f'{N}: CutMeshWithPlane not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)


def method(sig):
    m = re.search(sig, s)
    if not m:
        raise SystemExit(f'{N}: {sig} not found')
    return m.end() - 1, _block_end(s, m.end() - 1)


def dead_locals(a, b):
    """MyMeshVertex locals declared `= default` that are never assigned again in [a, b)"""
    body = s[a:b]
    out = []
    for d in re.finditer(r'(?m)^\t+MyMeshVertex (\w+) = default;\r?\n', body):
        n = d[1]
        if not re.search(r'(?<![\w.])' + n + r' = (?!default;)', body):
            out.append(n)
    return out


def drop_decls(a, b, names):
    """remove the `= default` declarations of names from [a, b) when nothing else names them; returns the new end"""
    global s
    for n in names:
        body = s[a:b]
        if len(re.findall(r'(?<![\w.])' + n + r'(?!\w)', body)) != 1:
            raise SystemExit(f'{N}: {n} is still used')
        d = re.search(r'(?m)^\t+MyMeshVertex ' + n + r' = default;\r?\n', body)
        s = s[:a + d.start()] + s[a + d.end():]
        b -= d.end() - d.start()
    return b


# --- CutMesh ---
a, b = method(r'public static List<Mesh> CutMesh\(Transform \w+, OrientedPlane3 \w+\)\s*\{')
corners = re.findall(r'(?m)^\t+(\w+) = new MyMeshVertex\(\w+, \w+\);\r?\n', s[a:b])
if len(corners) != 3:
    raise SystemExit(f'{N}: corner constructions in CutMesh x{len(corners)} (expected 3)')
ORDER = corners
dead = dead_locals(a, b)
if len(dead) != 12:
    raise SystemExit(f'{N}: never-set MyMeshVertex locals in CutMesh x{len(dead)} (expected 12)')
calls = {}
for rx in (r'AddTriangleToMesh\((\w+), (\w+), (\w+), \w+, null\);', r'CutTriangleOneOutside\((\w+), (\w+), (\w+), ',
           r'CutTriangleTwoOutside\((\w+), (\w+), (\w+), '):
    ms = re.findall(rx, s[a:b])
    if len(ms) != 1:
        raise SystemExit(f'{N}: call {rx} in CutMesh x{len(ms)} (expected 1)')
    calls[ms[0]] = []
alias = dict((m[1], m[2]) for m in re.finditer(r'(?m)^\t+MyMeshVertex (\w+) = (\w+);\r?\n', s[a:b]) if m[2] in ORDER)
asg = list(re.finditer(r'(?m)^(?P<i>\t+)(?P<l>\w+) = (?P<r>\w+);(?P<eol>\r?\n)', s[a:b]))
# group the assignments into runs of three consecutive lines that set one call's parameters in order
groups = []
k = 0
while k < len(asg):
    x = asg[k]
    hit = [p for p in calls if p[0] == x['l']]
    if hit and k + 2 < len(asg):
        p = hit[0]
        y, z = asg[k + 1], asg[k + 2]
        if (y['l'], z['l']) == p[1:] and y.start() == x.end() and z.start() == y.end():
            groups.append((p, (x, y, z)))
            k += 3
            continue
    k += 1
if len(groups) != 8:
    raise SystemExit(f'{N}: argument assignment groups in CutMesh x{len(groups)} (expected 8)')
edits = []
for p, g in groups:
    known = []
    for pos, x in enumerate(g):
        r = alias.get(x['r'], x['r'])
        if r in ORDER:
            known.append((pos, ORDER.index(r)))
        elif r not in dead:
            raise SystemExit(f'{N}: {x["l"]} = {x["r"]} is neither a corner nor a never-set local')
    if not known:
        raise SystemExit(f'{N}: a group with no known corner')
    pos0, j0 = known[0]
    rot = [(j0 - pos0 + q) % 3 for q in range(3)]
    for pos, j in known:
        if rot[pos] != j:
            raise SystemExit(f'{N}: the known corners of a group are not a rotation of the triangle')
    for pos, x in enumerate(g):
        if x['r'] in dead:
            edits.append((a + x.start(), a + x.end(), f"{x['i']}{x['l']} = {ORDER[rot[pos]]}; {TAG}: the triangle's corner (copied from the corner slots){x['eol']}"))
if len(edits) != 12:
    raise SystemExit(f'{N}: never-set arguments in CutMesh x{len(edits)} (expected 12)')
for st, en, new in sorted(edits, reverse=True):
    s = s[:st] + new + s[en:]
a, b = method(r'public static List<Mesh> CutMesh\(Transform \w+, OrientedPlane3 \w+\)\s*\{')
drop_decls(a, b, dead)

# --- FillHoles ---
FH = r'private static HashSet<Hole> FillHoles\(HashSet<HalfEdge3> \w+, HashSet<HalfEdge3> \w+, OrientedPlane3 \w+, Transform \w+, MyVector3 (?P<pn>\w+)\)\s*\{'
a, b = method(FH)
pn = re.search(FH, s)['pn']
built = re.findall(r'(?m)^\t+(\w+) = new MyMeshVertex\(\w+, ' + pn + r'\);\r?\n', s[a:b])
if len(built) != 3:
    raise SystemExit(f'{N}: cap corners with the plane normal in FillHoles x{len(built)} (expected 3)')
fdead = dead_locals(a, b)
rx = re.compile(r'(?m)^(?P<i>\t+)AddTriangleToMesh\((?P<x>\w+), (?P<y>\w+), ' + built[2] + r', (?P<rest>\w+, null)\);(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1 or ms[0]['x'] not in fdead or ms[0]['y'] not in fdead:
    raise SystemExit(f'{N}: the inner cap call with two never-set corners x{len(ms)} (expected 1)')
x = ms[0]
new = f"{x['i']}AddTriangleToMesh({built[0]}, {built[1]}, {built[2]}, {x['rest']}); {TAG}: the first two built corners (0x4f032b0, 0x4f032d8){x['eol']}"
s = s[:x.start()] + new + s[x.end():]
a, b = method(FH)
drop_decls(a, b, [x['x'], x['y']])
write(P, s)
print(f'{N}: CutMeshWithPlane passes the real corners ({len(edits)} arguments in CutMesh, 2 in FillHoles; 14 never-set locals removed)')
