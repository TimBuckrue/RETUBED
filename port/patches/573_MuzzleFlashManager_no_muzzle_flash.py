"""MuzzleFlashManager: the debug switch -no-muzzle-flash keeps the muzzle flash light off (see port/REPAIRS.md #573).
RUNTIME, PORT. A debug switch, off unless given on the command line; the owner's decision (2026-12-16).

Why: two players with AMD Radeon cards lose the game a tenth of a second after a gunshot in the Facility. A shot asks
MuzzleFlashManager for a light flash (CreateLightFlash, with an intensity, a radius, and a duration from the shot's
flash strength); before every camera's render (BeginRendering, on RenderPipelineManager.beginCameraRendering) the
manager puts its one realtime point light ("Muzzle Flash Light" in each level scene, off in the scene data) on the
strongest flash and switches it on, or switches it off when no flash is left. Small cartridges (.22 LR, 9 mm FMJ 115gr)
ask for a flash whose intensity is 0 or less, so no light is made for them; the .357 from the derringer's 82.6 mm
barrels and the .380 make one. The switch answers one question: does the crash need that light.

What this patch does:
  * adds Footlong.PortCompat.PortMuzzleLight (text in 573_PortMuzzleLight.cs next to this patch) to Footlong: the
    switch, read once from the command line (Off), an engine log line at start when it is given, and Report, a
    notification of every light flash asked for (the Play (Debug) log writes it under the shot);
  * BeginRendering: when Off, its first statement switches the light off (when it is on) and returns. BeginRendering is
    the only code that switches the light on, and it runs before every camera's render, so with the switch nothing can
    leave the light on for a render: not a flash from another caller (a Sosig's gun, a turret, LightFlashTrigger), and
    not the light switched on by anything else. The flashes are still listed and fade as before (UpdateLightFlashes);
  * CreateLightFlash: its first statement reports the flash asked for (position, intensity, radius, duration), before
    the game's own check; with nothing listening that is one null check;
  * BeginRendering's last statement (2026-12-17, two more debug switches for the same report, each off unless given):
    PortMuzzleLight.Adjust(light). -muzzle-light-tiny gives the light the game just switched on a range of 0.01 m (it
    is on, culled, and uploaded as before, but lights almost no pixel); -muzzle-light-dark gives it intensity 0.0001 (not 0,
    which Unity's light culling may leave out; it lights the same tiles and z-bins, so the shaders run the same light
    loops, with no visible colour). Without them Adjust
    returns at its first check. A tree patched before these switches gets only this statement.
Without the switches the game does what it did: BeginRendering and CreateLightFlash run their own statements unchanged.

Nothing of the recovered code is quoted: the two methods are found by their signatures (their parameter names are
read, not assumed) and the light field by its declaration; the new statements go first in each method's body, the
adjustment last in BeginRendering's.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 573
P = 'Footlong/Footlong/MuzzleFlashManager.cs'
TAG = f'// PORT (port/REPAIRS.md #{N})'
HELPER_SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), '573_PortMuzzleLight.cs')
HELPER = 'Footlong/Footlong/PortCompat/PortMuzzleLight.cs'
API = 'global::Footlong.PortCompat.PortMuzzleLight'

if not os.path.exists(path(P)):
    print(f'{N}: MuzzleFlashManager not in this tree - skipped'); sys.exit(0)
if not os.path.exists(HELPER_SRC):
    raise SystemExit(f'{N}: 573_PortMuzzleLight.cs missing next to the patch')

helper = open(HELPER_SRC, encoding='utf-8').read().replace('\r\n', '\n')
if not os.path.exists(path(HELPER)) or read(HELPER).replace('\r\n', '\n') != helper:
    write(HELPER, helper)

s = read(P)
ADJUST = f'{API}.Adjust('
if TAG in s and ADJUST in s:
    print(f'{N}: already applied'); sys.exit(0)
NL = '\r\n' if '\r\n' in s else '\n'

fields = re.findall(r'^[ \t]*private Light (\w+);[ \t]*\r?$', s, re.M)
if len(fields) != 1:
    raise SystemExit(f'{N}: expected one Light field, found {len(fields)}')
light = fields[0]


def body_start(signature_rx, what):
    """(index just after the method's opening brace, indentation of its first statement, the signature's match)"""
    ms = list(re.finditer(signature_rx + r'\s*\{', s))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {what}: x{len(ms)}')
    a = ms[0].end() - 1
    b = _block_end(s, a)
    first = re.search(r'\n([ \t]+)\S', s[a:b])
    if not first:
        raise SystemExit(f'{N}: {what}: an empty body')
    return a + 1, first.group(1), ms[0]


def body_end(signature_rx, what):
    """index of the line break before the line of the method's closing brace (a statement inserted there is the body's
    last), and the indentation of the body's first statement"""
    ms = list(re.finditer(signature_rx + r'\s*\{', s))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {what}: x{len(ms)}')
    a = ms[0].end() - 1
    close = _block_end(s, a) - 1
    k = s.rfind('\n', a, close)
    if k < 0 or s[k + 1:close].strip():
        raise SystemExit(f'{N}: {what}: the closing brace is not on a line of its own')
    if s[k - 1] == '\r':
        k -= 1
    first = re.search(r'\n([ \t]+)\S', s[a:close])
    return k, first.group(1)


