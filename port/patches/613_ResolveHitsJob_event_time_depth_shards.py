"""ResolveHitsJob.Execute (repair #043's rebuild): event time, duplicate and depth seed, shard count as the machine code has
them (see port/REPAIRS.md #613).

Three of #043's inferences, read against the machine code (v200609, Execute 0x4bc592c) by the machine code comparison
sweep and again here:
  * event time: after this step's SubtractDeltaTime (0x4bc7388) the job reads CurTime (0x4bc73fc) and the step's
    remaining time (0x4bc7400) and stores CurTime - remaining (0x4bc7664, `fsub d0, d8, d9`) as the Time of every event
    it adds, the hit events (0x4bc8d00) and the Move event (0x4bc7ac8). #043 used CurTime;
  * duplicate check and depth: the type, depth, and hit of the event that was last before the step are written once
    (0x4bc7450, 0x4bc7458, the copy at 0x4bc7440) and only read in the per-hit loop (0x4bc8a00, 0x4bc8b74). #043 updated
    them after each event it added, so two hits in one step got depths last+1 and last+2 where the game gives last+1 to
    both, and the duplicate test compared with the wrong event;
  * shard count: from the generator's state before its xorshift step (0x4bc8d58 keeps the old state, 0x4bc8da8 takes its
    top bit), as Unity.Mathematics Random.NextState returns the state it had. #043 took the bit after the step.
The fourth difference the sweep noted (the game reads the buffer's last event with no test for an empty buffer) is
kept as #043 has it: the buffer always holds the spawn event, and reading before its first element is not repeatable.

Found in #043's rebuilt text (our own code) by shape; each changed line carries this repair's tag.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 613
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong.Ballistics/Footlong/Ballistics/ResolveHitsJob.cs'
if not os.path.exists(path(P)):
    print(f'{N}: ResolveHitsJob not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
if 'REBUILT BY HAND (port/REPAIRS.md #043)' not in s:
    raise SystemExit(f'{N}: repair #043\'s rebuild is not in the tree')


def one(rx, what):
    ms = list(re.finditer(rx, s, re.M))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {what} x{len(ms)} (expected 1)')
    return ms[0]


# 1. the event time, read where the machine code reads it (after the step's subtraction, before the last event)
m = one(r'^(?P<i>\t+)ProjectileEvent last = [^\n]*\r?\n', 'the read of the last event')
eol = '\r\n' if m.group(0).endswith('\r\n') else '\n'
ins = f"{m['i']}double eventTime = CurTime - (double)stepRemaining.RemainingDeltaTime; {TAG}: every event's Time{eol}"
s = s[:m.start()] + ins + s[m.start():]
# both event constructions take it
for what, rx in (('the hit event', r'(?P<a>events\.Add\(new ProjectileEvent\(entity, vBefore, [^\n]*?, type, )CurTime(?P<b>, insideId, depth\)\);)'),
                 ('the Move event', r'(?P<a>events\.Add\(new ProjectileEvent\(entity, oldVel, [^\n]*?, ProjectileEventType\.Move, )CurTime(?P<b>, insideCollider, last\.Depth\)\);)')):
    x = one(rx, what)
    s = s[:x.start()] + x['a'] + 'eventTime' + x['b'] + f' {TAG}: CurTime minus the time left in the step' + s[x.end():]
# 2. the seed of the duplicate check and the depth is not updated by a new event
x = one(r'^(?P<i>\t+)lastType = type;\r?\n(?P=i)lastDepth = depth;\r?\n(?P=i)lastHit = hit;(?P<eol>\r?\n)', 'the per-event update of the seed')
s = s[:x.start()] + f"{x['i']}{TAG}: the type, depth, and hit of the event before the step stay the seed for every hit{x['eol']}" + s[x.end():]
# 3. the shard count from the state before the xorshift step
x = one(r'^(?P<i>\t+)rand\.state \^= rand\.state << 13;\r?\n', 'the xorshift step')
s = s[:x.start()] + f"{x['i']}uint statePrev = rand.state; {TAG}: NextState returns the state before the step{eol}" + s[x.start():]
x = one(r'(?P<a>int shards = \(int\)\(\()rand\.state(?P<b> >> 31\) \+ 3\);)', 'the shard count')
s = s[:x.start()] + x['a'] + 'statePrev' + x['b'] + f' {TAG}: from the state before the step' + s[x.end():]
write(P, s)
print(f'{N}: ResolveHitsJob - event time CurTime minus the remaining step, the seed kept for every hit, shards from the old state')
