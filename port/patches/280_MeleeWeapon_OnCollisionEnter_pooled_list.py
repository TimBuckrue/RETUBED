"""MeleeWeapon.OnCollisionEnter: the blunt-hit receivers are collected in a pooled list inside `using` (see
port/REPAIRS.md #280). RUNTIME.

0x4E793B8 (v200584). After the BluntHitSummary is built (#069), the machine code does:
  0x4E798AC  CollectionPool<List<IGetBluntHit>, IGetBluntHit>.Get(out value) -> PooledObject {x0, x1} at sp+0x18;
             IL2CPP's finally frame at sp = { pending exception = 0, &pooled }
  0x4E798C4  collision.collider (null -> NRE) .GetComponents(value)
  0x4E798E8  value.Count == 0 && collision.rigidbody != null -> collision.rigidbody.GetComponents(value)
  0x4E7995C  for i < value.Count: value[i] (null -> NRE), interface dispatch IGetBluntHit slot 0 = BluntHit, with the
             344-byte summary copied (memcpy 0x158 to sp+0x330)
  0x4E79ABC  bl 0x4103064 - the finally: 0x74773F8 = PooledObject<T>.Dispose (m_Pool?.Release(m_ToReturn)), then
             rethrow a pending exception ([frame] != 0 -> 0x48A13D0); the landing pad (0x4E79A9C) takes the same helper
  0x4E79AC8  ExtraCollisionImpulse(collision, Rigidbody, extraImpulse)
That is `using (CollectionPool<...>.Get(out value)) { ... }` followed by ExtraCollisionImpulse. 0x4103064 is v200584's
address; Rewind's source names it by the v200551 address 0x40F4194 (000_build_map.v200584.tsv). Rewind left the
finally as an effect that threw after every blunt hit strong enough to count (3 per Habs run in boot_w2b_habs.log):
the pooled list was never returned and ExtraCollisionImpulse never ran, so melee hits lost their extra push. Its
`catch (Exception) { goto ... }` also swallowed exceptions the game lets propagate. The early null-check paths
(Rigidbody / collision / contact colliders null) end in IL2CPP's stack-protector check before the NRE helper; Rewind's
StackCheckFail effect there is replaced by the NullReferenceException the game raises (canary intact, as #245).

v200596 changed the method's logic before the pooled block (melee hit registration: the hit speed is now the
contact-normal component of the relative velocity, the held-weapon test sets a flag that a dispatch block after the
finally reads, the summary is 336 bytes without `impulse`, strength factor 1.5); the pooled block itself is the same.
Rewind now places the blocks after the try in another order (flag dispatch, stack-check, ExtraCollisionImpulse,
finally), so this patch works on the tail by block: the try/catch becomes the `using`, the finally block and the
stack-check block (no longer reached) are dropped, every other block (the flag dispatch) is kept as it is. Labels are
temporaries: found by what they hold, never by number.

v200599 (game build 20261215C) added a once-per-step guard at the top (MeleeWeapon.touchedThisFrame, a HashSet of
colliders cleared in OnFixedUpdate, machine code 0x4E82C68..0x4E82CC0: Contains -> return, then Add, before the use
checks) and the game's own Debug.Log of every blunt hit before the summary is built (0x4E82F3C String.Concat,
0x4E82F68 Debug.Log, 0x4E82F7C the 336-byte Memset). The pooled block is now nested inside the log's null checks, so
it is found at any indentation; the logic around it is the game's and is left as Rewind wrote it. What this patch
changes, in either layout: the try / catch becomes the `using` (Dispose as the finally 0x40F4194 does), the try's
fall-through to the stack-check block jumps to ExtraCollisionImpulse instead (as the finally's own jump does), the
finally block and the stack-check block go, and the method-level null paths throw the NullReferenceException.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

P = 'Footlong/Footlong/MeleeWeapon.cs'
if not os.path.exists(path(P)):
    print('280: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #280)'
if TAG in s:
    print('280: already applied'); sys.exit(0)

ms = list(re.finditer(r'\n\t\tprivate void OnCollisionEnter\(Collision collision\)\n\t\t\{\n', s))
if len(ms) != 1: raise SystemExit(f'280: OnCollisionEnter x{len(ms)}')
m0 = ms[0].end() - 1
m1 = _block_end(s, s.index('{', ms[0].start()))
body = s[m0:m1]

SCF = re.compile(r'\t\t\t(IL_\w+):\n\t\t\t__Rewind\.Effect\("__StackCheckFail\(\)"\);\n\t\t\t__Rewind\.Effect\("__noreturn\(\)"\);\n'
                 r'\t\t\treturn;\n')
scf = SCF.findall(body)
if len(scf) != 1: raise SystemExit(f'280: stack-check block x{len(scf)}')
scf = scf[0]

# 1. the method-level null paths: canary compare + jump to the stack-check block -> the NRE the game raises
NULLS = re.compile(r'\t\t\tif \(\d+L == (\w+)\)\n\t\t\t\{\n\t\t\t\tthrow new NullReferenceException\(\);\n\t\t\t\}\n'
                   r'\t\t\tgoto ' + scf + r';\n')
n = NULLS.findall(body)
if len(n) != 1: raise SystemExit(f'280: null paths x{len(n)}')
body = NULLS.sub(f'\t\t\tthrow new NullReferenceException(); {TAG}: stack-protector check (canary intact) then bl 0x48A13D8\n',
                 body)

# 2. the pooled block, at any indentation: Get(out value) + try/catch -> using; then the finally and stack-check blocks
GET = re.compile(r'(\t+)CollectionPool<List<IGetBluntHit>, IGetBluntHit>\.Get\(out value\);\n\1try\n\1\{\n')
g = list(GET.finditer(body))
if len(g) != 1: raise SystemExit(f'280: pooled block x{len(g)}')
g = g[0]
ind = g.group(1)
i = g.start()
try_end = _block_end(body, g.end() - 2)
c = re.compile(r'\n' + ind + r'catch \(Exception\)\n' + ind + r'\{\n' + ind + r'\tgoto (IL_\w+);\n' + ind + r'\}\n'
               + ind + r'goto (IL_\w+);\n').match(body, try_end)
if not c: raise SystemExit('280: catch (Exception) and the fall-through after the pooled try not found')
fin = c.group(1)
if c.group(2) != scf: raise SystemExit('280: the try does not fall through to the stack-check block')
trybody = body[i:try_end]
if (len(re.findall(r'\w+\.GetComponents\(value\);', trybody)) != 2
        or len(re.findall(r'\.BluntHit\((?:\(BluntHitSummary\)\w+|bluntHitSummary)\);', trybody)) != 1):
    raise SystemExit('280: the pooled try is not the GetComponents / BluntHit loop')
if not re.search(r'\bBluntHitSummary bluntHitSummary = new BluntHitSummary\b', body[:i]):
    raise SystemExit('280: the BluntHitSummary built by #069 (bluntHitSummary) is not before the pooled block')
FIN = re.compile(r'\t\t\t' + fin + r':\n\t\t\t__Rewind\.Effect\("__native_0x40F4194\(__frame\(\)[^\n]*"\);\n'
                 r'\t\t\tgoto (IL_\w+);\n')
f = FIN.findall(body)
if len(f) != 1: raise SystemExit(f'280: the finally block {fin} is not the PooledObject.Dispose helper (0x40F4194) x{len(f)}')
impulse = f[0]
if not re.search(r'\t\t\t' + impulse + r':\n\t\t\tExtraCollisionImpulse\(collision, Rigidbody, extraImpulse\);\n', body):
    raise SystemExit(f'280: ExtraCollisionImpulse after the finally ({impulse}) not found')
u = ind + '\t'
using = (f'{ind}using (CollectionPool<List<IGetBluntHit>, IGetBluntHit>.Get(out value)) {TAG}: the finally 0x4103064 (v200584) is PooledObject.Dispose + rethrow\n'
         f'{ind}{{\n'
         f'{u}collision.collider.GetComponents(value);\n'
         f'{u}if (value.Count == 0 && collision.rigidbody != null)\n'
         f'{u}{{\n'
         f'{u}\tcollision.rigidbody.GetComponents(value);\n'
         f'{u}}}\n'
         f'{u}for (int i = 0; i < value.Count; i++)\n'
         f'{u}{{\n'
         f'{u}\tvalue[i].BluntHit(bluntHitSummary); // REPAIRED (port/REPAIRS.md #069)\n'
         f'{u}}}\n'
         f'{ind}}}\n'
         f'{ind}goto {impulse};\n')
body = body[:i] + using + body[c.end():]
body = FIN.sub('', body)
body = SCF.sub('', body)
for lbl in (scf, fin):
    if re.search(r'\b' + lbl + r'\b', body): raise SystemExit(f'280: {lbl} is still in the method')

# 3. the note: every part it lists is repaired (#069 the frame copies, this patch the rest)
NOTE = re.compile(r'\t\t\t__Rewind\.Note\("\d+ part\(s\) of this method were not recovered: runtime helper Memset not '
                  r'translated;[^"\n]*"\);\n')
if len(NOTE.findall(body)) != 1: raise SystemExit(f'280: note x{len(NOTE.findall(body))}')
body = NOTE.sub('', body)
if '__Rewind.' in body: raise SystemExit('280: Rewind placeholders left in OnCollisionEnter (#069 frame copies missing?)')
s = s[:m0] + body + s[m1:]
write(P, s)
print('280: MeleeWeapon.OnCollisionEnter pooled blunt-hit list')
