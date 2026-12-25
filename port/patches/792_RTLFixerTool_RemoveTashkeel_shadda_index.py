"""RTLFixerTool.RemoveTashkeel: a shadda after a fatha, damma, or kasra combines with that mark (see port/REPAIRS.md #792).

The machine code (v200609, RemoveTashkeel 0x86eba74) sets w22 to the previous mark's index (0x86ebcf8, num2 - 1) when it
meets a shadda, tests that entry for fatha, damma, and kasra (0x86ebd20, 0x86ebe14, 0x86ebe54), and writes the
combined mark (0xFC60, 0xFC61, 0xFC62) into that same entry (0x86ebd2c..0x86ebd3c, 0x86ebe24..0x86ebe30,
0x86ebc98..0x86ebcb0, the store at 0x86ebe34). The recovered C# jumped to the labels shared with the fatha, damma, and
kasra branches, which index with those branches' own locals, so in the shadda branch they held a stale index and
another entry was changed. The shadda branch now sets each label's index local to its own index before the jump.
FixLine, the only caller, is still the stub of repair 102, so this is not reached in the game today. Found by shape:
the shadda branch's three gotos after the tests of the entry at its index, and the index local each label reads.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 792
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'I2.Runtime/I2/Loc/RTLFixerTool.cs'
if not os.path.exists(path(P)):
    print(f'{N}: RTLFixerTool not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'internal static string RemoveTashkeel\(string \w+, out List<TashkeelLocation> \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: RemoveTashkeel not found')
b0 = m.end() - 1
b1 = _block_end(s, b0)
body = s[b0:b1]
sh = list(re.finditer(r'int (?P<k>\w+) = (?P<n>\w+) \+ -1;\r?\n[ \t]*if \((?P=n) >= 1\)', body))
if len(sh) != 1:
    raise SystemExit(f'{N}: the shadda index x{len(sh)} (expected 1)')
k = sh[0]['k']
end = body.find("new TashkeelLocation('\\u0651'", sh[0].end())
if end < 0:
    raise SystemExit(f'{N}: the end of the shadda branch not found')
w = body[sh[0].end():end]
gotos = list(re.finditer(r"(?P<lead>\w+\[" + re.escape(k) + r"\]\.tashkeel == '\\u06(?P<c>4e|4f|50)'\)\r?\n[ \t]*\{\r?\n(?:[ \t]*\w+ = \w+;\r?\n)?)(?P<i>[ \t]*)goto (?P<L>IL_\w+);(?P<eol>\r?\n)", w))
if len(gotos) != 3:
    raise SystemExit(f'{N}: shadda gotos x{len(gotos)} (expected 3)')
for g in reversed(gotos):
    L = g['L']
    lab = list(re.finditer(r'(?m)^[ \t]*' + L + r':\r?\n[ \t]*TashkeelLocation \w+ = \w+\[(?P<x>\w+)\];', body))
    if len(lab) != 1:
        raise SystemExit(f'{N}: label {L} x{len(lab)} (expected 1)')
    x = lab[0]['x']
    if x == k:
        raise SystemExit(f'{N}: {L} already reads {k}')
    ins = f"{g['i']}{x} = {k}; {TAG}: the entry just tested{g['eol']}"
    w = w[:g.start('i')] + ins + w[g.start('i'):]
body = body[:sh[0].end()] + w + body[end:]
s = s[:b0] + body + s[b1:]
write(P, s)
print(f'{N}: RTLFixerTool.RemoveTashkeel: 3 shadda jumps use the tested index')
