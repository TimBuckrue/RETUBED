"""EventTracker.IsEventValid: empty identity data throws as in the game, and the dead foreign-exception path is gone (see port/REPAIRS.md #646).

Two sites of IsEventValid, read against the machine code (v200609, IsEventValid 0x4d0c028):
  * The SosigIdentity filter (objectType 1): after the null test of the additional data (0x4d0c798), the machine code
    compares the array's length with 1 (0x4d0c7a8) and, when it is empty, goes straight to the NullReferenceException
    thrower (0x4d0c7ac -> 0x4d0d42c): the identity found stays null and its Equals call faults. The recovered C# entered
    its loop and read element 0 first, throwing IndexOutOfRangeException instead. Both leave IsEventValid through the
    same handlers, so only the exception's type differs; a length test that throws NullReferenceException goes before
    the loop.
  * The outer catch of the filter loop: its non-managed path (selector other than 1, 0x4d0d7e4 / 0x4d0d7e8) only runs
    the list enumerator's cleanup and resumes unwinding (0x4d0d810, 0x4d0d818), which has no C# form; the recovered C#
    kept it as throwing placeholders behind a test of a local that is always 1. The test and the placeholders go; the
    catch keeps the exception and leaves the loop as before.
Found by shape inside IsEventValid: the identity loop's first read of the additional data (case 1, after its null
test), and the catch whose constant selector local guards the placeholders; exactly one each.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 646
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/EventTracker.cs'
if not os.path.exists(path(P)):
    print(f'{N}: EventTracker not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
ms = list(re.finditer(r'public unsafe bool IsEventValid\(EventType \w+, List<EventFilter> \w+, object \w+, bool \w+, object\[\] (?P<d>\w+)\)\s*\{', s))
if len(ms) != 1:
    raise SystemExit(f'{N}: IsEventValid(...) x{len(ms)} (expected 1)')
d = ms[0]['d']
a = ms[0].end() - 1
b = _block_end(s, a)

# 1. the identity filter: an empty array throws NullReferenceException before the loop
rx = re.compile(r'(?m)^(?P<c>\t+)case 1:\n(?P=c)\{\n'
                r'(?P<i>\t+)if \(' + d + r' == null\)\n(?P=i)\{\n(?P=i)\tcontinue;\n(?P=i)\}\n'
                r'(?P=i)long (?P<n>\w+) = 0L;\n'
                r'(?P<decl>(?:(?P=i)object \w+(?: = null)?;\n)+)'
                r'(?P=i)while \(true\)\n(?P=i)\{\n'
                r'(?P=i)\tobject \w+ = ' + d + r'\[(?P=n)\];\n')
cs = list(rx.finditer(s, a, b))
if len(cs) != 1:
    raise SystemExit(f'{N}: the identity filter loop x{len(cs)} (expected 1)')
x = cs[0]
i = x['i']
ins = (f"{i}if ({d}.Length < 1) {TAG}: an empty array goes to the NullReferenceException thrower (0x4d0c7ac)\n"
       f"{i}{{\n{i}\tthrow new NullReferenceException(); {TAG}\n{i}}}\n")
p = x.start('n') - len(f'{i}long ')
s = s[:p] + ins + s[p:]
b = _block_end(s, a)

# 2. the outer catch: the constant selector test and the placeholders after it
rx = re.compile(r'(?m)^(?P<i>\t+)catch \(Exception (?P<e>\w+)\)\n(?P=i)\{\n'
                r'(?P=i)\tlong (?P<k>\w+) = 1L;\n'
                r'(?P=i)\tif \(\(int\)(?P=k) == 1\)\n(?P=i)\t\{\n'
                r'(?P<keep>(?:(?P=i)\t\t[^\n]*\n)+?)'
                r'(?P=i)\t\}\n'
                r'(?P<ph>(?:(?P=i)\t[^\n]*__Rewind\.(?:Effect|Opaque)[^\n]*\n)+)'
                r'(?P=i)\treturn false;\n'
                r'(?P=i)\}\n')
cs = list(rx.finditer(s, a, b))
if len(cs) != 1:
    raise SystemExit(f'{N}: the catch with the foreign-exception placeholders x{len(cs)} (expected 1)')
x = cs[0]
if not x['keep'].rstrip().endswith('break;'):
    raise SystemExit(f'{N}: the catch does not end its managed path with a break')
i = x['i']
keep = ''.join(ln[1:] + '\n' for ln in x['keep'].rstrip('\n').split('\n'))   # one tab less: out of the removed if
new = (f"{i}catch (Exception {x['e']}) {TAG}: the selector is always 1 here; the foreign-exception placeholders are gone\n"
       f"{i}{{\n{keep}{i}}}\n")
s = s[:x.start()] + new + s[x.end():]
write(P, s)
print(f'{N}: EventTracker.IsEventValid - empty identity data throws NullReferenceException, catch placeholders removed (2 sites)')
