"""CyclicBolt / MagazineCarrierLifter: a round carrier's chamberable range is tested where the closing bolt crosses the
load point (see port/REPAIRS.md #586). RUNTIME, PORT. A silent repair, on by default (shipped in RETUBED 0.3.1, the
owner's decision); `-carrier-feed-at-crossing off` on the game's command line turns it off for a comparison.

Why: the SPAS-12 in semi-automatic fails to feed now and then at 120 fps (buckshot 2 of 43 shells with frame lengths
jittered around 8.3 ms, the lead slug 2 of 8 at an even 120). The bolt loads a breech from its connected round carrier
in the one bolt step that crosses the breech's load threshold, and only when the carrier's animation at the END of that
step lies in the carrier's chamberable range (0.6 to 1 by default). The bolt steps once per frame up to 10 ms, in two
halves up to 20 ms, then in 10 ms steps; at 100 to 120 Hz a closing step is 8.3 to 10 ms long and can start above the
threshold with the carrier up (animation 1.0 at bolt 0.79) and end with the carrier already below its range (0.57 at
bolt 0.66): the shell stays on the carrier, the chamber stays empty. At 72 and 90 Hz the steps are halves (about 7 and
5.6 ms) and end inside the window unless a frame comes out shorter than 10 ms. Measured with uneven frames, 255
shells each: 10 failures at 120 Hz and 4 at 90 Hz without the repair, none with it.

What this patch does:
  * adds Footlong.PortCompat.PortCarrierCrossing (text in 586_PortCarrierCrossing.cs next to this patch): On (true
    unless `-carrier-feed-at-crossing off`, read once from the command line; a test may set it), an engine log line at
    start when turned off, the crossing
    (Begin / End), the decision (Allows), and a count and a notification of every load it allowed;
  * CyclicBolt: at each breech load at the crossing (found by shape: the empty breech with a connected round holder,
    the step's end at or before the threshold, the position before the step at or past it, then the load), the load
    runs between PortCarrierCrossing.Begin(threshold, position before the step) and End (in a finally). Begin does
    nothing when the repair is off;
  * MagazineCarrierLifter: UpdateCyclic first keeps the carrier's forward / rearward blend as it stood before the step;
    a port method computes the carrier's animation at a given bolt position from that blend, the transition ranges, the
    two animations, and the hold-open cap, the way UpdateCyclic does for the step's end;
  * RoundCarrier.IsWithinChamberableRange: first, while a crossing is active, answers true when the animation at the
    crossing is in range and the one at the step's end is not. Every other case falls through to the game's test, so
    every load the game makes is still made.
Turned off, the game does what it did: one assignment per carrier step and one static read per load attempt.

Hand-worked strokes (pump mode, a pump shotgun) cross the same test through the same code: a fast forward stroke that
covers the window in one step misses there as well, and the repair treats it the same way. A short stroke (the bolt
never reached the carrier's grab position) leaves the carrier without a shell, so there is nothing to load either way.

Nothing of the recovered code is quoted: the methods are found by their signatures, the load site by its shape, and
the fields the port method reads by their declarations; the inserted statements are our own.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 586
TAG = f'// PORT (port/REPAIRS.md #{N})'
BOLT = 'Footlong/Footlong/FirearmModules/CyclicBolt.cs'
LIFTER = 'Footlong/Footlong/MagazineCarrierLifter.cs'
HELPER_SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), '586_PortCarrierCrossing.cs')
HELPER = 'Footlong/Footlong/PortCompat/PortCarrierCrossing.cs'
API = 'global::Footlong.PortCompat.PortCarrierCrossing'

if not os.path.exists(path(BOLT)) or not os.path.exists(path(LIFTER)):
    print(f'{N}: CyclicBolt or MagazineCarrierLifter not in this tree - skipped'); sys.exit(0)
if not os.path.exists(HELPER_SRC):
    raise SystemExit(f'{N}: 586_PortCarrierCrossing.cs missing next to the patch')

helper = open(HELPER_SRC, encoding='utf-8').read().replace('\r\n', '\n')


def put_helper():
    """the helper text in the tree (also on an already patched tree whose helper is older)"""
    if not os.path.exists(path(HELPER)) or read(HELPER).replace('\r\n', '\n') != helper:
        os.makedirs(os.path.dirname(path(HELPER)), exist_ok=True)
        write(HELPER, helper)


bolt = read(BOLT)
lifter = read(LIFTER)
if TAG in bolt and TAG in lifter:
    put_helper()
    print(f'{N}: already applied'); sys.exit(0)
if TAG in bolt or TAG in lifter:
    raise SystemExit(f'{N}: applied to one of the two files only')


def one(rx, s, what, flags=0):
    ms = list(re.finditer(rx, s, flags))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {what}: x{len(ms)} (expected 1)')
    return ms[0]


def body(s, signature_rx, what):
    """(index of the opening brace, index just past the closing brace, indentation of the body's first statement,
    indentation of the signature line)"""
    m = one(signature_rx + r'\s*\{', s, what, re.M)
    a = m.end() - 1
    b = _block_end(s, a)
    first = re.search(r'\n([ \t]+)\S', s[a:b])
    if not first:
        raise SystemExit(f'{N}: {what}: an empty body')
    line0 = s.rfind('\n', 0, m.start()) + 1
    sig_indent = re.match(r'[ \t]*', s[line0:]).group(0)
    return a, b, first.group(1), sig_indent, line0


# ---------------------------------------------------------------- MagazineCarrierLifter
NL = '\r\n' if '\r\n' in lifter else '\n'
FIELDS = {
    'rearwardForwardT': 'float', 'hasSplitForwardRearAnimation': 'bool', 'transitionToForwards': 'Vector2',
    'transitionToRearwards': 'Vector2', '_hasHoldOpen': 'bool', '_holdOpenMaxCarrierPos': 'float',
    '_rearwardAnimation': r'FireControlGroup\.KnownComponentRelativePositioning',
    '_forwardAnimation': r'FireControlGroup\.KnownComponentRelativePositioning',
}
for name, typ in FIELDS.items():
    one(r'^\t\tprivate ' + typ + r' ' + name + r'\b[^;]*;', lifter, f'field {name}', re.M)
one(r'^\t\tpublic float GetHoldOpenPos\(\)', lifter, 'GetHoldOpenPos()', re.M)
one(r'^\t\t\t(?:private|public) MagazineCarrierLifter carrier;', lifter, 'RoundCarrier.carrier', re.M)
one(r'^\t\t\tpublic Vector2 chamberableAnimationRange\b', lifter, 'RoundCarrier.chamberableAnimationRange', re.M)

_, _, cyc_ind, cyc_sig_ind, cyc_line0 = body(lifter, r'^\t\tpublic void UpdateCyclic\(float \w+, float \w+\)',
                                             'MagazineCarrierLifter.UpdateCyclic(float, float)')
cyc_open = lifter.index('{', lifter.index('UpdateCyclic(', cyc_line0))
_, _, rng_ind, _, rng_line0 = body(lifter, r'^\t\t\tpublic bool IsWithinChamberableRange\(\)',
                                   'RoundCarrier.IsWithinChamberableRange()')
rng_open = lifter.index('{', lifter.index('IsWithinChamberableRange(', rng_line0))

members = [
    f'private float _portRearwardForwardTBefore; {TAG}: the forward / rearward blend before the bolt step',
    '',
    f'/// <summary>PORT (port/REPAIRS.md #{N}): the carrier\'s animation with the bolt at boltPos, coming from boltPrev, from the blend',
    '/// before the step, as UpdateCyclic computes it for the step\'s end (the transitions, the two animations, the',
    '/// hold-open cap).</summary>',
    'internal float PortAnimPosAtCrossing(float boltPos, float boltPrev)',
    '{',
    '\tfloat t = _portRearwardForwardTBefore;',
    '\tfloat anim;',
    '\tif (hasSplitForwardRearAnimation)',
    '\t{',
    '\t\tif (boltPrev <= boltPos && t != 1f)',
    '\t\t{',
    '\t\t\tt = PortRamp586(transitionToForwards, boltPos, 1f);',
    '\t\t}',
    '\t\tif (boltPos <= boltPrev && t != 0f)',
    '\t\t{',
    '\t\t\tt = PortRamp586(transitionToRearwards, boltPos, 0f);',
    '\t\t}',
    '\t\tfloat rear = _rearwardAnimation.GetValue(boltPos);',
    '\t\tanim = rear + (_forwardAnimation.GetValue(boltPos) - rear) * Mathf.Clamp01(t);',
    '\t}',
    '\telse',
    '\t{',
    '\t\tanim = _rearwardAnimation.GetValue(boltPos);',
    '\t}',
    '\tif (_hasHoldOpen && 0.5f < GetHoldOpenPos())',
    '\t{',
    '\t\tanim = Mathf.Min(anim, _holdOpenMaxCarrierPos);',
    '\t}',
    '\treturn anim;',
    '}',
    '',
    f'/// <summary>PORT (port/REPAIRS.md #{N}): 0 to 1 over the range; a range of one point steps there to atPoint.</summary>',
    'private static float PortRamp586(Vector2 range, float pos, float atPoint)',
    '{',
    '\tif (range.x == range.y)',
    '\t{',
    '\t\treturn (pos < range.x) ? 0f : ((range.x < pos) ? 1f : atPoint);',
    '\t}',
    '\treturn Mathf.Clamp01((pos - range.x) / (range.y - range.x));',
    '}',
    '',
]
range_lines = [
    f'if ({API}.Active) {TAG}: the carrier where the bolt crossed the load point',
    '{',
    f'\tfloat portAtCrossing = carrier.PortAnimPosAtCrossing({API}.Pos, {API}.Prev);',
    f'\tif ({API}.Allows(chamberableAnimationRange, carrier.animPosNrm, portAtCrossing))',
    '\t{',
    '\t\treturn true;',
    '\t}',
    '}',
]
cyc_lines = [f'_portRearwardForwardTBefore = rearwardForwardT; {TAG}: kept for the load crossing']


def lines_at(indent, lines):
    return NL.join(indent + ln if ln else '' for ln in lines)


# insert from the end of the file backwards so earlier indices stay right
edits = sorted([
    (cyc_open + 1, NL + lines_at(cyc_ind, cyc_lines)),
    (cyc_line0, lines_at(cyc_sig_ind, members) + NL),
    (rng_open + 1, NL + lines_at(rng_ind, range_lines)),
], reverse=True)
for at, text in edits:
    lifter = lifter[:at] + text + lifter[at:]

# ---------------------------------------------------------------- CyclicBolt
rx = re.compile(
    r'(?m)^(?P<i>\t+)if \(breeches\[(?P<k>\w+)\]\.HasConnectedRoundHolder && !breeches\[(?P=k)\]\.HasRoundOrChambered && '
    r'(?P<cur>\w+) <= breeches\[(?P=k)\]\.ConnectedLoadThreshold\)\r?\n'
    r'(?P=i)\{\r?\n'
    r'(?P=i)\tfloat (?P<pv>\w+) = (?P<prev>\w+);\r?\n'
    r'(?P=i)\tif \(breeches\[(?P=k)\]\.ConnectedLoadThreshold <= (?P=pv)\)\r?\n'
    r'(?P=i)\t\{\r?\n'
    r'(?P<call>(?P=i)\t\tbreeches\[(?P=k)\]\.LoadRoundFromOwnRoundHolder\(\);)(?P<eol>\r?\n)')
sites = list(rx.finditer(bolt))
if len(sites) != 2:
    raise SystemExit(f'{N}: CyclicBolt: the breech load at the crossing x{len(sites)} (expected 2)')
for n, m in reversed(list(enumerate(sites))):
    i3 = m['i'] + '\t\t'
    k, pv, eol = m['k'], m['pv'], m['eol']
    var = f'portCrossing{N}{"ab"[n]}'
    new = eol.join([
        f'{i3}bool {var} = {API}.Begin(breeches[{k}].ConnectedLoadThreshold, {pv}); {TAG}: the crossing, for the carrier\'s test',
        f'{i3}try',
        f'{i3}{{',
        f'{i3}\tbreeches[{k}].LoadRoundFromOwnRoundHolder();',
        f'{i3}}}',
        f'{i3}finally',
        f'{i3}{{',
        f'{i3}\tif ({var})',
        f'{i3}\t{{',
        f'{i3}\t\t{API}.End();',
        f'{i3}\t}}',
        f'{i3}}}',
    ]) + eol
    bolt = bolt[:m.start('call')] + new + bolt[m.end('eol'):]

put_helper()
write(LIFTER, lifter)
write(BOLT, bolt)
print(f'{N}: CyclicBolt - 2 breech loads at the crossing run inside PortCarrierCrossing.Begin / End; '
      'MagazineCarrierLifter - the blend kept per step, PortAnimPosAtCrossing, IsWithinChamberableRange tests the crossing')