def insert(at, indent, lines):
    global s
    s = s[:at] + NL + NL.join(indent + ln if ln else ln for ln in lines) + s[at:]


RENDER_SIG = r'private void BeginRendering\(ScriptableRenderContext \w+, Camera \w+\)'
adjust_lines = [f'{API}.Adjust(this.{light}); {TAG}: -muzzle-light-tiny / -muzzle-light-dark (debug tests): the light as '
                'the game left it, made tiny or dark (nothing without them)']

if TAG in s:
    # a tree patched before the two test switches existed: only their statement is added
    at_end, ind_end = body_end(RENDER_SIG, 'BeginRendering(ScriptableRenderContext, Camera)')
    insert(at_end, ind_end, adjust_lines)
    write(P, s)
    print(f'{N}: MuzzleFlashManager - BeginRendering ends with the -muzzle-light-tiny / -muzzle-light-dark adjustment')
    sys.exit(0)

# CreateLightFlash first: it comes before BeginRendering in the file, but find all before inserting anything
at_flash, ind_flash, m_flash = body_start(
    r'public void CreateLightFlash\(Vector3 (?P<p>\w+), Color \w+, float (?P<i>\w+), float (?P<r>\w+), float (?P<d>\w+)\)',
    'CreateLightFlash(Vector3, Color, float, float, float)')
at_render, ind_render, _ = body_start(RENDER_SIG, 'BeginRendering(ScriptableRenderContext, Camera)')
at_end, ind_end = body_end(RENDER_SIG, 'BeginRendering(ScriptableRenderContext, Camera)')
render_lines = [
    f'if ({API}.Off) {TAG}: -no-muzzle-flash: the muzzle flash light stays off for every render',
    '{',
    f'\tif (this.{light} != null && this.{light}.enabled)',
    '\t{',
    f'\t\tthis.{light}.enabled = false;',
    '\t}',
    '\treturn;',
    '}',
]
flash_lines = [f'{API}.Report({m_flash["p"]}, {m_flash["i"]}, {m_flash["r"]}, {m_flash["d"]}); {TAG}: '
               'the flash asked for, for the debug log (one null check when nothing listens)']
# the later insertion first, so the earlier index stays right
for at, ind, lines in sorted([(at_flash, ind_flash, flash_lines), (at_render, ind_render, render_lines),
                              (at_end, ind_end, adjust_lines)], reverse=True):
    insert(at, ind, lines)
write(P, s)
print(f'{N}: MuzzleFlashManager - -no-muzzle-flash holds the light off in BeginRendering; CreateLightFlash reports each '
      'flash; BeginRendering ends with the -muzzle-light-tiny / -muzzle-light-dark adjustment')
