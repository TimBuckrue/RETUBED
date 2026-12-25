"""I2 ResourceManager.LoadFromResources<T>: the catch logs the path as it stands (see port/REPAIRS.md #862).

The machine code (v200609, the shared copy at 0x5255620, called from the shared GetAsset<T> at 0x525542c, which
LocalizationManager.RegisterSourceInResources calls at 0x86e146c) keeps the path in one register through the try. When
the path ends in "]" the register takes the part before "[" (the Substring at 0x52557b4, kept in x22 and moved back to
x20 at 0x5255824 and 0x52558ac), and every landing pad restores x20 from the place the path is held at that point
(0x52559e8 from x22 after the Substring, 0x52559d4 unchanged before it, 0x52559bc with null where the path itself is
null). The catch (0x5255a1c..0x5255b24, type Exception) passes that register as the second format argument of
Debug.LogErrorFormat, then returns null. Rewind could not follow the register across the landing pads and left a
placeholder there, so an exception inside the try (rare: a failing resource or bundle load) threw again from the catch
instead of being logged with null returned. The parameter now takes the shortened path where the machine code's
register does, and the catch logs the parameter; the note line goes. Found by shape inside LoadFromResources: the
Substring from 0 to the "[" index, and the one placeholder argument of LogErrorFormat.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 862
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'I2.Runtime/I2/Loc/ResourceManager.cs'
if not os.path.exists(path(P)):
    print(f'{N}: ResourceManager not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public T LoadFromResources<T>\(string (?P<p>\w+)\) where T : UnityEngine\.Object\s*\{', s)
if not m:
    raise SystemExit(f'{N}: LoadFromResources<T>(string) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
p = m['p']
sub = list(re.finditer(r'(?m)^(?P<i>\t+)(?P<t>\w+) = ' + re.escape(p) + r'\.Substring\(0, (?P<n>\w+)\);(?P<eol>\r?\n)', body))
if len(sub) != 1:
    raise SystemExit(f'{N}: the Substring before "[" x{len(sub)} (expected 1)')
g = sub[0]
body = body[:g.start()] + (f"{g['i']}{p} = {p}.Substring(0, {g['n']}); {TAG}: the path register takes the shortened path{g['eol']}"
                           f"{g['i']}{g['t']} = {p}; {TAG}{g['eol']}") + body[g.end():]
log = list(re.finditer(r'(?m)^(?P<pre>\t+Debug\.LogErrorFormat\("[^"\n]*", typeof\(T\), )__Rewind\.Opaque<object>\("__undefined\(\)"\)(?P<post>, \w+\.ToString\(\)\);)(?P<eol>\r?\n)', body))
if len(log) != 1:
    raise SystemExit(f'{N}: the LogErrorFormat placeholder x{len(log)} (expected 1)')
l = log[0]
body = body[:l.start()] + f"{l['pre']}{p}{l['post']} {TAG}: the path as it stands{l['eol']}" + body[l.end():]
notes = list(re.finditer(r'(?m)^\t+__Rewind\.Note\("[^\n]*\);\r?\n', body))
if len(notes) != 1 or body.count('__Rewind.') != 1:
    raise SystemExit(f'{N}: expected only the note line to be left')
body = body[:notes[0].start()] + body[notes[0].end():]
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: ResourceManager.LoadFromResources logs the path in its catch (1 placeholder replaced)')
