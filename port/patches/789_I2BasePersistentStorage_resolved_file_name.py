"""I2BasePersistentStorage: the file methods keep the resolved name in fileName and log it (see port/REPAIRS.md #789).

The machine code (v200609) of SaveFile (0x86c0890), LoadFile (0x86c0a04), DeleteFile (0x86c0b6c), and HasFile (0x86c0cc8)
assigns the UpdateFilename result back to the fileName parameter inside the try: the landing pad that covers the file
call takes the resolved name (0x86c08cc, 0x86c0a60, 0x86c0bbc, 0x86c0d14), the pad that covers UpdateFilename keeps the
argument, and the catch logs that name with the exception (0x86c0984, 0x86c0aec, 0x86c0c48, 0x86c0da0) before returning
false or null. The recovered C# kept the resolved name in a separate local in SaveFile and logged the bare argument,
and in the other three logged a throwing placeholder, so a failed load, delete, or file query with logging on threw
out of the catch instead of logging and returning. All four now assign fileName from UpdateFilename, use it for the
file call, and log it; the three note lines go. Found by shape: each method by its signature, its one UpdateFilename
call inside the try, and its one LogError.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 789
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'I2.Runtime/I2/Loc/I2BasePersistentStorage.cs'
if not os.path.exists(path(P)):
    print(f'{N}: I2BasePersistentStorage not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)

UPD = r'this\.UpdateFilename\((?P<t>\w+), (?P<f>\w+)\)'


def method(name, ret):
    m = re.search(r'public virtual ' + ret + r' ' + name + r'\(PersistentStorage\.eFileType \w+, string (?P<f>\w+),[^)]*\)\s*\{', s)
    if not m:
        raise SystemExit(f'{N}: {name} not found')
    return m['f'], m.end() - 1, _block_end(s, m.end() - 1)


def one(rx, body, what):
    ms = list(re.finditer(rx, body))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {what} x{len(ms)} (expected 1)')
    return ms[0]


def fix_log(body, f, name):
    lg = one(r'Debug\.LogError\("Error (?:saving|loading|deleting|requesting) file \'" \+ (?P<x>__Rewind\.Opaque<string>\("__undefined\(\)"\)|\w+) \+ "\'\\n" \+ \w+\);',
             body, f'{name} LogError')
    if lg['x'] != f and not lg['x'].startswith('__Rewind'):
        raise SystemExit(f'{N}: {name} logs {lg["x"]}')
    return body[:lg.start('x')] + f + body[lg.end('x'):lg.end()] + f' {TAG}: the resolved name' + body[lg.end():]


def drop_note(body, name):
    if '__Rewind.Opaque' in body:
        raise SystemExit(f'{N}: another placeholder is left in {name}')
    nt = one(r'(?m)^[ \t]*__Rewind\.Note\("[^"\n]*"\);[ \t]*\r?\n', body, f'{name} note')
    return body[:nt.start()] + body[nt.end():]


done = []
# SaveFile / LoadFile: string <local> = UpdateFilename(...); File.X(<local>, ...)
for name, ret, call, note in (('LoadFile', 'string', 'ReadAllText', True), ('SaveFile', 'bool', 'WriteAllText', False)):
    f, b0, b1 = method(name, ret)
    body = s[b0:b1]
    m = one(r'(?P<i>[ \t]*)string (?P<p>\w+) = ' + UPD + r';(?P<eol>\r?\n)(?P<j>[ \t]*)(?P<pre>(?:\w+ = )?File\.' + call + r'\()(?P=p)(?P<post>, [^\n]*\);)', body, f'{name} UpdateFilename')
    if m['f'] != f:
        raise SystemExit(f'{N}: {name} resolves {m["f"]}')
    rep = (f"{m['i']}{f} = this.UpdateFilename({m['t']}, {f}); {TAG}: the resolved name kept in {f}{m['eol']}"
           f"{m['j']}{m['pre']}{f}{m['post']} {TAG}")
    body = body[:m.start()] + rep + body[m.end():]
    body = fix_log(body, f, name)
    if note:
        body = drop_note(body, name)
    s = s[:b0] + body + s[b1:]
    done.append(name)
# DeleteFile / HasFile: File.X(UpdateFilename(...)) as one expression
for name, ret, call in (('HasFile', 'bool', 'Exists'), ('DeleteFile', 'bool', 'Delete')):
    f, b0, b1 = method(name, ret)
    body = s[b0:b1]
    m = one(r'(?P<i>[ \t]*)(?P<pre>(?:\w+ = )?File\.' + call + r'\()' + UPD + r'(?P<post>\);)(?P<eol>\r?\n)', body, f'{name} UpdateFilename')
    if m['f'] != f:
        raise SystemExit(f'{N}: {name} resolves {m["f"]}')
    rep = (f"{m['i']}{f} = this.UpdateFilename({m['t']}, {f}); {TAG}: the resolved name kept in {f}{m['eol']}"
           f"{m['i']}{m['pre']}{f}{m['post']} {TAG}{m['eol']}")
    body = body[:m.start()] + rep + body[m.end():]
    body = fix_log(body, f, name)
    body = drop_note(body, name)
    s = s[:b0] + body + s[b1:]
    done.append(name)
write(P, s)
print(f'{N}: I2BasePersistentStorage: {len(done)} methods keep and log the resolved name ({", ".join(done)})')
