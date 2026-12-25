"""CampaignItem.Setup / OnDestroy: the combined and removed delegates are cast, not tested with as (see port/REPAIRS.md #641).

The machine code (v200609) of Setup (0x4c74780) and OnDestroy (0x4c74b10) stores the result of Delegate.Combine
(0x4c74898) and Delegate.Remove (0x4c74b90) into the list's OnCampaignChanged through a castclass: a null result stores
null, a non-null one goes through IsInst against Action<FacilityCampaign> (0x4c748ac / 0x4c74ba4) and a failure reaches
the InvalidCastException thrower (0x4c748d8 / 0x4c74bd0). The recovered C# used `as`, which would store null instead of
throwing. Combine and Remove of Action<FacilityCampaign> delegates always return that type or null, so nothing a player
can do tells the two apart; the cast is put back as the machine code has it. Found by shape: the one `obj as
Action<FacilityCampaign>` store into _list.OnCampaignChanged in each of Setup and OnDestroy.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 641
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/CampaignItem.cs'
if not os.path.exists(path(P)):
    print(f'{N}: CampaignItem not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
n = 0
for sig, va in ((r'public void Setup\(FacilityCampaign \w+, CampaignList \w+\)\s*\{', '0x4c748ac'),
                (r'private void OnDestroy\(\)\s*\{', '0x4c74ba4')):
    ms = list(re.finditer(sig, s))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {sig} x{len(ms)} (expected 1)')
    a = ms[0].end() - 1
    b = _block_end(s, a)
    rx = re.compile(r'(?m)^(?P<i>\t+)_list\.OnCampaignChanged = (?P<v>\w+) as Action<FacilityCampaign>;\n')
    cs = list(rx.finditer(s, a, b))
    if len(cs) != 1:
        raise SystemExit(f'{N}: the as-store in {sig} x{len(cs)} (expected 1)')
    x = cs[0]
    new = f"{x['i']}_list.OnCampaignChanged = (Action<FacilityCampaign>){x['v']}; {TAG}: castclass ({va}, then the InvalidCastException thrower)\n"
    s = s[:x.start()] + new + s[x.end():]
    n += 1
write(P, s)
print(f'{N}: CampaignItem - Setup and OnDestroy cast the delegate ({n} sites)')
