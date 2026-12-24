"""WearableSlot: Storable.RemovedFromStorage inlined, the event raised from outside its class (see port/REPAIRS.md
#584). Compile error CS0079 in game build v200609; the same repair #069 makes in Pocket.

IL2CPP inlined Storable.RemovedFromStorage(IStorage) (`m_OnRemovedFromStorage?.Invoke(storage)`) into the slot's
remove path: Rewind wrote it as a read of the event, a null test, and a call, which C# allows only inside Storable. The
v200609 decompile of WearableSlot shows the inlined form (`Storable.StorageEvent e = <storable>.OnRemovedFromStorage;
if (e != null) { e(this); <next> = storage.storable; } else { <next> = <storable>; }`): it becomes the call of the
method itself and the re-read of the slot's storable (which is the same storable when no handler ran). Found by shape;
the file must have exactly one.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 584
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/WearableSlot.cs'
if not os.path.exists(path('Footlong')):
    print(f'{N}: Footlong not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
rx = re.compile(r'(?m)^(?P<i>\t+)Storable\.StorageEvent (?P<e>\w+) = (?P<s>\w+)\.OnRemovedFromStorage;\r?\n'
                r'(?P=i)Storable (?P<n>\w+);\r?\n'
                r'(?P=i)if \((?P=e) != null\)\r?\n(?P=i)\{\r?\n'
                r'(?P=i)\t(?P=e)\(this\);\r?\n'
                r'(?P=i)\t(?P=n) = storage\.storable;\r?\n'
                r'(?P=i)\}\r?\n(?P=i)else\r?\n(?P=i)\{\r?\n'
                r'(?P=i)\t(?P=n) = (?P=s);\r?\n'
                r'(?P=i)\}\r?\n')
ms = list(rx.finditer(s))
if len(ms) != 1:
    raise SystemExit(f'{N}: the inlined RemovedFromStorage x{len(ms)} (expected 1)')
m = ms[0]
i = m['i']
new = (f'{i}{m["s"]}.RemovedFromStorage(this); {TAG}: Storable.RemovedFromStorage inlined (raised the event from outside its class)\n'
       f'{i}Storable {m["n"]} = storage.storable;\n')
write(P, s[:m.start()] + new + s[m.end():])
print(f'{N}: WearableSlot calls Storable.RemovedFromStorage')
