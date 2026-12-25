"""MeleeBlade.ChangeCutToSlice: the cut's joint is taken as a ConfigurableJoint with a type test, as in the machine code (see port/REPAIRS.md #674).

The machine code (v200609, ChangeCutToSlice 0x4e8e3f8) tests the joint's class against ConfigurableJoint inline
(0x4e8e458..0x4e8e478) and sends a failure, like a null joint, to the NullReferenceException thrower (0x4e8e530), not
to the InvalidCastException thrower a cast uses: a type test whose null result the first setter call dereferences. The
recovered C# cast the joint at each use, so a joint of another type threw InvalidCastException where the Quest throws
NullReferenceException (both stop before any change). The joint local is taken once with the type test and used
directly. Found by shape inside ChangeCutToSlice(Cut): the Joint local from the cut's virtual joint and its
ConfigurableJoint casts.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
sys.path.append(os.path.join(os.getcwd(), 'port', 'patches'))
from _lib import read, write, path, _block_end

N = 674
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/MeleeBlade.cs'
if not os.path.exists(path(P)):
    print(f'{N}: MeleeBlade not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private void ChangeCutToSlice\(Cut \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: ChangeCutToSlice(Cut) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
d = list(re.finditer(r'(?m)^(?P<i>\t+)Joint (?P<j>\w+) = (?P<src>\w+\.virtualJoint\.Joint);(?P<eol>\r?\n)', body))
if len(d) != 1:
    raise SystemExit(f'{N}: the joint local x{len(d)} (expected 1)')
d = d[0]
j = d['j']
cast = re.compile(r'\(\(ConfigurableJoint\)' + re.escape(j) + r'\)')
uses = list(cast.finditer(body))
if len(uses) != 4 or len(re.findall(r'(?<![\w.])' + re.escape(j) + r'\b', body)) != 5:
    raise SystemExit(f'{N}: the ConfigurableJoint casts x{len(uses)} (expected 4, and no other use)')
# tag each line that held a cast
lines = body.split('\n')
out = []
for ln in lines:
    if cast.search(ln):
        cr = ln.endswith('\r')
        ln = cast.sub(j, ln.rstrip('\r')) + f' {TAG}: no cast' + ('\r' if cr else '')
    out.append(ln)
body = '\n'.join(out)
d = list(re.finditer(r'(?m)^(?P<i>\t+)Joint (?P<j>\w+) = (?P<src>\w+\.virtualJoint\.Joint);(?P<eol>\r?\n)', body))[0]
body = (body[:d.start()] + f"{d['i']}ConfigurableJoint {j} = {d['src']} as ConfigurableJoint; {TAG}: a type test, a null result throws at the first setter as on Quest (0x4e8e530){d['eol']}"
        + body[d.end():])
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: MeleeBlade.ChangeCutToSlice takes the joint with a type test (4 casts removed)')
