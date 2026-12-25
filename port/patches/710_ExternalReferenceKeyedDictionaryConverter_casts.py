"""ExternalReferenceKeyedDictionaryConverter: the dictionary casts are casts, and Current is read once per entry (see port/REPAIRS.md #710).

WriteJson (v200609, 0x4f8a37c) casts the value to IDictionary with castclass after WriteStartObject (IsInst at
0x4f8a428 and again at 0x4f8a43c, each failing to the InvalidCastException thrower at 0x4f8a738 / 0x4f8a744), and
ReadJson (0x4f8a7b8) does the same for the existing value (IsInst 0x4f8a8a4, thrower 0x4f8aa14) and for the
dictionary Activator creates (IsInst 0x4f8aa00, same thrower). The recovered C# used `as` in all three places, so a
value that is not a non-generic IDictionary gave a NullReferenceException a line later (or, for an empty object on
the created path, a null result) where the game throws InvalidCastException. The three are casts now.

WriteJson also reads the enumerator's Current once per entry (one interface call, slot 1, at 0x4f8a5c4..0x4f8a5cc)
and takes both the key (0x4f8a5f4) and the value (0x4f8a614) from that one unboxed DictionaryEntry; the recovered C#
called Current twice per entry. The entry is read once into a local and both come from it.

Found by shape: the `IDictionary d = x as IDictionary;` lines (one in WriteJson, two in ReadJson), and in WriteJson
the value read from one Current followed by the property name written from the key of a second Current.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 710
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/Serialization/ExternalReferenceKeyedDictionaryConverter.cs'
if not os.path.exists(path(P)):
    print(f'{N}: ExternalReferenceKeyedDictionaryConverter not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
AS = re.compile(r'IDictionary (?P<d>\w+) = (?P<v>\w+) as IDictionary;')


def body(sig):
    ms = list(re.finditer(sig, s))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {sig} x{len(ms)} (expected 1)')
    a = ms[0].end() - 1
    return a, _block_end(s, a)


def casts(t, want, where):
    ms = list(AS.finditer(t))
    if len(ms) != want:
        raise SystemExit(f'{N}: {where}: `as IDictionary` x{len(ms)} (expected {want})')
    for g in reversed(ms):
        t = t[:g.start()] + f'IDictionary {g["d"]} = (IDictionary){g["v"]}; {TAG}: castclass' + t[g.end():]
    return t


a, b = body(r'public override void WriteJson\(JsonWriter \w+, object \w+, JsonSerializer \w+\)\s*\{')
t = s[a:b]
rx = re.compile(r'(?m)^(?P<i>\t+)object (?P<v>\w+) = \(\(DictionaryEntry\)(?P<e>\w+)\.Current\)\.Value;\r?\n'
                r'\t+(?P<w>\w+)\.WritePropertyName\(\(\(ExternalReference\)\(\(DictionaryEntry\)(?P=e)\.Current\)\.Key\)\.RefId\);(?P<eol>\r?\n)')
ms = list(rx.finditer(t))
if len(ms) != 1:
    raise SystemExit(f'{N}: WriteJson: the two Current reads per entry x{len(ms)} (expected 1)')
g = ms[0]
i, eol, var = g['i'], g['eol'], f'portEntry{N}'
t = (t[:g.start()]
     + f'{i}DictionaryEntry {var} = (DictionaryEntry){g["e"]}.Current; {TAG}: Current read once per entry{eol}'
     + f'{i}object {g["v"]} = {var}.Value; {TAG}: from the same entry{eol}'
     + f'{i}{g["w"]}.WritePropertyName(((ExternalReference){var}.Key).RefId); {TAG}: from the same entry{eol}'
     + t[g.end():])
t = casts(t, 1, 'WriteJson')
s = s[:a] + t + s[b:]

a, b = body(r'public override object ReadJson\(JsonReader \w+, Type \w+, object \w+, JsonSerializer \w+\)\s*\{')
s = s[:a] + casts(s[a:b], 2, 'ReadJson') + s[b:]
write(P, s)
print(f'{N}: ExternalReferenceKeyedDictionaryConverter: 3 casts, Current read once per entry (1 site)')
