"""WeakSerializableFormatter constructor lambda: the uninitialized object is cast to ISerializable (see port/REPAIRS.md #822).

The machine code (v200609, the constructor's lambda <.ctor>b__0 0x8c38464) passes the non-null result of
FormatterServices.GetUninitializedObject to the instance-of helper with the ISerializable class (0x8c38514) and sends
a null answer to the invalid cast thrower (0x8c3851c..0x8c38528) before the constructor is invoked: a cast. The
recovered C# used a type test, which would go on and invoke the constructor on null. The formatter is only built for
ISerializable types, so no player could see it. The test becomes the cast; found by shape inside the constructor
WeakSerializableFormatter(Type): the one ISerializable local set from a type test of the uninitialized object.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 822
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Sirenix.Serialization/Sirenix/Serialization/WeakSerializableFormatter.cs'
if not os.path.exists(path(P)):
    print(f'{N}: WeakSerializableFormatter not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'public WeakSerializableFormatter\(Type \w+\)[^{]*\{', s)
if not m:
    raise SystemExit(f'{N}: the constructor WeakSerializableFormatter(Type) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rx = re.compile(r'(?m)^(?P<i>\t+)ISerializable (?P<l>\w+) = (?P<o>\w+) as ISerializable;(?P<eol>\r?\n)')
ms = list(rx.finditer(s, a, b))
if len(ms) != 1:
    raise SystemExit(f'{N}: the type test of the uninitialized object x{len(ms)} (expected 1)')
x = ms[0]
new = f"{x['i']}ISerializable {x['l']} = (ISerializable){x['o']}; {TAG}: a cast, as in the game{x['eol']}"
write(P, s[:x.start()] + new + s[x.end():])
print(f'{N}: WeakSerializableFormatter constructor lambda casts the uninitialized object (1 site)')
