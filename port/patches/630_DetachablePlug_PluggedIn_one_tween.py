"""DetachablePlug.PluggedIn: one rotate tween, whose onComplete gets the plug-in callback (see port/REPAIRS.md #630).

The machine code (v200609, PluggedIn 0x4c52950) makes one DORotate (0x4c52ef8) and one SetId (0x4c52f04), reads that
tween's onComplete (0x4c52f20), combines it with the new callback (0x4c52f4c), and stores the result back through the
same address (0x4c52f68, or null at 0x4c52f80): a compound += on one tween. The recovered C# evaluated the DORotate and
SetId chain again for the store, so every plug-in started two rotate tweens with the same id on the plug, and only
the second carried the callback that locks the joint, enables the interaction, and turns gravity back on. The chain
is now evaluated once into a local, and the read and both stores use it. Found by shape: the onComplete read of a
DORotate(...).SetId(...) chain in PluggedIn and the two stores through the same chain text.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 630
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/DetachablePlug.cs'
if not os.path.exists(path(P)):
    print(f'{N}: DetachablePlug not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public void PluggedIn\([^)]*\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: PluggedIn not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rd = list(re.compile(r'(?m)^(?P<i>\t+)TweenCallback (?P<v>\w+) = (?P<chain>\w+\.DORotate\(\w+, [0-9.]+f\)\.SetId\("\w+"\))\.onComplete;(?P<eol>\r?\n)').finditer(s, a, b))
if len(rd) != 1:
    raise SystemExit(f'{N}: the onComplete read of the DORotate chain x{len(rd)} (expected 1)')
rd = rd[0]
chain = rd['chain']
st = list(re.compile(r'(?m)^(?P<i>\t+)' + re.escape(chain) + r'\.onComplete = (?P<v>[^;\n]+);(?P<eol>\r?\n)').finditer(s, rd.end(), b))
if len(st) != 2:
    raise SystemExit(f'{N}: the onComplete stores through the same chain x{len(st)} (expected 2)')
var = f'portTween{N}'
out = s[:rd.start()]
out += f"{rd['i']}var {var} = {chain}; {TAG}: one tween{rd['eol']}"
out += f"{rd['i']}TweenCallback {rd['v']} = {var}.onComplete; {TAG}: read from that tween{rd['eol']}"
pos = rd.end()
for x in st:
    out += s[pos:x.start()] + f"{x['i']}{var}.onComplete = {x['v']}; {TAG}: stored on the same tween{x['eol']}"
    pos = x.end()
out += s[pos:]
write(P, out)
print(f'{N}: DetachablePlug.PluggedIn makes one rotate tween (1 read, 2 stores)')
