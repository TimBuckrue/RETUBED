"""Barrel.OnMuzzleAttachmentAdded / OnMuzzleAttachmentRemoved: the combined handlers are cast before they are stored (see port/REPAIRS.md #655).

The machine code (v200609, OnMuzzleAttachmentAdded 0x4eeaf1c, OnMuzzleAttachmentRemoved 0x4eeb118) casts each
Delegate.Combine or Delegate.Remove result with a castclass before the store into the sub-mount's handler field:
IsInst against Action<Attachment> (0x4eeb00c, 0x4eeb0a8; 0x4eeb208, 0x4eeb2a4), and on failure the
InvalidCastException thrower (0x4eeb110, 0x4eeb0b4; 0x4eeb30c, 0x4eeb2b0) before the store (0x4eeb018, 0x4eeb214, and
the +0x60 stores). The recovered C# stored the `as` result (null) into the field first, then left the loop to a
message-less throw. Combine and Remove of handlers of the field's own type always return that type, so no player could
reach the difference; the four stores become plain casts, and the throw after each loop, which no path reaches any
more, goes. Found by shape inside each method: the `as Action<Attachment>` stores of a Delegate.Combine or
Delegate.Remove result with their `is` test and break, and the one throw after the loop.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 655
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/FirearmModules/Barrel.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Barrel not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
checked = re.compile(r'(?m)^(?P<i>\t+)(?P<lhs>[\w.\[\]]+) = (?P<o>\w+) as (?P<T>Action<\w+>);(?P<eol>\r?\n)'
                     r'(?P=i)if \(!\((?P=o) is (?P=T)\)\)\r?\n(?P=i)\{\r?\n(?P=i)\tbreak;\r?\n(?P=i)\}\r?\n')
tail = re.compile(r'(?m)^(?P<i>\t+)throw new InvalidCastException\(\);(?P<eol>\r?\n)(?P<end>\t+\}\s*$)')
total = 0
for name in ('OnMuzzleAttachmentAdded', 'OnMuzzleAttachmentRemoved'):
    m = re.search(r'private void ' + name + r'\(Attachment \w+\)\s*\{', s)
    if not m:
        raise SystemExit(f'{N}: {name}(Attachment) not found')
    a, b = m.end() - 1, _block_end(s, m.end() - 1)
    body = s[a:b]
    produced = set(re.findall(r'Delegate (\w+) = Delegate\.(?:Combine|Remove)\(', body))
    def cast(g):
        if g['o'] not in produced:
            raise SystemExit(f"{N}: {g['o']} is not a Delegate.Combine or Remove result")
        return f"{g['i']}{g['lhs']} = ({g['T']}){g['o']}; {TAG}: castclass, it throws before the store{g['eol']}"
    body, n = checked.subn(cast, body)
    if n != 2 or re.search(r'(?m)^\t+break;', body):
        raise SystemExit(f'{N}: {name}: {n} handler stores with a test, or a break left (expected 2 and none)')
    t = list(tail.finditer(body))
    if len(t) != 1:
        raise SystemExit(f'{N}: {name}: the throw after the loop x{len(t)} (expected 1)')
    t = t[0]
    body = body[:t.start()] + f"{t['i']}{TAG}: the loop has no exit to a throw; the casts throw themselves{t['eol']}" + body[t.start('end'):]
    s = s[:a] + body + s[b:]
    total += n
write(P, s)
print(f'{N}: Barrel casts its {total} combined and removed muzzle handlers before storing them (2 methods)')
