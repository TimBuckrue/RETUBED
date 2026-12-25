"""Challenge_Manager.GetChallengeScore, ClearProgress, IsChallengeComplete, LoadDefinitions, LoadChallenge: the unreachable interface-dispatch searches are removed (see port/REPAIRS.md #844).

The machine code (v200609) fetches the challenges save component with one generic interface call on the current save
profile in each of the three methods: GetChallengeScore 0x4c247c4 (interface-offset scan 0x4c248f0..0x4c2493c, slow
path 0x48e7194, generic virtual method lookup 0x4c24948, call 0x4c24960, then Scores +0x28 and GetValueOrDefault),
ClearProgress 0x4c249a0 (call 0x4c24ac0, then Scores and Medals cleared, SetDirtyAndSave, LoadDefinitions), and
IsChallengeComplete 0x4c25104 (call 0x4c25244, then up to three Scores look-ups with the id, the id plus "0", and the
id plus "1"). Repair 087 already turned each into the plain GetOrCreateComponent call and made the decompiler's search
loop unreachable behind a constant condition, so the placeholders never ran; a census still counted them as live. The
rest of each method was compared again and matches. This patch removes the dead loops, their slow-path labels, the two
locals only they used, and the methods' not-recovered notes. No behavior changes. LoadDefinitions and
LoadChallenge(ChallengeDefinition) carry the same dead search after repair 087 and are cleaned the same way (added at
the integration; the same shape checks pass on them). Where the call's label does not follow the removed search at once
(LoadChallenge: the holo path's shared tail sits between them), the search is replaced by the jump to that label, so
the code reached is the code that ran before.

Found by shape: the methods by signature, in each the one repair-087 constant-condition search with its while loop,
its slow-path label block, and the labels it jumps to.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 844
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Challenge_Manager.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Challenge_Manager not in this tree - nothing to do'); sys.exit(0)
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
    # the search becomes the jump the constant condition took in effect (to the call), so the code it reached is
    # exactly the code that runs; the jump and its label are dropped only where the label follows at once
    body = (body[:m.start()] + f"{m['i']}{TAG}: unreachable interface-dispatch search removed, the call below is the dispatch{EOL}"
            + f"{m['i']}goto {main}; {TAG}{EOL}" + body[g.end():])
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
    adj = re.compile(rf'(?m)^\t+goto {main}; {re.escape(TAG)}\r?\n\t+{main}:\r?\n')
    a2 = list(adj.finditer(body))
    if a2:
        body = body[:a2[0].start()] + body[a2[0].end():]   # the label follows at once: no jump needed
        if re.search(rf'\b(?:{slow}|{main})\b', body):
            raise SystemExit(f'{N}: {what}: another jump to {slow} or {main} is left')
    else:
        if re.search(rf'\b{slow}\b', body) or len(re.findall(rf'\bgoto {main};', body)) != 1:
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


def method(s, sig, what):
    mm = list(re.finditer(sig, s))
    if len(mm) != 1:
        raise SystemExit(f'{N}: {what} x{len(mm)} (expected 1)')
    b0 = mm[0].end() - 1
    return b0, _block_end(s, b0)


for sig, what in ((r'public int GetChallengeScore\(ChallengeDefinition \w+, int \w+ = -1\)\s*\{', 'GetChallengeScore'),
                  (r'public void ClearProgress\(\)\s*\{', 'ClearProgress'),
                  (r'public static bool IsChallengeComplete\(LocalizedString \w+\)\s*\{', 'IsChallengeComplete'),
                  (r'public void LoadDefinitions\(\)\s*\{', 'LoadDefinitions'),
                  (r'public void LoadChallenge\(ChallengeDefinition \w+\)\s*\{', 'LoadChallenge(ChallengeDefinition)')):
    b0, b1 = method(s, sig, f'Challenge_Manager.{what}')
    s = s[:b0] + strip_dead_dispatch(s[b0:b1], what) + s[b1:]
write(P, s)
print(f'{N}: Challenge_Manager without the dead dispatch searches (5 methods)')
