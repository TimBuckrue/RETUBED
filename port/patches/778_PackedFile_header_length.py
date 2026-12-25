"""PackedFile: a header shorter than five bytes throws IndexOutOfRangeException before the signature test (see port/REPAIRS.md #778).

The machine code (v200609) of both readers calls ReadBytes(5) and then tests the array's length against 4 once, before
any byte compare: TryGetFileEntries 0x4c11f24..0x4c11f2c and GetFileEntries 0x4c159c0..0x4c159c8 branch to the
IndexOutOfRangeException thrower (0x48acf44) when the header has fewer than five bytes; the signature compares follow
(0x4c11f30.., 0x4c159cc..). No handler in either method catches it: the landing pads only dispose the reader and the
stream and rethrow.
- TryGetFileEntries: repair 025's rewrite added a length test that returns false with no entries, so a content file
  under five bytes was logged and skipped where the Quest throws out of the content scan. The length test goes; the
  version byte is read into a local before the signature test, which throws as the Quest does.
- GetFileEntries: the C# compared byte by byte, so a header of one to four bytes whose first bytes did not match threw
  the signature exception instead of IndexOutOfRangeException. The version byte's read moves before the signature
  test. No caller in the game reaches this method.
Files of five bytes or more behave as before. Found by shape: in each method the ReadBytes(5) header, the signature
test of bytes 0 to 3, and the version byte.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 778
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong.Content.System/Footlong/Content/PackedFile.cs'
if not os.path.exists(path(P)):
    print(f'{N}: PackedFile not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)


def method(sig, what):
    m = re.search(sig, s)
    if not m:
        raise SystemExit(f'{N}: {what} not found')
    return m.end() - 1, _block_end(s, m.end() - 1)


def sigtest(h):
    return (h + r'\[0\] != 72 \|\| ' + h + r'\[1\] != 68 \|\| ' + h + r'\[2\] != 79 \|\| ' + h + r'\[3\] != 71')


# TryGetFileEntries: drop the length test, read the version byte first
a, b = method(r'public static bool TryGetFileEntries\(string \w+, out PackedFileEntry\[\] \w+\)\s*\{', 'TryGetFileEntries')
t = s[a:b]
ms = list(re.finditer(r'(?m)^(?P<i>\t+)byte\[\] (?P<h>\w+) = \w+\.ReadBytes\(5\);(?P<eol>\r?\n)', t))
if len(ms) != 1:
    raise SystemExit(f'{N}: the TryGetFileEntries header read x{len(ms)} (expected 1)')
h, i, eol = ms[0]['h'], ms[0]['i'], ms[0]['eol']
iff = list(re.finditer(r'(?m)^' + i + r'if \(' + h + r'\.Length < 5 \|\| (?P<sig>' + sigtest(h) + r') \|\| ' + h + r'\[4\] != 0\)(?P<eol>\r?\n)', t))
if len(iff) != 1:
    raise SystemExit(f'{N}: the TryGetFileEntries header test x{len(iff)} (expected 1)')
f = iff[0]
if f.start() != ms[0].end():
    raise SystemExit(f'{N}: the TryGetFileEntries header test does not follow the header read')
ver = f'port{N}Version'
if ver in s:
    raise SystemExit(f'{N}: the name {ver} is taken')
rep = (f'{i}byte {ver} = {h}[4]; {TAG}: a header under five bytes throws here, as the machine code{eol}'
       f"{i}if ({f['sig']} || {ver} != 0) {TAG}: no length test{eol}")
t = t[:f.start()] + rep + t[f.end():]
s = s[:a] + t + s[b:]

# GetFileEntries: the version byte's read moves before the signature test
a, b = method(r'public static PackedFileEntry\[\] GetFileEntries\(string \w+\)\s*\{', 'GetFileEntries')
t = s[a:b]
ms = list(re.finditer(r'(?m)^(?P<i>\t+)byte\[\] (?P<h>\w+) = \w+\.ReadBytes\(5\);(?P<eol>\r?\n)', t))
if len(ms) != 1:
    raise SystemExit(f'{N}: the GetFileEntries header read x{len(ms)} (expected 1)')
h, i, eol = ms[0]['h'], ms[0]['i'], ms[0]['eol']
iff = list(re.finditer(r'(?m)^' + i + r'if \(' + sigtest(h) + r'\)\r?\n', t))
vb = list(re.finditer(r'(?m)^' + i + r'byte (?P<v>\w+) = ' + h + r'\[4\];\r?\n', t))
if len(iff) != 1 or len(vb) != 1 or iff[0].start() != ms[0].end() or vb[0].start() < iff[0].end():
    raise SystemExit(f'{N}: the GetFileEntries signature test and version byte do not have the expected shape')
if t[iff[0].end():vb[0].start()].count('\n') > 6:
    raise SystemExit(f'{N}: the GetFileEntries version byte is not just after the signature test')
v = vb[0]
t = (t[:iff[0].start()]
     + f"{i}byte {v['v']} = {h}[4]; {TAG}: read before the signature test, a short header throws here{eol}"
     + t[iff[0].start():v.start()] + t[v.end():])
s = s[:a] + t + s[b:]
write(P, s)
print(f'{N}: PackedFile reads the fifth header byte before the signature test (TryGetFileEntries, GetFileEntries)')
