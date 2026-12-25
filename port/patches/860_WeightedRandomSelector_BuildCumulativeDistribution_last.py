"""WeightedRandomSelector.RandomMath.BuildCumulativeDistribution(float[]): the last element is set to 1 (see port/REPAIRS.md #860).

The machine code (v200609) has one shared copy of the nested RandomMath methods. The list overload is at 0x757d314 (the
only call, from the shared Build at 0x8054d78 through the generic context), and the array overload follows it at
0x757d430. After its two loops the array overload ends (0x757d4a4..0x757d4b8) with a bounds test of the length against
zero (an empty array goes to the index-out-of-range thrower) and a store of 1.0 into the element at length - 1. Rewind
left that store as a placeholder, so the method threw on every call. No game code calls the array overload (Build uses
the list overload), so a player saw nothing; the repair makes the member whole. The placeholder becomes the store of
1 into the last element, and the note line goes. Found by shape inside the float[] overload: its length local, and the
one placeholder statement.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 860
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/WeightedRandomSelector_1.cs'
if not os.path.exists(path(P)):
    print(f'{N}: WeightedRandomSelector not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public static void BuildCumulativeDistribution\(float\[\] (?P<a>\w+)\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: BuildCumulativeDistribution(float[]) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
arr = m['a']
ln = re.search(r'(?m)^\t+int (?P<n>\w+) = ' + re.escape(arr) + r'\.Length;', body)
if not ln:
    raise SystemExit(f'{N}: the length local not found')
eff = list(re.finditer(r'(?m)^(?P<i>\t+)__Rewind\.Effect\("__store4\([^\n]*\);(?P<eol>\r?\n)', body))
notes = list(re.finditer(r'(?m)^\t+__Rewind\.Note\("[^\n]*\);\r?\n', body))
if len(eff) != 1 or len(notes) != 1 or body.count('__Rewind.') != 2:
    raise SystemExit(f'{N}: expected one note and one store placeholder (found {len(notes)} and {len(eff)})')
e = eff[0]
new = body[:e.start()] + f"{e['i']}{arr}[{ln['n']} - 1] = 1f; {TAG}: the last element is 1{e['eol']}" + body[e.end():]
nt = re.search(r'(?m)^\t+__Rewind\.Note\("[^\n]*\);\r?\n', new)
new = new[:nt.start()] + new[nt.end():]
s = s[:a] + new + s[b:]
write(P, s)
print(f'{N}: WeightedRandomSelector.RandomMath.BuildCumulativeDistribution(float[]) sets the last element (1 placeholder replaced)')
