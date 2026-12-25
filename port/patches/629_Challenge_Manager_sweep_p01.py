"""Challenge_Manager: the save component kept on a score error, the bay name in its log, and the editor tools' reads
(see port/REPAIRS.md #629).

CompleteChallenge (v200609, 0x4c1caac): the GetOrCreateComponent result goes into callee-saved x22 at once
(0x4c1ce64); the landing pads of the calls after it (Scores.TryGetValue, the Scores store, SetDirtyAndSave, the
Scores null throw: 0x4c1d270..0x4c1d27c) leave x22 alone, only the pads before it clear it (0x4c1d294), and after the
logged exception the medal block runs when x22 is set (0x4c1cf80). The recovered C# assigned the save variable only as
the try's last statement, so an exception in the score update also skipped the medal, the experience award, and the
toast. The assignment now follows the GetOrCreateComponent line (the line repair 069 wrote).

GetBaySpawnPoint (0x4c1fca4): the "Bay not found" path boxes bayType with the Bays class (0x4c1fd6c..0x4c1fd88, the
class GetBayPlayerSPawn boxes its Bays with) before Enum.ToString. The recovered C# cast bayType to the spawn point
enum first, so the error log named a spawn point (or a bare number). It now formats bayType itself.

EditChallenge (0x4c221d8), SaveChallenge (0x4c23b30), and OnDrawGizmos (0x4c20fc4) still held Rewind placeholders,
which throw: EditChallenge right after its first target group holder, SaveChallenge at its first loop step, and
OnDrawGizmos (editor only) after each group's plain bullseyes. The machine code reads typed fields there:
- EditChallenge: the group's Bullseyes array (+0x20, 0x4c2254c), its Length (re-read per step, 0x4c22838), each
  element (0x4c22580), its position and rotation (0x4c225ac..0x4c225f0), hitType, multiHitType, scoreTarget, and
  scoreType copied name to name onto separate GetComponent results (0x4c226cc..0x4c2271c), MoveBehaviors (0x4c2274c),
  the element in the tuple (0x4c227c4), then the group's Prefabs (+0x30, 0x4c22854) and Sosigs (+0x28, 0x4c22ab0).
- SaveChallenge: foreach over EditorParent's Transform enumerator (MoveNext slot 0 at 0x4c23d24, Current slot 1 at
  0x4c23d8c, a class cast to Transform at 0x4c23da0..0x4c23dc0), the same inner loop over the group transform
  (0x4c23f94, 0x4c23ffc, 0x4c24008..0x4c24030), and four separate GetComponent results whose scoreType, hitType,
  multiHitType, and scoreTarget are copied name to name (0x4c241c0..0x4c2421c).
- OnDrawGizmos: the group's BullseyeSets (+0x18, null and empty skip, 0x4c21424..0x4c21434); per set a cyan color,
  the center from the bay position plus the set's BullseyeSettingsForSet position, the bay rotation times that
  setting's rotation, a 0.2 wire sphere (0x4c21468..0x4c21514); a null BullseyeDefinitions list skips the rest
  (0x4c2151c); per definition the next editor color, then three RotateAroundPivot calls whose delta is that product
  times the setting's rotation read again each time (0x4c217ac, 0x4c2194c, 0x4c21ac0), 0.1 spheres for the move
  behaviors, GetNextPose, and the wire mesh (0x4c21af8); then the group's Prefabs (+0x30) and Sosigs (+0x28), each
  skipped when null (0x4c21c6c, 0x4c21d6c).
The placeholders become those reads (the BullseyeSets block is written anew), and each method's "not recovered" note
goes once no placeholder is left in it.

Found by shape: each method by its signature; inside it the placeholder calls by their offsets and roles, the
foreach variable of the target groups, the enumerators the finally blocks dispose, the BullseyeSets region from the
editorColorIndex reset to the Prefabs read, the save variable assignment, and the spawn point cast of bayType.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 629
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Challenge_Manager.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Challenge_Manager not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
NL = '\r\n' if '\r\n' in s else '\n'


def body(sig_rx, what):
    m = re.search(sig_rx, s)
    if not m:
        raise SystemExit(f'{N}: {what} not found')
    return m.end() - 1, _block_end(s, m.end() - 1)


def one(rx, text, what):
    ms = list(re.finditer(rx, text))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {what} x{len(ms)} (expected 1)')
    return ms[0]


def tag_changed(old, new, note):
    """append the tag to every line of new that differs from old (same line count)"""
    ol, nl = old.split(NL), new.split(NL)
    if len(ol) != len(nl):
        raise SystemExit(f'{N}: internal: line count changed ({note})')
    return NL.join(n if o == n else f'{n} {TAG}: {note}' for o, n in zip(ol, nl))


def drop_note(text, what):
    if '__Rewind.' in text.replace('__Rewind.Note(', ''):
        raise SystemExit(f'{N}: {what} still holds a placeholder')
    t2, k = re.subn(r'(?m)^\t+__Rewind\.Note\("[^"\n]*"\);\r?\n', '', text)
    if k != 1:
        raise SystemExit(f'{N}: the not-recovered note of {what} x{k} (expected 1)')
    return t2


count = []

# ---- A. GetBaySpawnPoint: the bay name formatted as a Bays value
a, b = body(r'public Transform GetBaySpawnPoint\(ChallengeSO\.Bays \w+, ChallengeSO\.ChallengeSpawnPoint \w+\)\s*\{', 'GetBaySpawnPoint')
bt = re.search(r'GetBaySpawnPoint\(ChallengeSO\.Bays (\w+)', s[:a + 1]).group(1)
B = s[a:b]
x = one(r'(?m)^(?P<i>\t+)(?P<c>\w+) = \(ChallengeSO\.ChallengeSpawnPoint\)' + bt + r';\r?\n(?P=i)string (?P<t>\w+) = (?P=c)\.ToString\(\);(?P<eol>\r?\n)', B, 'the spawn point cast of bayType')
B = B[:x.start()] + f"{x['i']}string {x['t']} = {bt}.ToString(); {TAG}: formatted as a Bays value{x['eol']}" + B[x.end():]
s = s[:a] + B + s[b:]
count.append('GetBaySpawnPoint')

# ---- B. CompleteChallenge: the save variable assigned right after GetOrCreateComponent
a, b = body(r'public void CompleteChallenge\(string \w+, float \w+, float \w+, float \w+, float \w+, float \w+ = 0f\)\s*\{', 'CompleteChallenge')
B = s[a:b]
g = one(r'(?m)^(?P<i>\t+)[\w.]+ (?P<d>\w+) = SaveManager\.CurrentProfile\.GetOrCreateComponent<[\w.]+>\([^;\n]*\);(?P<eol>\r?\n)', B, 'the GetOrCreateComponent line')
rest = B[g.end():]
asg = one(r'(?m)^\t+(?P<sv>\w+) = ' + g['d'] + r';\r?\n', rest, 'the save variable assignment')
B2 = (B[:g.end()] + f"{g['i']}{asg['sv']} = {g['d']}; {TAG}: assigned as soon as the component is fetched{g['eol']}"
      + rest[:asg.start()] + rest[asg.end():])
s = s[:a] + B2 + s[b:]
count.append('CompleteChallenge')

# ---- C. OnDrawGizmos: BullseyeSets, Prefabs, Sosigs
a, b = body(r'private void OnDrawGizmos\(\)\s*\{', 'OnDrawGizmos')
B = s[a:b]
tg = one(r'foreach \(ChallengeSO\.TargetGroup (\w+) in CurrentChallengeDefinition\.targetGroups\)', B, 'the target group foreach').group(1)
r0 = one(r'(?m)^(?P<i>\t+)editorColorIndex = 0;\r?\n', B, 'the editorColorIndex reset')
pf = one(r'(?m)^\t+long (?P<v>\w+) = __Rewind\.Opaque<long>\("[^"\n]*\(\w+ \+ 48L\)[^"\n]*"\);\r?\n', B, 'the Prefabs read')
region = B[r0.end():pf.start()]
if region.count('__Rewind.') < 10 or 'BullseyeDefinition' not in region or 'num59' not in region:
    raise SystemExit(f'{N}: the BullseyeSets region does not have the expected shape')
ind = r0['i']
L = []


def add(depth, text, note=''):
    line = ind + '\t' * depth + text
    if note is not None:
        line += f' {TAG}' + (f': {note}' if note else '')
    L.append(line)


add(0, f'ChallengeSO.BullseyeSets[] portSets{N} = {tg}.BullseyeSets;', "the group's bullseye sets")
add(0, f'if (portSets{N} != null)')
add(0, '{', None)
add(1, f'for (int portSet{N} = 0; portSet{N} < portSets{N}.Length; portSet{N}++)')
add(1, '{', None)
add(2, f'ChallengeSO.BullseyeSets portBullseyeSet{N} = portSets{N}[portSet{N}];')
add(2, 'Gizmos.color = new Color(0f, 1f, 1f);')
add(2, f'Vector3 portCenter{N} = GetBayRoot(CurrentChallengeDefinition.bay).position + portBullseyeSet{N}.BullseyeSettingsForSet.position;', "the set's center")
add(2, f'Quaternion portSetRotation{N} = GetBayRoot(CurrentChallengeDefinition.bay).rotation * portBullseyeSet{N}.BullseyeSettingsForSet.rotation;')
add(2, f'Gizmos.DrawWireSphere(portCenter{N}, 0.2f);')
add(2, f'if (portBullseyeSet{N}.BullseyeDefinitions == null)')
add(2, '{', None)
add(3, 'continue;')
add(2, '}', None)
add(2, f'foreach (ChallengeSO.BullseyeDefinition portDef{N} in portBullseyeSet{N}.BullseyeDefinitions)')
add(2, '{', None)
add(3, f'int portColorIndex{N} = ++editorColorIndex;', 'the next entry of Colors')
add(3, f'Color[] portColors{N} = Colors;')
add(3, f'Gizmos.color = portColors{N}[portColorIndex{N} % portColors{N}.Length];')
add(3, f'Vector3 portOutPosition{N} = Vector3.zero;')
add(3, f'Quaternion portOutRotation{N} = Quaternion.identity;')
add(3, f'RotateAroundPivot(portCenter{N} + portDef{N}.position, portDef{N}.rotation, portSetRotation{N} * portBullseyeSet{N}.BullseyeSettingsForSet.rotation, portCenter{N}, out portOutPosition{N}, out portOutRotation{N});', "the setting's rotation read again")
add(3, f'foreach (TargetMovement.MoveBehavior portMove{N} in portDef{N}.MoveBehaviors)')
add(3, '{', None)
add(4, f'Vector3 portMovePosition{N} = Vector3.zero;')
add(4, f'Quaternion portMoveRotation{N} = Quaternion.identity;')
add(4, f'RotateAroundPivot(portCenter{N} + portDef{N}.position + portMove{N}.Origin, portDef{N}.rotation, portSetRotation{N} * portBullseyeSet{N}.BullseyeSettingsForSet.rotation, portCenter{N}, out portMovePosition{N}, out portMoveRotation{N});')
add(4, f'Gizmos.DrawWireSphere(portMovePosition{N}, 0.1f);')
add(3, '}', None)
add(3, f'Vector3 portNextPosition{N} = portDef{N}.position;')
add(3, f'Quaternion portNextRotation{N} = portDef{N}.rotation;')
add(3, f'MovementSolver.GetNextPose(portDef{N}.position, portDef{N}.rotation, portDef{N}.MoveBehaviors, portDef{N}.PlacementBehaviors, out portNextPosition{N}, out portNextRotation{N});')
add(3, f'RotateAroundPivot(portCenter{N} + portNextPosition{N}, portNextRotation{N}, portSetRotation{N} * portBullseyeSet{N}.BullseyeSettingsForSet.rotation, portCenter{N}, out portOutPosition{N}, out portOutRotation{N});')
add(3, f'Gizmos.DrawWireMesh(BullseyeMesh, portOutPosition{N}, portOutRotation{N}, portDef{N}.scale);')
add(2, '}', None)
add(1, '}', None)
add(0, '}', None)
add(0, 'int num59 = num;', 'the carried value the code below uses')
B = B[:r0.end()] + NL.join(L) + NL + B[pf.start():]
old = B
for off, typ, what in ((48, 'ChallengeSO.PrefabDefinition', 'Prefabs'), (40, 'ChallengeSO.SosigDefinition', 'Sosigs')):
    x = one(r'(?m)^(?P<i>\t+)long (?P<v>\w+) = __Rewind\.Opaque<long>\("[^"\n]*\(\w+ \+ ' + str(off) + r'L\)[^"\n]*"\);', B, f'the {what} read')
    v = x['v']
    B = B[:x.start()] + f"{x['i']}List<{typ}> {v} = {tg}.{what};" + B[x.end():]
    B, k1 = re.subn(r'\bif \(' + v + r' != 0L\)', f'if ({v} != null)', B)
    B, k2 = re.subn(r'__Rewind\.Reference<List<' + re.escape(typ) + r'>>\(' + v + r'\)', v, B)
    if (k1, k2) != (1, 1):
        raise SystemExit(f'{N}: the {what} null test and use ({k1}, {k2}) (expected 1, 1)')
B = tag_changed(old, B, 'the list read as a field')
if len(re.findall(r'(?<![.\w])color\b', re.sub(r'//[^\n]*', '', B))) == 1:
    B, k = re.subn(r'(?m)^\t+Color color = default;\r?\n', '', B)
    if k != 1:
        raise SystemExit(f'{N}: the unused color local x{k}')
B = drop_note(B, 'OnDrawGizmos')
s = s[:a] + B + s[b:]
count.append('OnDrawGizmos')

# ---- D. EditChallenge()
a, b = body(r'public void EditChallenge\(\)\s*\{', 'EditChallenge()')
B = s[a:b]
old = B
tg = one(r'foreach \(ChallengeSO\.TargetGroup (\w+) in CurrentChallengeDefinition\.targetGroups\)', B, 'the target group foreach (EditChallenge)').group(1)
arr = one(r'long (?P<v>\w+) = __Rewind\.Opaque<long>\("__load8\(__address\(__reference_arithmetic\(\(\w+ \+ 32L\)\)\)\)"\);', B, 'the Bullseyes read')
B = B[:arr.start()] + f'ChallengeSO.BullseyeDefinition[] portBullseyes{N} = {tg}.Bullseyes;' + B[arr.end():]
cnt = one(r'if \(__Rewind\.Opaque<int>\("__load4\(\((?P<t>\w+) \+ 24L\)\)"\) >= 1\)(?P<rest>\s*\{\s*int (?P<k>\w+) = 0;)', B, 'the Bullseyes count test')
at, k = cnt['t'], cnt['k']
B = B[:cnt.start()] + f'if (portBullseyes{N}.Length >= 1)' + cnt['rest'] + B[cnt.end():]
el = one(r'long (?P<v>\w+) = __Rewind\.Opaque<long>\("__load8\(\(\(' + at + r' \+ \(conv\.i8\(\w+\) << 3\)\) \+ 32L\)\)"\);', B, 'the element read')
bits = el['v']
B = B[:el.start()] + f'ChallengeSO.BullseyeDefinition portDef{N} = portBullseyes{N}[{k}];' + B[el.end():]
B, k1 = re.subn(r'__Rewind\.Opaque<int>\("__load4\(\(' + at + r' \+ 24L\)\)"\)', f'portBullseyes{N}.Length', B)
if k1 != 1:
    raise SystemExit(f'{N}: the Length re-read x{k1} (expected 1)')
fields = {16: 'BitConverter.SingleToInt32Bits(D.position.x)', 20: 'BitConverter.SingleToInt32Bits(D.position.y)',
          24: 'BitConverter.SingleToInt32Bits(D.position.z)', 28: 'BitConverter.SingleToInt32Bits(D.rotation.x)',
          32: 'BitConverter.SingleToInt32Bits(D.rotation.y)', 36: 'BitConverter.SingleToInt32Bits(D.rotation.z)',
          40: 'BitConverter.SingleToInt32Bits(D.rotation.w)', 56: 'D.scoreType', 60: 'D.hitType',
          64: 'D.multiHitType', 68: 'D.scoreTarget'}
et = None
for off, e in fields.items():
    ms = list(re.finditer(r'__Rewind\.Opaque<int>\("__load4\(\((?P<t>\w+) \+ ' + str(off) + r'L\)\)"\)', B))
    if len(ms) != 1:
        raise SystemExit(f'{N}: the element field at +{off} x{len(ms)} (expected 1)')
    if et is None:
        et = ms[0]['t']
    if ms[0]['t'] != et or et == at:
        raise SystemExit(f'{N}: the element field at +{off} reads another base')
    B = B[:ms[0].start()] + e.replace('D', f'portDef{N}', 1) + B[ms[0].end():]
B, k1 = re.subn(r'__Rewind\.Opaque<List<TargetMovement\.MoveBehavior>>\("__load8\(\(' + et + r' \+ 72L\)\)"\)', f'portDef{N}.MoveBehaviors', B)
B, k2 = re.subn(r'__Rewind\.Reference<ChallengeSO\.BullseyeDefinition>\(' + bits + r'\)', f'portDef{N}', B)
B, k3 = re.subn(r'__Rewind\.Opaque<List<ChallengeSO\.PrefabDefinition>>\("__load8\(__address\(__reference_arithmetic\(\(\w+ \+ 48L\)\)\)\)"\)', f'{tg}.Prefabs', B)
B, k4 = re.subn(r'__Rewind\.Opaque<List<ChallengeSO\.SosigDefinition>>\("__load8\(__address\(__reference_arithmetic\(\(\w+ \+ 40L\)\)\)\)"\)', f'{tg}.Sosigs', B)
if (k1, k2, k3, k4) != (1, 1, 1, 1):
    raise SystemExit(f'{N}: EditChallenge MoveBehaviors/tuple/Prefabs/Sosigs reads ({k1}, {k2}, {k3}, {k4}) (expected 1 each)')
B = tag_changed(old, B, 'the field the placeholder stood for')
B = drop_note(B, 'EditChallenge')
s = s[:a] + B + s[b:]
count.append('EditChallenge')

# ---- E. SaveChallenge(): the two foreach loops over transforms
a, b = body(r'public void SaveChallenge\(\)\s*\{', 'SaveChallenge()')
B = s[a:b]
outer = one(r'IEnumerator (?P<e>\w+) = \w+\.GetEnumerator\(\);\r?\n\t+int ', B, 'the EditorParent enumerator').group('e')
inner = one(r'IDisposable \w+ = (?P<e>\w+) as IDisposable;', B, 'the inner enumerator dispose').group('e')
if one(r'if \((?P<e>\w+) is IDisposable \w+\)', B, 'the outer enumerator dispose').group('e') != outer:
    raise SystemExit(f'{N}: the outer enumerator is not the one disposed')
mv = re.compile(r'(?m)^(?P<i>\t+)long \w+ = __Rewind\.Opaque<long>\("__load8\(__undefined\(\)\)"\);\r?\n'
                r'(?P=i)long (?P<r>\w+) = __Rewind\.Opaque<long>\("__call_indirect\([^"\n]*\)"\);\r?\n'
                r'(?P=i)if \(\(\(int\)(?P=r) & 1\) == 0\)(?P<eol>\r?\n)')
cu = re.compile(r'(?m)^(?P<i>\t+)long \w+ = __Rewind\.Opaque<long>\("__load8\(__undefined\(\)\)"\);\r?\n'
                r'(?P=i)long (?P<r>\w+) = __Rewind\.Opaque<long>\("__call_indirect\([^"\n]*, 0L, 0L\)"\);(?P<eol>\r?\n)')
ms_mv, ms_cu = list(mv.finditer(B)), list(cu.finditer(B))
if len(ms_mv) != 2 or len(ms_cu) != 2:
    raise SystemExit(f'{N}: SaveChallenge MoveNext x{len(ms_mv)} / Current x{len(ms_cu)} (expected 2 / 2)')
names = [f'portGroup{N}', f'portChild{N}']
edits = []
for j, (m1, m2) in enumerate(zip(ms_mv, ms_cu)):
    e = outer if j == 0 else inner
    edits.append((m1.start(), m1.end(), f"{m1['i']}if (!{e}.MoveNext()) {TAG}: the enumerator's MoveNext{m1['eol']}"))
    edits.append((m2.start(), m2.end(), f"{m2['i']}Transform {names[j]} = (Transform){e}.Current; {TAG}: Current cast to Transform{m2['eol']}"))
bitnames = [m2['r'] for m2 in ms_cu]
for st, en, rep in sorted(edits, reverse=True):
    B = B[:st] + rep + B[en:]
old = B
for j, bn in enumerate(bitnames):
    B, kk = re.subn(r'__Rewind\.Reference<[\w.]+>\(' + bn + r'\)', names[j], B)
    if kk < 2:
        raise SystemExit(f'{N}: the uses of {bn} x{kk} (expected 2 or more)')
for off, f in ((56, 'scoreType'), (64, 'hitType'), (60, 'multiHitType'), (68, 'scoreTarget')):
    B, kk = re.subn(r'__Rewind\.Opaque<int>\("__load4\(__address\(__reference_arithmetic\(\(\w+\.GetComponent<object>\(\) \+ ' + str(off) + r'L\)\)\)\)"\)',
                    f'{names[1]}.GetComponent<ConfigurableRespawningBullseye>().{f}', B)
    if kk != 1:
        raise SystemExit(f'{N}: the bullseye field at +{off} x{kk} (expected 1)')
B = tag_changed(old, B, 'the transform the placeholder stood for')
B = drop_note(B, 'SaveChallenge')
s = s[:a] + B + s[b:]
count.append('SaveChallenge')

write(P, s)
print(f'{N}: Challenge_Manager repaired in {len(count)} methods ({", ".join(count)})')
