"""Player: the _detected flag is volatile, and two iterators pass exceptions on with their stack trace (see port/REPAIRS.md #699).

1. GetEnglishUsername (v200609, 0x4d1d224) reads the static _detected (0x4d1d3a4, statics +0x1) and then calls the
   one-instruction barrier helper (0x4d1d3b0 -> dmb ish); DetectionLoop (0x4d1d3d0) calls it before the store
   (0x4d1d418, then 0x4d1d430). That is IL2CPP's volatile read and write. The C# field was a plain static bool; it is
   now volatile. The path only runs on Android, so the PC build does not reach it.
2. <GetAllStorables>d__235's IDisposable.Dispose (0x4d27490) runs <>m__Finally2 / <>m__Finally4 in a try whose
   handler runs <>m__Finally1 / <>m__Finally3 and passes the exception on as it is (0x4d275a4, Exception::Rethrow).
   <GetAllStoredItems>d__236.MoveNext's fault handler disposes and rethrows the same way (0x4d28988). The recovered
   C# threw the kept exception again with `throw`, which starts its stack trace anew; the throws now go through
   ExceptionDispatchInfo, which keeps it. Control flow and the exception object were already the same.

Found by shape: the field declaration of _detected; in each of the two iterator classes the one `throw <local>;` of a
caught exception (inside Dispose for d__235, inside MoveNext for d__236).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 699
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/Player.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Player not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)


def rethrow(s, cls, meth):
    m = re.search(r'private sealed class ' + cls + r' : [^{;]*\{', s)
    if not m:
        raise SystemExit(f'{N}: {cls} not found')
    a, b = m.end() - 1, _block_end(s, m.end() - 1)
    mm = re.compile(meth).search(s, a, b)
    if not mm:
        raise SystemExit(f'{N}: {cls}: the method not found')
    ma, mb = mm.end() - 1, _block_end(s, mm.end() - 1)
    caught = set(re.findall(r'(?P<k>\w+) = \w+;\s*\r?\n\s*goto \w+;', s[ma:mb]))
    rx = re.compile(r'(?m)^(?P<i>\t+)throw (?P<e>\w+);(?P<eol>\r?\n)')
    ms = [g for g in rx.finditer(s, ma, mb) if g['e'] in caught]
    if len(ms) != 1:
        raise SystemExit(f'{N}: {cls}: the throw of the kept exception x{len(ms)} (expected 1)')
    g = ms[0]
    return (s[:g.start()]
            + f"{g['i']}System.Runtime.ExceptionServices.ExceptionDispatchInfo.Capture({g['e']}).Throw(); {TAG}: rethrown with its stack trace kept{g['eol']}"
            + f"{g['i']}throw {g['e']}; {TAG}: never reached, the line above always throws{g['eol']}"
            + s[g.end():])


s = rethrow(s, r'CG_GetAllStoredItems_d__\d+', r'private (?:unsafe )?bool MoveNext\(\)\s*\{')
s = rethrow(s, r'CG_GetAllStorables_d__\d+', r'void IDisposable\.Dispose\(\)\s*\{')

ms = list(re.finditer(r'(?m)^(?P<i>\t+)private static bool _detected;(?P<eol>\r?\n)', s))
if len(ms) != 1:
    raise SystemExit(f'{N}: the _detected field x{len(ms)} (expected 1)')
g = ms[0]
s = s[:g.start()] + f"{g['i']}private static volatile bool _detected; {TAG}: read and written with barriers{g['eol']}" + s[g.end():]
write(P, s)
print(f'{N}: Player: _detected volatile, two iterator rethrows keep the stack trace (3 sites)')
