"""UnitySerializationUtility.DeserializeUnityObject: the prefab's own bytes are tested, and the byte path's cleanup is a finally (see port/REPAIRS.md #815).

1. DeserializeUnityObject(Object, ref SerializationData, DeserializationContext, bool, List): the machine code
   (v200609, 0x8c6505c) copies the prefab's SerializationData from the ISupportsPrefabSerialization getter into the
   local (0x8c65c04..0x8c65c24) and only then tests the local's SerializedBytes (0x8c65c20, 0x8c65c28), then its nodes,
   prefab modifications, and referenced objects; all four present deserializes from the prefab's data (0x8c65c4c..
   0x8c65c60). The recovered C# read the bytes from the local before the copy, while it was still default, so the
   test always failed and an object with legacy prefab serialization deserialized its own data as the prefab's,
   losing the prefab's base values. The read moves after the copy; found by shape: the one byte array local read from
   a SerializationData local right before that local is assigned.
2. DeserializeUnityObject(Object, ref byte[], ref List, DataFormat, DeserializationContext): the machine code
   (0x8c65fd8) ends its three nested protected regions (the reference resolver, the given context's reader, and the
   claimed context) as finally blocks: dispose through IDisposable, then rethrow the original exception with the
   rethrow helper (0x8c66a64, 0x8c66a74, 0x8c66aa8). The recovered C# caught each exception, disposed, and threw it
   again as a new throw, which resets its stack trace (only the text of an escaping exception's trace differed). Each
   catch, dispose, and rethrow becomes a try/finally with the same dispose; the stored exception locals and the flag
   that only ever said "no exception" go. Found by shape inside that overload: a catch that stores the exception and
   jumps to a label whose block disposes the reader, and two catches that store the exception followed by a dispose
   and a test of the stored exception.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 815
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Sirenix.Serialization/Sirenix/Serialization/UnitySerializationUtility.cs'
if not os.path.exists(path(P)):
    print(f'{N}: UnitySerializationUtility not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)

# 1. the prefab data's bytes are read after the copy
m = re.search(r'private static void DeserializeUnityObject\(UnityEngine\.Object \w+, ref SerializationData \w+, DeserializationContext \w+, bool \w+, List<UnityEngine\.Object> \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: DeserializeUnityObject(Object, ref SerializationData, context, bool, List) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)byte\[\] (?P<b>\w+) = (?P<sd>\w+)\.SerializedBytes;(?P<eol>\r?\n)(?P=i)(?P=sd) = (?P<src>\w+);\r?\n')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the bytes read before the prefab data copy x{len(ms)} (expected 1)')
x = ms[0]
i, eol = x['i'], x['eol']
new = (f"{i}{x['sd']} = {x['src']}; {TAG}: the prefab's data is copied first{eol}"
       f"{i}byte[] {x['b']} = {x['sd']}.SerializedBytes; {TAG}: then its bytes are tested, as in the game{eol}")
s = s[:x.start()] + new + s[x.end():]

# 2. the byte overload's three protected regions are finally blocks
m = re.search(r'public static void DeserializeUnityObject\(UnityEngine\.Object \w+, ref byte\[\] \w+, ref List<UnityEngine\.Object> \w+, DataFormat \w+, DeserializationContext \w+ = null\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: DeserializeUnityObject(Object, ref byte[], ref List, DataFormat, context) not found')
a = m.end() - 1
e = _block_end(s, a)
body = s[a:e]
NL = r'\r?\n'

# 2a. the given context's reader: catch, store, jump to the dispose block
rc = re.compile(r'(?m)^(?P<i>\t+)catch \(Exception (?P<e>\w+)\)' + NL + r'(?P=i)\{' + NL
                + r'(?P=i)\t(?P<x2>\w+) = (?P=e);' + NL + r'(?P=i)\t(?P<x4>\w+) = (?P=e);' + NL
                + r'(?P=i)\t(?P<n>\w+) = 1;' + NL + r'(?P=i)\tgoto (?P<L>\w+);' + NL + r'(?P=i)\}' + NL
                + r'(?P=i)(?P=x4) = null;' + NL + r'(?P=i)(?P=n) = 0;' + NL + r'(?P=i)goto (?P=L);(?P<eol>\r?\n)')
ms = list(rc.finditer(body))
if len(ms) != 1:
    raise SystemExit(f'{N}: the reader catch of the given context x{len(ms)} (expected 1)')
c = ms[0]
x2, x4, n, L = c['x2'], c['x4'], c['n'], c['L']
rl = re.compile(r'(?m)^(?P<j>\t+)' + L + r':' + NL + r'(?P=j)(?P<r>\w+)\?\.Dispose\(\);' + NL
                + r'(?P=j)if \(' + x4 + r' != null\)' + NL + r'(?P=j)\{' + NL + r'(?P=j)\tthrow ' + x4 + r';' + NL
                + r'(?P=j)\}' + NL + r'(?P=j)if \(' + n + r' != 0\)' + NL + r'(?P=j)\{' + NL
                + r'(?P=j)\tgoto (?P<L2>\w+);' + NL + r'(?P=j)\}' + NL + r'(?P=j)goto (?P<end>\w+);\r?\n')
ls = list(rl.finditer(body))
if len(ls) != 1:
    raise SystemExit(f'{N}: the reader dispose block x{len(ls)} (expected 1)')
l = ls[0]
if l.start() < c.end():
    raise SystemExit(f'{N}: the reader dispose block lies before its catch')
i, eol = c['i'], c['eol']
fin = (f"{i}finally {TAG}: the reader's using, a finally as in the game{eol}"
       f"{i}{{{eol}"
       f"{i}\t{l['r']}?.Dispose(); {TAG}{eol}"
       f"{i}}}{eol}"
       f"{i}goto {l['end']}; {TAG}{eol}")
body = body[:c.start()] + fin + body[c.end():l.start()] + body[l.end():]

# 2b. the claimed context: catch, store, dispose, rethrow when stored
rf = re.compile(r'(?m)^(?P<i>\t+)catch \(Exception (?P<e>\w+)\)' + NL + r'(?P=i)\{' + NL
                + r'(?P=i)\t' + x2 + r' = (?P=e);' + NL + r'(?P=i)\}' + NL
                + r'(?P=i)\(\(IDisposable\)(?P<c>\w+)\)\?\.Dispose\(\);' + NL
                + r'(?P=i)if \(' + x2 + r' != null\)' + NL + r'(?P=i)\{' + NL + r'(?P=i)\tthrow ' + x2 + r';' + NL
                + r'(?P=i)\}(?P<eol>\r?\n)')
ms = list(rf.finditer(body))
if len(ms) != 1:
    raise SystemExit(f'{N}: the claimed context catch x{len(ms)} (expected 1)')
c = ms[0]
i, eol = c['i'], c['eol']
fin = (f"{i}finally {TAG}: the claimed context's using, a finally as in the game{eol}"
       f"{i}{{{eol}"
       f"{i}\t((IDisposable){c['c']})?.Dispose(); {TAG}{eol}"
       f"{i}}}{eol}")
body = body[:c.start()] + fin + body[c.end():]

# 2c. the reference resolver: catch, store, dispose, return or rethrow
ro = re.compile(r'(?m)^(?P<i>\t+)catch \(Exception (?P<e>\w+)\)' + NL + r'(?P=i)\{' + NL
                + r'(?P=i)\t(?P<x>\w+) = (?P=e);' + NL + r'(?P=i)\}' + NL
                + r'(?P=i)\(\(IDisposable\)(?P<c>\w+)\)\?\.Dispose\(\);' + NL
                + r'(?P=i)if \((?P=x) == null\)' + NL + r'(?P=i)\{' + NL + r'(?P=i)\treturn;' + NL + r'(?P=i)\}' + NL
                + r'(?P=i)throw (?P=x);(?P<eol>\r?\n)')
ms = list(ro.finditer(body))
if len(ms) != 1:
    raise SystemExit(f'{N}: the reference resolver catch x{len(ms)} (expected 1)')
c = ms[0]
x = c['x']
i, eol = c['i'], c['eol']
fin = (f"{i}finally {TAG}: the reference resolver's using, a finally as in the game{eol}"
       f"{i}{{{eol}"
       f"{i}\t((IDisposable){c['c']})?.Dispose(); {TAG}{eol}"
       f"{i}}}{eol}"
       f"{i}return; {TAG}{eol}")
body = body[:c.start()] + fin + body[c.end():]

# 2d. the stored exception locals and the flag go
for rxs, want, what in ((r'(?m)^\t+Exception ' + x + r' = null;\r?\n', 1, 'the resolver exception local'),
                        (r'(?m)^\t+' + x2 + r' = null;\r?\n', 2, 'the stored exception resets'),
                        (r'(?m)^\t+Exception ' + x2 + r';\r?\n', 1, 'the stored exception local'),
                        (r'(?m)^\t+Exception ' + x4 + r';\r?\n', 1, 'the reader exception local'),
                        (r'(?m)^\t+int ' + n + r';\r?\n', 1, 'the flag local')):
    got = len(re.findall(rxs, body))
    if got != want:
        raise SystemExit(f'{N}: {what} x{got} (expected {want})')
    body = re.sub(rxs, '', body)
for name in (x, x2, x4, n):
    if re.search(r'\b' + name + r'\b', body):
        raise SystemExit(f'{N}: {name} is still used after the rewrite')
s = s[:a] + body + s[e:]
write(P, s)
print(f'{N}: UnitySerializationUtility.DeserializeUnityObject tests the prefab data after the copy (1 site) and ends the byte path\'s three regions with finally (3 sites)')
