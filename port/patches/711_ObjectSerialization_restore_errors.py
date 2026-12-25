"""ObjectSerialization: RestoreObjects looks bodies up and reads profiles as the game does; the async restores log their catch (see port/REPAIRS.md #711).

RestoreObjects (v200609, 0x4f8dd00), affixments:
  * Each body's object comes from the inlined SaveStateContext.GetObjectFromIndex (0x4f8e850..0x4f8e874: a negative
    index, a missing array, an index past the end, or a null element all go to the NullReferenceException thrower at
    0x4f8ed68 before GetComponent). The recovered C# indexed the context's array directly, so a bad saved index threw
    IndexOutOfRangeException instead. The lookup now calls GetObjectFromIndex.
  * The body's Throwable is null-checked right after VirtualRigidbody.throwable (0x4f8e9d8) and before the multi-grab
    test (0x4f8e9dc); only the load of its multiGrabProfile is sunk into the multi-grab path (0x4f8e9e4). The original
    reads the profile for every body, so a body without a Throwable aborts the restore even for a plain affixment; the
    recovered C# read it only for multi-grab ones. The profile is read into a local before the test.
<RestoreObjectsAsync>d__6.MoveNext (0x4f8f52c) and <RestoreScene>d__7.MoveNext (0x4f8fd20): every landing pad of the
body reaches a catch of System.Exception inside the builder's own (type test 0x4f8fc1c / 0x4f90464), which logs one
error line with Debug.LogError (0x4f8fc68 / 0x4f904b0) and rethrows (0x4f8fc74 / 0x4f904bc) to the builder, which
sets the exception on the awaitable. The methods rebuilt by repairs 006c and 069 had no such catch, so a failed restore
did not write that line. Each body is wrapped in that try/catch (the body keeps its indentation; only the new lines
are tagged).

Found by shape: in RestoreObjects, the one GetComponent<VirtualRigidbody>() on an element of the context's
_serializedObjects and the one Throwable local whose multiGrabProfile is read first inside the IsMultiGrab test; the
two async methods by their signatures.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 711
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/Serialization/ObjectSerialization.cs'
if not os.path.exists(path(P)):
    print(f'{N}: ObjectSerialization not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
EOL = '\r\n' if '\r\n' in s else '\n'


def body(sig):
    ms = list(re.finditer(sig, s))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {sig} x{len(ms)} (expected 1)')
    a = ms[0].end() - 1
    return a, _block_end(s, a)


# RestoreObjects
a, b = body(r'public static GameObject\[\] RestoreObjects\(CompoundObjectState \w+, Vector3 \w+, Quaternion \w+\)\s*\{')
t = s[a:b]
ms = list(re.finditer(r'(?m)(?P<c>\w+)\._serializedObjects\[(?P<k>\w+\[\w+\])\]\.GetComponent<VirtualRigidbody>\(\);(?P<rest>[^\n]*?)(?P<eol>\r?\n)', t))
if len(ms) != 1:
    raise SystemExit(f'{N}: RestoreObjects: direct _serializedObjects lookup x{len(ms)} (expected 1)')
g = ms[0]
t = (t[:g.start()] + f'{g["c"]}.GetObjectFromIndex({g["k"]}).GetComponent<VirtualRigidbody>();{g["rest"]} {TAG}: GetObjectFromIndex, null past the end'
     + g['eol'] + t[g.end():])
rx = re.compile(r'(?m)^(?P<i>\t+)Throwable (?P<th>\w+) = \w+\[\w+\]\.throwable;(?P<eol>\r?\n)'
                r'(?P<test>\t+if \([^\n]*\.IsMultiGrab\b[^\n]*\)\r?\n\t+\{\r?\n)(?P<j>\t+)MultiGrabProfile (?P<p>\w+) = (?P=th)\.multiGrabProfile;\r?\n')
ms = list(rx.finditer(t))
if len(ms) != 1:
    raise SystemExit(f'{N}: RestoreObjects: Throwable profile read inside the multi-grab test x{len(ms)} (expected 1)')
g = ms[0]
var, eol = f'portProfile{N}', g['eol']
t = (t[:g.end('eol')]
     + f'{g["i"]}MultiGrabProfile {var} = {g["th"]}.multiGrabProfile; {TAG}: read (and null-checked) for every body{eol}'
     + g['test'] + f'{g["j"]}MultiGrabProfile {g["p"]} = {var}; {TAG}: the profile read above{eol}'
     + t[g.end():])
s = s[:a] + t + s[b:]


def wrap(sig, text, what):
    global s
    a, b = body(sig)
    open_eol = s.index('\n', a) + 1
    close_line = s.rindex('\n', a, b) + 1            # start of the line holding the method's closing brace
    ind = re.match(r'\t*', s[close_line:]).group(0) + '\t'
    head = f'{ind}try {TAG}: {what}{EOL}{ind}{{ {TAG}{EOL}'
    tail = (f'{ind}}} {TAG}{EOL}{ind}catch (Exception) {TAG}: logs, then passes the exception on{EOL}{ind}{{ {TAG}{EOL}'
            f'{ind}\tDebug.LogError("{text}"); {TAG}{EOL}{ind}\tthrow; {TAG}{EOL}{ind}}} {TAG}{EOL}')
    s = s[:open_eol] + head + s[open_eol:close_line] + tail + s[close_line:]


wrap(r'public static async Awaitable<GameObject\[\]> RestoreObjectsAsync\(CompoundObjectState \w+, Vector3 \w+, Quaternion \w+\)\s*\{',
     'Error when restoring objects, see next exception for details', "the body in the game's try/catch")
wrap(r'public static async Awaitable<GameObject\[\]> RestoreScene\(SavedSceneState \w+\)\s*\{',
     'Error when restoring scene, see next exception for details', "the body in the game's try/catch")
write(P, s)
print(f'{N}: ObjectSerialization: RestoreObjects lookup and profile read (2 sites), try/catch in RestoreObjectsAsync and RestoreScene (2)')
