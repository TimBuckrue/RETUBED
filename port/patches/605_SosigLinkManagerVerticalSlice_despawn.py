"""SosigLinkManagerVerticalSlice.DespawnCoroutine: the wait, then the visibility loop and the destroy (see
port/REPAIRS.md #605).

The machine code (v200609, the iterator's MoveNext 0x4dedff4): state 0 ends when already despawning, else sets
despawning and yields WaitForSeconds(20) (state 1, 0x4dee0f0); states 1 and 2 test the mesh renderer's visibility and
destroy the game object when it is not visible (0x4dee12c), else yield WaitForSeconds(1) (state 2, 0x4dee098). The
recovered C# flattened the state machine into an iterator whose state local never changes, so after the 20 s wait it
saw despawning set and ended: a killed vertical slice sosig was never removed (repair #250 fixed the same flattening in
SosigBody.DespawnCoroutine). The body becomes that sequence. Found by signature, with the body checked by shape (one
20 s wait, one 1 s wait, the visibility test, the destroy).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 605
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/SosigLinkManagerVerticalSlice.cs'
if not os.path.exists(path(P)):
    print(f'{N}: SosigLinkManagerVerticalSlice not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
NL = '\r\n' if '\r\n' in s else '\n'
m = re.search(r'(?m)^(?P<i>\t+)private IEnumerator DespawnCoroutine\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: DespawnCoroutine() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
for what, rx in (('the 20 s wait', r'new WaitForSeconds\(20f\)'), ('the 1 s wait', r'new WaitForSeconds\(1f\)'),
                 ('the visibility test', r'\bmeshRenderer\.isVisible\b'), ('the destroy', r'UnityEngine\.Object\.Destroy\(gameObject\)'),
                 ('the despawning flag', r'\bdespawning = true;')):
    if len(re.findall(rx, body)) != 1:
        raise SystemExit(f'{N}: DespawnCoroutine: {what} not found once')
i = m['i']
lines = [
    '{',
    f'\tif (despawning) {TAG}: the iterator as the machine code runs it',
    '\t{',
    '\t\tyield break;',
    '\t}',
    '\tdespawning = true;',
    '\tyield return new WaitForSeconds(20f);',
    '\twhile (true)',
    '\t{',
    '\t\tif (!meshRenderer.isVisible)',
    '\t\t{',
    '\t\t\tUnityEngine.Object.Destroy(gameObject);',
    '\t\t\tyield break;',
    '\t\t}',
    '\t\tyield return new WaitForSeconds(1f);',
    '\t}',
    '}',
]
new = NL.join((i + ln) if k else ln for k, ln in enumerate(lines))
s = s[:a] + new + s[b:]
write(P, s)
print(f'{N}: SosigLinkManagerVerticalSlice.DespawnCoroutine waits, then destroys the sosig once it is out of sight')
