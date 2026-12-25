"""Global (see port/REPAIRS.md #840): `0f - x` where the machine code negates becomes `-x` (the sign of zero).

Rewind writes a negation it reads in the machine code (fneg, fnmul, fnmadd, or a negation folded into a subtraction)
as a subtraction from zero. The two differ when x is +0: `-x` is -0, `0f - x` is +0, which a later division, Atan2,
comparison with a signed zero, or sign test can tell apart. IL2CPP's compiler keeps a real `0 - x` as a subtraction
from a zero register and never turns one form into the other, so each member was decided from its machine code
(_analysis/work/sweep/sweep_math.py, the machine code comparison sweep's evidence script): no subtraction from a zero
register in the member's code means every `0 - x` site of the member is a negation.

The table `840_sign_of_zero.<build>.tsv` (next to this patch, written by that script) lists every site of the form in
every file the ledger maps: the file, the number of sites in the file, the site's index in text order, and the
decision: negation (rewritten here), subtraction (kept), undecided (kept, left for a reading by hand), or binary (the
`0` is the right operand of a stronger operator, not a unary form; kept). Sites are counted over the text with comments
and string literals blanked, with the same expression the script uses (_members.SITE_ZERO). A file whose count differs
from the table stops the patch: the tree is not the one the table was made for.

A rewrite keeps everything after the operator: `0f - expr` becomes `-expr` (`- ` before a sign, so `0f - -x` becomes
`- -x`). Unary minus binds tighter than the binary operators, and a negated product, quotient, or sum term rounds the
same as the negated result, so the value is the negation the machine code computes.
"""
import csv
import os
import sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, build_table
import _members as M

N = 840
TAG = f'/* REPAIRED (port/REPAIRS.md #{N}) */'   # a block comment: some rewritten lines go on after the site

rows = {}
with open(build_table('840_sign_of_zero'), encoding='utf-8', newline='') as f:
    for r in csv.DictReader(f, delimiter='\t'):
        rows.setdefault(r['file'], []).append(r)

done = files = 0
already = 0
for rel, rs in sorted(rows.items()):
    p = os.path.join(SRC, *rel.split('/'))
    if not os.path.isfile(p):
        raise SystemExit(f'{N}: {rel} is not in the tree')
    text = open(p, encoding='utf-8').read()
    want = {int(r['index']) for r in rs if r['decision'] == 'negation'}
    if not want:
        continue
    if TAG in text:
        already += 1
        continue
    sites = [x for x in M.SITE_ZERO.finditer(M.strip_comments(text)) if x['lit']]
    if len(sites) != int(rs[0]['sites in file']):
        raise SystemExit(f'{N}: {rel}: {len(sites)} sites of the form, the table has {rs[0]["sites in file"]}')
    out, last = [], 0
    for i, x in enumerate(sites):
        if i not in want:
            continue
        nxt = text[x.end():x.end() + 1]
        out.append(text[last:x.start()])
        out.append(('- ' if nxt in '-+' else '-'))
        last = x.end()
        done += 1
    out.append(text[last:])
    new = ''.join(out)
    # the tag at the end of every rewritten line (the rewrites add no line breaks, so line numbers are the old ones)
    nl = '\r\n' if '\r\n' in new else '\n'
    lines = new.split(nl)
    for ln in sorted({text.count('\n', 0, sites[i].start()) for i in want}):
        lines[ln] += f' {TAG}'
    new = nl.join(lines)
    open(p, 'w', encoding='utf-8', newline='').write(new)
    files += 1
if done == 0 and already:
    print(f'{N}: already applied ({already} files)')
else:
    print(f'{N}: {done} subtractions from zero became negations in {files} files')
