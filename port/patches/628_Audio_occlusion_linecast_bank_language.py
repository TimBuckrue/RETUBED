"""Audio: one occlusion linecast per query, and the audio language setting is dereferenced (see port/REPAIRS.md #628).

GetOcclusionFromPlayer(Vector3, SoundZone, AudioOcclusionGroup): the machine code (v200609, 0x4c59060) makes exactly
one Physics.Linecast (0x4c5916c), after the occlusion mask conversion (0x4c59130) and before the sound zone compares,
keeps the result in w23 (0x4c59174), and passes it as linecastOccluded (0x4c591f0) to the tail call. The recovered C#
made that linecast, threw the result away, and made a second identical one inside the call's arguments: the same
answer, but two physics queries per occlusion check. The first call's result is now kept in a local and passed on.

GetBankLanguage: the machine code (0x4c58258) looks up "audioLanguage" in the settings dictionary (0x4c582cc) and
null-checks the returned setting (0x4c582d0, to the NullReferenceException thrower) before returning English
(0x4c582d8): the original read a member of the setting and folded every outcome to English. The recovered C# dropped
that dereference. The dictionary is only filled from settings that are dereferenced on the way in, so nothing a player
sees changes; the setting's language field is now read, which throws for a null entry as the machine code does.

Found by shape: the discarded Physics.Linecast statement in GetOcclusionFromPlayer and the identical call in its
return; the discarded dictionary read in GetBankLanguage.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 628
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Audio.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Audio not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)

# 1. GetOcclusionFromPlayer: one linecast
m = re.search(r'public float GetOcclusionFromPlayer\(Vector3 \w+, SoundZone \w+, AudioOcclusionGroup \w+\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: GetOcclusionFromPlayer(Vector3, SoundZone, AudioOcclusionGroup) not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
lc = list(re.compile(r'(?m)^(?P<i>\t+)(?P<call>Physics\.Linecast\(\w+, \w+, \w+\));(?P<eol>\r?\n)').finditer(s, a, b))
if len(lc) != 1:
    raise SystemExit(f'{N}: the discarded Linecast statement x{len(lc)} (expected 1)')
lc = lc[0]
var = f'portLinecast{N}'
ret = list(re.compile(r'(?m)^(?P<i>\t+)return GetOcclusionFromPlayer\(.*' + re.escape(lc['call']) + r'.*;(?P<eol>\r?\n)').finditer(s, lc.end(), b))
if len(ret) != 1:
    raise SystemExit(f'{N}: the return with the second Linecast x{len(ret)} (expected 1)')
ret = ret[0]
line = s[ret.start():ret.end()].rstrip('\r\n')
if line.count(lc['call']) != 1:
    raise SystemExit(f'{N}: the return line does not hold exactly one Linecast')
newret = line.replace(lc['call'], var) + f" {TAG}: the one linecast's result" + ret['eol']
s = (s[:lc.start()] + f"{lc['i']}bool {var} = {lc['call']}; {TAG}: one linecast, its result kept{lc['eol']}"
     + s[lc.end():ret.start()] + newret + s[ret.end():])

# 2. GetBankLanguage: the setting is dereferenced
m = re.search(r'public FmodBankLanguage GetBankLanguage\(\)\s*\{', s)
if not m:
    raise SystemExit(f'{N}: GetBankLanguage() not found')
a, b = m.end() - 1, _block_end(s, m.end() - 1)
rd = list(re.compile(r'(?m)^(?P<i>\t+)_ = (?P<e>Singleton<Footlong\.Settings>\.I\.settings\["audioLanguage"\]);(?P<eol>\r?\n)').finditer(s, a, b))
if len(rd) != 1:
    raise SystemExit(f'{N}: the discarded audioLanguage read x{len(rd)} (expected 1)')
rd = rd[0]
s = s[:rd.start()] + f"{rd['i']}_ = {rd['e']}.language; {TAG}: the setting is dereferenced{rd['eol']}" + s[rd.end():]
write(P, s)
print(f'{N}: Audio makes one occlusion linecast and dereferences the audio language setting (2 sites)')
