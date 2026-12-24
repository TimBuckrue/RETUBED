"""MuzzleVFXProfile.VFXObject.ReleaseVfxPrefab: a prefab whose load has not finished is not released (see
port/REPAIRS.md #572). RETIRED in game build v200609 (the game now waits for the load and releases it itself, see
the end of this file); the text below describes v200596 to v200599.

A firearm's barrel (and a muzzle device, a sosig body, the gore manager) takes a reference to its muzzle VFX profile
when it starts: the profile's first reference starts an asynchronous load of every smoke and flash prefab
(BeginLoadPrefab keeps the load request). When the last reference goes (Barrel.OnDestroy -> UnloadMuzzleVFX ->
ReleaseAllPrefabs), each prefab's request releases its handle. The handle of a packed asset exists only once its load
has completed (PackedContentLoadRequest.Complete); before that the request answers null. The machine code
(0x4BF29BC, v200596) reads the request (0x4BF29F4, null: NullReferenceException at 0x4BF2A88), its handle through the
interface (0x4BF2A58), and on a null handle branches to the same throw (cbz 0x4BF2A5C); else Release (0x4BF2A6C) and
the request field cleared (0x4BF2A74). So a firearm destroyed while its muzzle prefabs are still loading throws
NullReferenceException from its OnDestroy, on Quest as on PC (the same managed code): the challenge targets probe
sees it when a challenge ends right after spawning its coach gun. The throw also leaves the rest unreleased: the
profile's other prefabs (ReleaseAllPrefabs' loops, 0x4BF294C / 0x4BF29A4), the firearm's other barrels, and its shot
audio (FirearmBase.OnDestroy), and the content manager later reports their handles as leaked.

The guard: when the request or its handle is null, nothing is released; the request field is cleared as before. With
a handle, the same Release as the original. A load that completes after the release keeps its asset referenced, as the
original leaves it. Nothing a player sees changes: muzzle effects load and play as before, only the exception (and the
leak of the profile's other prefabs, other barrels, and shot audio behind it) is gone.

Nothing is quoted from the recovered code: the one Release call on a load request's Handle inside ReleaseVfxPrefab is
found by its shape.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 572
P = 'Footlong.Content.Definitions/Footlong/Content/MuzzleVFXProfile.cs'
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
if not os.path.exists(path(P)):
    print(f'{N}: MuzzleVFXProfile not in this tree - skipped'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
NL = '\r\n' if '\r\n' in s else '\n'

ms = list(re.finditer(r'public void ReleaseVfxPrefab\(\)\s*\{', s))
if len(ms) != 1:
    raise SystemExit(f'{N}: VFXObject.ReleaseVfxPrefab x{len(ms)}')
a = ms[0].end() - 1
b = _block_end(s, a)
body = s[a:b]

# RETIRED in game build v200609: the game itself now releases the request through IContentLoadRequest.AbandonAndRelease
# (ContentLoadManager.AbandonLoadRequest: waits for a load that has not finished, then releases its handle), which
# covers the case this guard was written for, so the original is kept as the game has it. The patch only checks that
# the game's own release is there; on a build without it (the old single Handle.Release) it stops, so it never passes
# silently.
if re.search(r'^[ \t]*[A-Za-z_]\w*\.AbandonAndRelease\(\);[ \t]*\r?$', body, re.M):
    print(f'{N}: retired - ReleaseVfxPrefab uses the game\'s own AbandonAndRelease since v200609 (nothing to repair)')
    sys.exit(0)
raise SystemExit(f'{N}: ReleaseVfxPrefab has neither the game\'s AbandonAndRelease (v200609) nor a known older shape')
