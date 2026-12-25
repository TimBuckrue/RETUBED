"""Facility.PlayerDied: the game mode extension's OnRunFinished runs inside its try / catch (see port/REPAIRS.md #649).

The machine code (v200609, PlayerDied 0x50913e8) covers the reads of Run, Run.config, the GetMode call (0x5091638),
the extension read, and the virtual OnRunFinished call (0x509169c), with their null throws (0x5091838, 0x509184c,
0x5091860), by one handler at 0x5091874: it tests the thrown object against System.Exception (0x50918a0), logs it with
Debug.LogError (0x50918d0), and goes on at 0x50916a0 with the scoreboard scene transition, the run history entry, and
ClearInProgressRun. The recovered C# had no try (its note says the exception handling was not reconstructed), so an
exception from an extension's OnRunFinished, or a null config or mode, left PlayerDied: after death there was no
scoreboard, no history entry, and the in-progress run was kept. The block from the Run read after the level results
store to the OnRunFinished call is put in try / catch (Exception) with the log, as the machine code has it. Found by
shape inside PlayerDied: the Run local read just after the results store, through the one OnRunFinished call.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 649
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/Facility.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Facility not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
m = re.search(r'private void PlayerDied\(DamageSummary \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: PlayerDied(DamageSummary) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
body = s[a:b]
rx = re.compile(r'(?m)^(?P<i>\t+)\w+\.results = \w+;(?P<eol>\r?\n)(?P<blk>(?P=i)FacilityRun \w+ = Run;\r?\n.*?^(?P=i)\w+\.extension\?\.OnRunFinished\(Run\);\r?\n)', re.S)
ms = list(rx.finditer(body))
if len(ms) != 1:
    raise SystemExit(f'{N}: the OnRunFinished block x{len(ms)} (expected 1)')
g = ms[0]
blk, i, eol = g['blk'], g['i'], g['eol']
if blk.count('\n') > 20 or blk.count('throw new NullReferenceException();') != 3:
    raise SystemExit(f'{N}: the OnRunFinished block does not have the expected shape')
inner = ''.join(('\t' + ln) if ln.strip() else ln for ln in blk.splitlines(True))
new = (f'{i}try {TAG}: the extension call is covered by the handler at 0x5091874{eol}'
       f'{i}{{{eol}'
       f'{inner}'
       f'{i}}}{eol}'
       f'{i}catch (Exception portException{N}) {TAG}: logged, and death goes on to the scoreboard{eol}'
       f'{i}{{{eol}'
       f'{i}\tDebug.LogError(portException{N}); {TAG}{eol}'
       f'{i}}}{eol}')
body = body[:g.start('blk')] + new + body[g.end('blk'):]
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: Facility.PlayerDied runs OnRunFinished inside try / catch (1 block)')
