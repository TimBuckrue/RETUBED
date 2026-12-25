"""StringPluginExtensions.ScrambleChars: one random index per element, a true swap (see port/REPAIRS.md #626).

The machine code (v200609, ScrambleChars 0x4b66660) saves chars[i] (0x4b6669c), calls UnityEngine.Random.Range(i,
length) once (0x4b666ac, the only call in the loop), forms the address of chars[r] (0x4b666c8), stores chars[r] into
chars[i] (0x4b666cc..0x4b666d0), and stores the saved char into chars[r] through the same address (0x4b666dc). The
recovered C# drew a second, independent index for the second store, so the scramble alphabets got duplicated and lost
characters and the shared UnityEngine.Random state advanced twice as far while the class initialized (only when a
string tween uses a scramble mode). The index is drawn once into a local and used for both stores. Found by shape: the
two element stores indexed by Random.Range of the same loop counter and length inside ScrambleChars.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 626
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'DOTween/DG/Tweening/Plugins/StringPluginExtensions.cs'
if not os.path.exists(path(P)):
    print(f'{N}: StringPluginExtensions not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'internal static void ScrambleChars\(this char\[\] (?P<c>\w+)\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: ScrambleChars(char[]) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
c = m['c']
first = list(re.compile(r'(?m)^(?P<i>\t+)' + c + r'\[(?P<k>\w+)\] = ' + c + r'\[(?P<r>Random\.Range\(\(int\)(?P=k), \w+\))\];(?P<eol>\r?\n)').finditer(s, a, b))
if len(first) != 1:
    raise SystemExit(f'{N}: the first store chars[i] = chars[Range] x{len(first)} (expected 1)')
f = first[0]
second = list(re.compile(r'(?m)^(?P<i>\t+)' + c + r'\[' + re.escape(f['r']) + r'\] = (?P<v>\w+);(?P<eol>\r?\n)').finditer(s, f.end(), b))
if len(second) != 1:
    raise SystemExit(f'{N}: the second store chars[Range] = saved x{len(second)} (expected 1)')
g = second[0]
if s.count('\n', f.end(), g.start()) > 3:
    raise SystemExit(f'{N}: the two stores are not next to each other')
var = f'portIndex{N}'
i, eol = f['i'], f['eol']
s2 = (s[:f.start()]
      + f"{i}int {var} = {f['r']}; {TAG}: one draw per element{eol}"
      + f"{i}{c}[{f['k']}] = {c}[{var}]; {TAG}: the drawn index{eol}"
      + s[f.end():g.start()]
      + f"{g['i']}{c}[{var}] = {g['v']}; {TAG}: the same index, a swap{g['eol']}"
      + s[g.end():])
write(P, s2)
print(f'{N}: StringPluginExtensions.ScrambleChars swaps with one random index (2 stores)')
