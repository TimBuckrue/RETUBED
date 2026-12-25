"""SL_Manager.Start: the unreachable interface-dispatch search is removed and the settings singleton is read once (see port/REPAIRS.md #843).

The machine code (v200609, Start 0x4d4c4c8) fetches the lesson save component with one generic interface call on the
current save profile (the inline interface-offset scan 0x4d4c5d4..0x4d4c620, the slow path 0x48e7194, the generic
virtual method lookup 0x48ace0c, the call 0x4d4c644) and stores the result in SaveData (+0x158). Repair 087 already
turned that into the plain GetOrCreateComponent call and made the decompiler's search loop unreachable behind a
constant condition, so its placeholders never ran; a census still counted them as live. This patch removes the dead
loop, its slow-path label, the two locals only it used, and the method's not-recovered note. No behavior changes.

In the same method (0x4d4c71c..0x4d4c7bc) and in OnDestroy (0x4d4c948..0x4d4c9e8) the machine code calls the settings
singleton's getter once, keeps the instance in a register, reads OnSettingsChanged (+0x40) from it, and stores the
combined (or removed) delegate back through the same register. The recovered C# called the getter again for the
store. The getter returns the cached instance after its first call, so a player saw no difference; the instance is now
read once into a local, as in the machine code.

Found by shape: the methods by signature, the one repair-087 constant-condition search in Start with its while loop,
its slow-path label block and the labels it jumps to, and in each method the three uses of the settings singleton's
OnSettingsChanged.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 843
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/SL_Manager.cs'
if not os.path.exists(path(P)):
    print(f'{N}: SL_Manager not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
EOL = '\r\n' if '\r\n' in s else '\n'

DISPATCH = re.compile(r'(?m)^(?P<i>\t+)if \(true\) /\* REPAIRED \(port/REPAIRS\.md #087\): interface-dispatch search \*/\r?\n'
                      r'\t+\{\r?\n\t+goto (?P<slow>IL_\w+);\r?\n\t+\}\r?\n')


def strip_dead_dispatch(body, what):
    """Remove repair 087's unreachable search loop, its slow-path block, its labels, its locals, and the note."""
    ms = list(DISPATCH.finditer(body))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {what}: the repair-087 search x{len(ms)} (expected 1)')
    m = ms[0]
    w = re.compile(r'while \(true\)\s*\{').search(body, m.end())
    if not w or body.count('\n', m.end(), w.start()) > 3:
        raise SystemExit(f'{N}: {what}: no search loop right after the constant condition')
    we = _block_end(body, w.end() - 1)
    g = re.compile(r'[ \t]*\r?\n[ \t]*goto (?P<main>IL_\w+);\r?\n').match(body, we)
    if not g:
        raise SystemExit(f'{N}: {what}: no jump to the call after the search loop')
    slow, main = m['slow'], g['main']
    if '__Rewind.Opaque' not in body[m.end():g.end()]:
        raise SystemExit(f'{N}: {what}: the search loop holds no placeholder')
    body = (body[:m.start()] + f"{m['i']}{TAG}: unreachable interface-dispatch search removed, the call below is the dispatch{EOL}"
            + body[g.end():])
    sp = re.compile(rf'(?m)^\t+{slow}:\r?\n\t+long (?P<z>\w+) = 0L; // REPAIRED \(port/REPAIRS\.md #087\): interface-dispatch slow path\r?\n'
                    rf'\t+(?P<b>\w+) = (?P=z);\r?\n\t+goto {main};\r?\n')
    sps = list(sp.finditer(body))
    if len(sps) != 1:
        raise SystemExit(f'{N}: {what}: the slow-path block x{len(sps)} (expected 1)')
    used = sps[0]['b']
    body = body[:sps[0].start()] + body[sps[0].end():]
    labs = list(re.finditer(rf'(?m)^\t+{main}:\r?\n', body))
    if len(labs) != 1:
        raise SystemExit(f'{N}: {what}: the label {main} x{len(labs)} (expected 1)')
    body = body[:labs[0].start()] + body[labs[0].end():]
    if re.search(rf'\b(?:{slow}|{main})\b', body):
        raise SystemExit(f'{N}: {what}: another jump to {slow} or {main} is left')
    ds = list(re.finditer(r'(?m)^\t+long (?P<a>\w+) = 0L;\r?\n\t+long (?P<b>\w+) = 0L;\r?\n', body))
    if len(ds) != 1 or ds[0]['b'] != used:
        raise SystemExit(f'{N}: {what}: the search locals not found as expected')
    a, b = ds[0]['a'], ds[0]['b']
    body = body[:ds[0].start()] + body[ds[0].end():]
    if re.search(rf'\b(?:{a}|{b})\b', body):
        raise SystemExit(f'{N}: {what}: {a} or {b} is still used')
    ns = list(re.finditer(r'(?m)^\t+__Rewind\.Note\("[^"\r\n]*"\);\r?\n', body))
    if len(ns) != 1:
        raise SystemExit(f'{N}: {what}: the not-recovered note x{len(ns)} (expected 1)')
    body = body[:ns[0].start()] + body[ns[0].end():]
    if '__Rewind.' in body:
        raise SystemExit(f'{N}: {what}: a placeholder is left')
    return body


def settings_once(body, what):
    """Read the settings singleton once into a local and use it for the read and both stores of OnSettingsChanged."""
    uses = list(re.finditer(r'Singleton<(?P<t>[\w.]*Settings)>\.I\.OnSettingsChanged', body))
    if len(uses) != 3:
        raise SystemExit(f'{N}: {what}: the settings singleton x{len(uses)} (expected 3)')
    t = uses[0]['t']
    first = re.compile(r'(?m)^(?P<i>\t+)Action \w+ = Singleton<[\w.]*Settings>\.I\.OnSettingsChanged;').search(body)
    if not first or first.start() > uses[0].start():
        raise SystemExit(f'{N}: {what}: the read of OnSettingsChanged is not first')
    loc = f'portSettings{N}'
    out, last = [], 0
    for u in uses:
        out.append(body[last:u.start()])
        out.append(f'{loc}.OnSettingsChanged')
        eol = body.find('\n', u.end())
        out.append(body[u.end():eol].rstrip('\r') + f' {TAG}: the instance read once')
        last = eol - (1 if body[eol - 1] == '\r' else 0)
    out.append(body[last:])
    body = ''.join(out)
    first = re.compile(r'(?m)^(?P<i>\t+)Action \w+ = ' + loc + r'\.OnSettingsChanged; //').search(body)
    body = body[:first.start()] + f"{first['i']}{t} {loc} = Singleton<{t}>.I; {TAG}: get_I called once{EOL}" + body[first.start():]
    return body


def method(s, sig, what):
    mm = list(re.finditer(sig, s))
    if len(mm) != 1:
        raise SystemExit(f'{N}: {what} x{len(mm)} (expected 1)')
    b0 = mm[0].end() - 1
    return b0, _block_end(s, b0)


b0, b1 = method(s, r'private void Start\(\)\s*\{', 'SL_Manager.Start')
body = settings_once(strip_dead_dispatch(s[b0:b1], 'Start'), 'Start')
s = s[:b0] + body + s[b1:]
b0, b1 = method(s, r'private void OnDestroy\(\)\s*\{', 'SL_Manager.OnDestroy')
s = s[:b0] + settings_once(s[b0:b1], 'OnDestroy') + s[b1:]
write(P, s)
print(f'{N}: SL_Manager.Start without the dead dispatch search; Start and OnDestroy read the settings singleton once (2 methods)')
