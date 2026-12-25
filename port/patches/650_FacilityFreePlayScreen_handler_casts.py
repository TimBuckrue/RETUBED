"""FacilityFreePlayScreen.Start: the three combined handlers are cast before they are stored (see port/REPAIRS.md #650).

The machine code (v200609, Start 0x4c7c3f8) casts each Delegate.Combine result with a castclass before the store: for
the level list 0x4c7c758 (IsInst against Action<FacilityLevel>), 0x4c7c75c to the InvalidCastException thrower at
0x4c7c784, and only then the store into OnLevelChanged (0x4c7c764); the campaign (0x4c7c638..0x4c7c644) and loadout
(0x4c7c6c8) stores have the same shape. The recovered C# used `as`: it stored the level handler with no throw at all,
and stored null into the campaign and loadout fields before throwing. Combine of two handlers of the field's own type
always returns that type, so no player could reach the difference; the stores become plain casts, as the machine code
has them. Found by shape inside Start: each `as Action<...>` store of a Delegate.Combine result, with its `is` test and
throw where there is one.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 650
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/FacilityFreePlayScreen.cs'
if not os.path.exists(path(P)):
    print(f'{N}: FacilityFreePlayScreen not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private void Start\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: Start() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
combined = set(re.findall(r'Delegate (\w+) = Delegate\.Combine\(', body))
checked = re.compile(r'(?m)^(?P<i>\t+)(?P<lhs>[\w.]+) = (?P<o>\w+) as (?P<T>Action<\w+>);(?P<eol>\r?\n)'
                     r'(?P=i)if \(!\((?P=o) is (?P=T)\)\)\r?\n(?P=i)\{\r?\n(?P=i)\tthrow new InvalidCastException\(\);\r?\n(?P=i)\}\r?\n')
plain = re.compile(r'(?m)^(?P<i>\t+)(?P<lhs>[\w.]+) = (?P<o>\w+) as (?P<T>Action<\w+>);(?P<eol>\r?\n)')
def cast(g):
    if g['o'] not in combined:
        raise SystemExit(f"{N}: {g['o']} is not a Delegate.Combine result")
    return f"{g['i']}{g['lhs']} = ({g['T']}){g['o']}; {TAG}: castclass, it throws before the store{g['eol']}"
body, n1 = checked.subn(cast, body)
body, n2 = plain.subn(cast, body)
if (n1, n2) != (2, 1):
    raise SystemExit(f'{N}: handler stores {n1} with a test and {n2} without (expected 2 and 1)')
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: FacilityFreePlayScreen.Start casts its 3 combined handlers before storing them')
