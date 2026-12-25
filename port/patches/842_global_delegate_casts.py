"""Global (see port/REPAIRS.md #842): the result of Delegate.Combine / Delegate.Remove is cast, not converted with `as`.

The compiled form of an event's add and remove accessors and of `+=` / `-=` on a delegate is
`(T)Delegate.Combine(a, b)` / `(T)Delegate.Remove(a, b)`. IL2CPP compiles the cast as an instance test followed by the
invalid-cast thrower: in every method of the v200609 machine code that calls Delegate.Combine or Delegate.Remove and
tests the result's type (203 calls), the thrower is there (checked over all unit files by the machine code comparison
sweep). Rewind writes the cast as `obj as T`, which gives null instead of throwing for a delegate of another type. The
two only differ for a value that cannot occur (Combine and Remove return the operands' delegate type), so this is a
1:1 form, not a visible change.

What this patch does: after each `Delegate objN = Delegate.Combine(...)` or `Delegate.Remove(...)`, the `objN as T` in
the next few lines becomes `(T)objN`; a line that already carries a repair tag is left as it is. Each changed line gets
this repair's tag. It runs after the package repairs of the sweep (#650, #655, #656, #670, #672, and others fix some
of these casts with their other changes; their lines carry a tag and are skipped).
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

N = 842
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
DECL = re.compile(r'\bDelegate (\w+) = Delegate\.(?:Combine|Remove)\(')


def type_end(s, i):
    """end of the type that starts at i (identifiers, dots, generic arguments, array brackets)"""
    depth = 0
    while i < len(s):
        c = s[i]
        if c in '<[':
            depth += 1
        elif c in '>]':
            depth -= 1
        elif depth == 0 and not (c.isalnum() or c in '_.'):
            break
        i += 1
    return i


changed = files = 0
for f in sorted(glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True)):
    text = open(f, encoding='utf-8').read()
    if 'Delegate.Combine(' not in text and 'Delegate.Remove(' not in text:
        continue
    nl = '\r\n' if '\r\n' in text else '\n'
    lines = text.split(nl)
    hit = False
    for i, ln in enumerate(lines):
        m = DECL.search(ln)
        if not m:
            continue
        v = m.group(1)
        for j in range(i + 1, min(i + 8, len(lines))):
            if DECL.search(lines[j]):
                break
            s = lines[j]
            if 'REPAIRED (port/REPAIRS.md' in s:
                continue
            k = re.search(r'(?<![\w.])' + v + r' as ', s)
            if not k:
                continue
            t0 = k.end()
            t1 = type_end(s, t0)
            typ = s[t0:t1]
            if not typ or s[t1:t1 + 1] not in (';', ')', ',', ' '):
                continue
            lines[j] = s[:k.start()] + f'({typ}){v}' + s[t1:] + f' {TAG}'
            changed += 1
            hit = True
            break
    if hit:
        open(f, 'w', encoding='utf-8', newline='').write(nl.join(lines))
        files += 1
print(f'{N}: delegate results cast instead of converted with as: {changed} in {files} files')
