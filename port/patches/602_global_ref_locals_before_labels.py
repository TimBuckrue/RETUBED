"""Global (see port/REPAIRS.md #602): a ref local repair #040 declared after a jump label is declared at its block's start.

Repair #040 turns Rewind's `ref T r = ref __Rewind.Unset<T>.Value;` into `T r__unset = default; ref T r = ref r__unset;`
where Rewind put it. When that place is after a label of the same block, every `goto` to the label runs the
declaration again and points the ref local back at the zeroed dummy, although the code before the jump had pointed it
at a real field (`r = ref obj.field; goto IL_x;`). In the machine code a managed pointer keeps its value across the jump.
Found by the sweep in BreakActionHingePhysical.Update: the break-open and cock sounds were played with a GUID made of
zeros and one real part. The same placement exists at 16 sites in 8 files of v200609's tree.

What this patch does: each #040 pair whose block has a label (`IL_xxxx:` at the declaration's indentation) between the
block's opening brace and the declaration is moved to just after that brace, in its order; the ref line gets this
repair's tag too. A local's scope is its whole block and no statement can use it before its declaration, so the move
changes nothing but the jumps: the dummy is bound once on entry to the block, and a jump to the label keeps the ref
local where the code pointed it. Pairs with no such label are left as #040 wrote them.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

N = 602
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
REF = re.compile(r'^(?P<ind>\t+)ref (?P<T>[\w.<>\[\], ]+?) (?P<v>\w+) = ref (?P=v)__unset; // REPAIRED \(port/REPAIRS\.md #040\)(?P<rest>[^\r\n]*)$')
LABEL = re.compile(r'^\t*IL_\w+:\s*$')

moved = files = skipped = 0
for f in sorted(glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True)):
    text = open(f, encoding='utf-8').read()
    if '(port/REPAIRS.md #040)' not in text:
        continue
    nl = '\r\n' if '\r\n' in text else '\n'
    L = text.split(nl)
    plan = {}   # block-open line index -> [(decl line index, ref line index)]
    for i, line in enumerate(L):
        m = REF.match(line)
        if not m or TAG in line:
            continue
        ind = m['ind']
        if i == 0 or L[i - 1].strip() != f"{m['T']} {m['v']}__unset = default;" or not L[i - 1].startswith(ind) or L[i - 1][len(ind)] == '\t':
            continue
        k, open_at, label = i - 2, None, False
        while k >= 0:
            s = L[k]
            if s == ind[:-1] + '{':
                open_at = k
                break
            if s.strip() and len(s) - len(s.lstrip('\t')) < len(ind):
                break   # left the block without finding its brace: not a braced block
            if LABEL.match(s) and s.startswith(ind) and not s[len(ind)].isspace():
                label = True
            k -= 1
        if open_at is None:
            if label:
                skipped += 1
            continue
        if label:
            plan.setdefault(open_at, []).append((i - 1, i))
    if not plan:
        continue
    take = {j for pairs in plan.values() for p in pairs for j in p}
    out = []
    for i, line in enumerate(L):
        if i in take:
            continue
        out.append(line)
        if i in plan:
            for d, r in plan[i]:
                out.append(L[d])
                out.append(L[r] + f' {TAG}: declared at the block\'s start, so a jump to a label keeps the ref')
                moved += 1
    open(f, 'w', encoding='utf-8', newline='').write(nl.join(out))
    files += 1
print(f'{N}: ref locals declared after a label moved to their block\'s start: {moved} in {files} files'
      + (f' ({skipped} after a label outside a braced block left as they are)' if skipped else ''))
