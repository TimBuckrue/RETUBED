"""FacilityScoreboard: the extracted loot grid runs inside its try / catch, and a null campaign level throws after its log (see port/REPAIRS.md #653).

Start (v200609, 0x509ff30): the reads of this.level and its results (with their null throws at 0x50a0f58 and
0x50a0f70) and the SetUpLootGrid call (0x50a0968) are covered by one handler at 0x50a0f90. It tests the thrown object
against System.Exception (0x50a0fbc), logs the literal at 0x50a0ffc and then the exception (0x50a1008, 0x50a1014),
and resumes at 0x50a096c, the score display. The recovered C# had no try (its note says the exception handling was
not reconstructed), so a loot entry that failed to restore (SetUpLootGrid logs and rethrows) ended Start: no score
lines, no XP award, no buttons, no leaderboards, and no music. The call is put in try / catch (Exception) with the two
logs, as the machine code has it.

SetUpCampaignScoreboard (0x50a1c64): a null entry in a baked biome's levels logs its error (0x50a1e64) and then falls
into the test of the level against this.level and of its played flag: with this.level set it reads the null level and
throws (0x50a1e68 ldr this.level, 0x50a1e6c cbnz to the null-reference thrower); only with this.level null does the
loop go on. The recovered C# logged in an else branch and went on. The else branch now throws after the log when
this.level is set, as the machine code does.

Found by shape: in Start, the this.level / results reads around the one SetUpLootGrid call through the jump after
them; in SetUpCampaignScoreboard, the one else branch that holds only a Debug.LogError.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 653
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/FacilityScoreboard.cs'
MSG = 'Error when showing extracted loot. See next error for details'
if not os.path.exists(path(P)):
    print(f'{N}: FacilityScoreboard not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)

# 1. Start: the loot grid inside try / catch
m = re.search(r'private unsafe void Start\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: Start() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
rx = re.compile(r'(?m)^(?P<i>\t+)FacilityRun\.Level (?P<l>\w+) = this\.level;(?P<eol>\r?\n)'
                r'(?P=i)if \((?P=l) != null\)\r?\n(?P=i)\{\r?\n'
                r'(?P=i)\tFacilityRun\.Level\.Results (?P<r>\w+) = (?P=l)\.results;\r?\n'
                r'(?P=i)\tif \((?P=r) != null\)\r?\n(?P=i)\t\{\r?\n'
                r'(?P=i)\t\tSetUpLootGrid\((?P=r)\.extractedLoot\);\r?\n'
                r'(?P=i)\t\tgoto (?P<lab>IL_\w+);\r?\n'
                r'(?P<rest>.*?)^(?P=i)goto IL_\w+;\r?\n', re.S)
ms = list(rx.finditer(body))
if len(ms) != 1:
    raise SystemExit(f'{N}: the loot grid block x{len(ms)} (expected 1)')
g = ms[0]
if g['rest'].count('throw new NullReferenceException();') != 2 or g['rest'].count('\n') > 14:
    raise SystemExit(f'{N}: the loot grid block does not have the expected shape')
i, eol = g['i'], g['eol']
new = (f'{i}try {TAG}: the loot grid is covered by the handler at 0x50a0f90{eol}{i}{{{eol}'
       f'{i}\tSetUpLootGrid(this.level.results.extractedLoot); {TAG}: the level and results reads are covered too{eol}'
       f'{i}}}{eol}'
       f'{i}catch (Exception portException{N}) {TAG}: logged, and the scoreboard goes on{eol}{i}{{{eol}'
       f'{i}\tDebug.LogError("{MSG}"); {TAG}{eol}'
       f'{i}\tDebug.LogError(portException{N}); {TAG}{eol}'
       f'{i}}}{eol}'
       f"{i}goto {g['lab']}; {TAG}{eol}")
body = body[:g.start()] + new + body[g.end():]
s = s[:a] + body + s[b:]

# 2. SetUpCampaignScoreboard: a null level throws after its log when this.level is set
m = re.search(r'private void SetUpCampaignScoreboard\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: SetUpCampaignScoreboard() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
rx = re.compile(r'(?m)^(?P<i>\t+)else\r?\n(?P=i)\{\r?\n(?P=i)\tDebug\.LogError\("[^"\n]*"\);(?P<eol>\r?\n)(?P=i)\}\r?\n')
ms = list(rx.finditer(body))
if len(ms) != 1:
    raise SystemExit(f'{N}: the null level else branch x{len(ms)} (expected 1)')
g = ms[0]
i, eol = g['i'], g['eol']
log_end = g.end() - len(f'{i}}}') - len(eol)
ins = (f'{i}\tif (this.level != null) {TAG}: the null level is then read for its played flag{eol}'
       f'{i}\t{{{eol}{i}\t\tthrow new NullReferenceException(); {TAG}{eol}{i}\t}}{eol}')
body = body[:log_end] + ins + body[log_end:]
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: FacilityScoreboard: Start shows the loot grid inside try / catch, SetUpCampaignScoreboard throws on a null level (2 sites)')
