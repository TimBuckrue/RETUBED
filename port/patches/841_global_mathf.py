"""Global (see port/REPAIRS.md #841): `(float)Math.X((double)y)` where the machine code calls the float function becomes
`MathF.X(y)`.

The game's code calls the C library's single-precision functions (sinf, cosf, sincosf, tanf, powf, expf, log10f, acosf,
asinf, atanf, atan2f) and the s-register instructions (fsqrt, frintm, frintp, frintn, fabs) with no conversion to
double. Rewind writes every such call as the double function between two conversions, which rounds differently for
the transcendental functions (a double sin rounded to float is not always sinf's result), and is the same value for the
exact ones (sqrt, floor, ceiling, round, abs). System.MathF is the float API (netstandard2.1, the profile the recovered
assemblies compile against). Each member was decided from its machine code (_analysis/work/sweep/sweep_math.py, the
machine code comparison sweep's evidence script): float evidence for the function, and no more double evidence than
the member's own double Math calls, means every `(float)Math.X(` site of the member is the float function.

The table `841_mathf.<build>.tsv` (next to this patch, written by that script) lists every `(float)Math.X(` site of
every file the ledger maps: the file, the number of such sites in the file, the site's index in text order, the
function, and the decision: mathf (rewritten here), double (kept), or undecided (kept, for a reading by hand). A file
whose count differs from the table stops the patch. The rewrite keeps a `System.` qualifier (`System.MathF.X`), drops the `(float)` before the call and a `(double)`
cast at the head of each argument; anything else in the arguments stays.
"""
import csv
import os
import re
import struct
import sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, build_table
import _members as M

N = 841
TAG = f'/* REPAIRED (port/REPAIRS.md #{N}) */'


def call_args(text, open_paren):
    """[(start, end)] of the top-level arguments of the call whose '(' is at open_paren, and the index of its ')'"""
    depth, i, start, args = 0, open_paren, open_paren + 1, []
    while i < len(text):
        c = text[i]
        if c in '([{':
            depth += 1
        elif c in ')]}':
            depth -= 1
            if depth == 0:
                args.append((start, i))
                return args, i
        elif c == ',' and depth == 1:
            args.append((start, i))
            start = i + 1
        i += 1
    raise SystemExit(f'{N}: an unclosed call')


DOUBLE_LIT = re.compile(r'-?\d+\.\d+(?:E[+-]?\d+)?')


def float_literal(text):
    """a double literal whose value is exactly a float, as the shortest float literal ('0.800000011920929' -> '0.8f')"""
    v = float(text)
    f32 = struct.unpack('<f', struct.pack('<f', v))[0]
    if f32 != v:
        return None
    for digits in range(1, 10):
        t = f'{v:.{digits}g}'
        if struct.unpack('<f', struct.pack('<f', float(t)))[0] == f32:
            if 'e' in t or 'E' in t:
                return t.upper() + 'f'
            return (t if '.' in t else t + '.0').rstrip('0').rstrip('.') + 'f' if '.' in t else t + 'f'
    return None


rows = {}
with open(build_table('841_mathf'), encoding='utf-8', newline='') as f:
    for r in csv.DictReader(f, delimiter='\t'):
        rows.setdefault(r['file'], []).append(r)

done = files = already = 0
for rel, rs in sorted(rows.items()):
    p = os.path.join(SRC, *rel.split('/'))
    if not os.path.isfile(p):
        raise SystemExit(f'{N}: {rel} is not in the tree')
    text = open(p, encoding='utf-8').read()
    want = {int(r['index']): r['function'] for r in rs if r['decision'] == 'mathf'}
    if not want:
        continue
    if TAG in text:
        already += 1
        continue
    clean = M.strip_comments(text)
    sites = [x for x in M.MATH_CALL.finditer(clean) if x['cast']]
    if len(sites) != int(rs[0]['sites in file']):
        raise SystemExit(f'{N}: {rel}: {len(sites)} sites of the form, the table has {rs[0]["sites in file"]}')
    edits = []   # (start, end, replacement)
    for i, fn in want.items():
        x = sites[i]
        if x['fn'] != fn:
            raise SystemExit(f'{N}: {rel}: site {i} is Math.{x["fn"]}, the table says {fn}')
        edits.append((x.start(), x.end(), f"{x['q'] or ''}MathF.{fn}("))
        args, _ = call_args(clean, x.end() - 1)
        for a0, a1 in args:
            lead = len(clean[a0:a1]) - len(clean[a0:a1].lstrip())
            body = clean[a0 + lead:a1].rstrip()
            if body.startswith('(double)'):
                edits.append((a0 + lead, a0 + lead + len('(double)'), ''))
            elif DOUBLE_LIT.fullmatch(body) and float_literal(body):
                edits.append((a0 + lead, a0 + lead + len(body), float_literal(body)))
    lines_hit = {text.count('\n', 0, sites[i].start()) for i in want}
    for st, en, rp in sorted(edits, reverse=True):
        text = text[:st] + rp + text[en:]
    nl = '\r\n' if '\r\n' in text else '\n'
    lines = text.split(nl)
    for ln in sorted(lines_hit):
        lines[ln] += f' {TAG}'
    open(p, 'w', encoding='utf-8', newline='').write(nl.join(lines))
    done += len(want)
    files += 1
if done == 0 and already:
    print(f'{N}: already applied ({already} files)')
else:
    print(f'{N}: {done} double Math calls became MathF calls in {files} files')
