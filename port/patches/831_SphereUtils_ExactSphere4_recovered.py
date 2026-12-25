"""SphereUtils.ExactSphere4: the four-point sphere is computed instead of throwing (see port/REPAIRS.md #831).

The machine code (v200609, ExactSphere4 0x91beaa8..0x91bf194) has no placeholder: with E0, E1, E2 the differences of
the first three points from the fourth, it fills a new float[3,3] (0x91beb20..0x91bec88) with the dot products of the
E vectors (each as z*z' + (x*x' + y*y'), the lower half copied from the upper), a new float[3] with half of each
diagonal entry (0x91becb4..0x91bed20), and a second float[3,3] with the cofactors (0x91bed2c..0x91beee0); the
determinant is first-row entries times the first column of cofactors, summed left to right (0x91beee4..0x91bef0c); it
then creates the Sphere (0x91bef10..0x91bef24), scales every cofactor by the reciprocal of the determinant
(0x91bef28..0x91bef88), solves into a new float[4] with a sum from 0 per row (0x91bef94..0x91bf02c), sets the fourth
weight to 1 minus the other three (0x91bf04c..0x91bf064), and stores the weighted center (0x91bf068..0x91bf0e0) and
the squared length of the weighted E sum as the radius (0x91bf0e4..0x91bf17c). The recovered C# still held 64
placeholders and threw on the first one, so a four-point support in the minimum sphere fit failed (authoring code the
game does not call; repair 151 listed it as left over). The whole body is written back from the machine code, in its
order and with its float operations. Found by shape: the ExactSphere4 signature, whose body must still hold a
placeholder (exactly one).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 831
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'TechniePhysicsCreator/Technie/PhysicsCreator/SphereUtils.cs'
if not os.path.exists(path(P)):
    print(f'{N}: SphereUtils not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
eol = '\r\n' if '\r\n' in s else '\n'
ms = list(re.finditer(r'(?m)^(?P<i>\t+)private static Sphere ExactSphere4\(Vector3 (?P<p0>\w+), Vector3 (?P<p1>\w+), '
                      r'Vector3 (?P<p2>\w+), Vector3 (?P<p3>\w+)\)\s*\{', s))
if len(ms) != 1:
    raise SystemExit(f'{N}: ExactSphere4 x{len(ms)} (expected 1)')
m = ms[0]
a, b = m.end() - 1, _block_end(s, m.end() - 1)
if '__Rewind.' not in s[a:b]:
    raise SystemExit(f'{N}: ExactSphere4 holds no placeholder; the body is not the one this patch replaces')
p0, p1, p2, p3 = m['p0'], m['p1'], m['p2'], m['p3']
lines = [
    'float[,] mat = new float[3, 3];',
    f'float e0x = {p0}.x - {p3}.x;',
    f'float e0y = {p0}.y - {p3}.y;',
    f'float e0z = {p0}.z - {p3}.z;',
    'mat[0, 0] = e0z * e0z + (e0x * e0x + e0y * e0y);',
    f'float e1x = {p1}.x - {p3}.x;',
    f'float e1y = {p1}.y - {p3}.y;',
    f'float e1z = {p1}.z - {p3}.z;',
    'mat[0, 1] = e0z * e1z + (e0x * e1x + e0y * e1y);',
    f'float e2x = {p2}.x - {p3}.x;',
    f'float e2y = {p2}.y - {p3}.y;',
    f'float e2z = {p2}.z - {p3}.z;',
    'mat[0, 2] = e0z * e2z + (e0x * e2x + e0y * e2y);',
    'mat[1, 2] = e1z * e2z + (e1x * e2x + e1y * e2y);',
    'mat[1, 0] = mat[0, 1];',
    'mat[1, 1] = e1z * e1z + (e1x * e1x + e1y * e1y);',
    'mat[2, 0] = mat[0, 2];',
    'mat[2, 1] = mat[1, 2];',
    'mat[2, 2] = e2z * e2z + (e2x * e2x + e2y * e2y);',
    'float[] half = new float[3];',
    'half[0] = mat[0, 0] * 0.5f;',
    'half[1] = mat[1, 1] * 0.5f;',
    'half[2] = mat[2, 2] * 0.5f;',
    'float[,] inv = new float[3, 3];',
    'inv[0, 0] = mat[1, 1] * mat[2, 2] - mat[2, 1] * mat[1, 2];',
    'inv[0, 1] = mat[0, 2] * mat[2, 1] - mat[0, 1] * mat[2, 2];',
    'inv[0, 2] = mat[0, 1] * mat[1, 2] - mat[0, 2] * mat[1, 1];',
    'inv[1, 0] = mat[1, 2] * mat[2, 0] - mat[1, 0] * mat[2, 2];',
    'inv[1, 1] = mat[0, 0] * mat[2, 2] - mat[0, 2] * mat[2, 0];',
    'inv[1, 2] = mat[0, 2] * mat[1, 0] - mat[0, 0] * mat[1, 2];',
    'inv[2, 0] = mat[1, 0] * mat[2, 1] - mat[1, 1] * mat[2, 0];',
    'inv[2, 1] = mat[0, 1] * mat[2, 0] - mat[0, 0] * mat[2, 1];',
    'inv[2, 2] = mat[0, 0] * mat[1, 1] - mat[0, 1] * mat[1, 0];',
    'float det = mat[0, 0] * inv[0, 0] + mat[0, 1] * inv[1, 0] + mat[0, 2] * inv[2, 0];',
    'Sphere sphere = new Sphere();',
    'float invDet = 1f / det;',
    'for (int r = 0; r < 3; r++)',
    '{',
    '\tfor (int c = 0; c < 3; c++)',
    '\t{',
    '\t\tinv[r, c] = invDet * inv[r, c];',
    '\t}',
    '}',
    'float[] w = new float[4];',
    'for (int r = 0; r < 3; r++)',
    '{',
    '\tw[r] = 0f;',
    '\tfloat sum = 0f;',
    '\tfor (int c = 0; c < 3; c++)',
    '\t{',
    '\t\tsum = sum + inv[r, c] * half[c];',
    '\t\tw[r] = sum;',
    '\t}',
    '}',
    'w[3] = 1f - w[0] - w[1] - w[2];',
    f'sphere.center = new Vector3({p0}.x * w[0] + {p1}.x * w[1] + {p2}.x * w[2] + {p3}.x * w[3], '
    f'{p0}.y * w[0] + {p1}.y * w[1] + {p2}.y * w[2] + {p3}.y * w[3], '
    f'{p0}.z * w[0] + {p1}.z * w[1] + {p2}.z * w[2] + {p3}.z * w[3]);',
    'float dx = e0x * w[0] + e1x * w[1] + e2x * w[2];',
    'float dy = e0y * w[0] + e1y * w[1] + e2y * w[2];',
    'float dz = e0z * w[0] + e1z * w[1] + e2z * w[2];',
    'sphere.radius = dz * dz + (dx * dx + dy * dy);',
    'return sphere;',
]
ind = m['i'] + '\t'
new = '{' + eol + eol.join(f'{ind}{ln} {TAG}: from the machine code' for ln in lines) + eol + m['i'] + '}'
s = s[:a] + new + s[b:]
write(P, s)
print(f'{N}: SphereUtils.ExactSphere4 computed from the machine code (body of {len(lines)} lines, no placeholder left)')
