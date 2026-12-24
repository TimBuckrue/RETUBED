"""PortGameEvents: port-side notifications of gunshots and explosions (the PC spectator camera's shake). RUNTIME, PORT -
not recovered code; the Quest build has no such events.

Where (recovered source, v200584):
* FirearmBase.Fire(Chamber, Barrel): the gunshot sound `i3.PlaySound(e, soundParamsGunshot)` (every shot of a gun the
  player can hold) -> PortGameEvents.RaiseShot(gun position, gun).
* SosigGun.TryToFire(): its gunshot sound `i.PlaySound(e, soundParamsGunshot)` (every sosig shot) -> RaiseShot(Muzzle).
* ChaffExplosion / CleanseExplosion / CryoExplosion / ForceExplosion / FragExplosion / GravSinkExplosion /
  StunExplosion / VoltExplosion .Explode(): first statement -> RaiseExplosion(transform.position, this).

Why a new static event and not the game's own delegates: subscribing extra handlers to the game's instance delegates
changed behavior once (Interactable: the game's delegate removal threw with a foreign handler). These events belong to
the port, have no game listeners, and Raise* calls each subscriber in its own try/catch, so nothing a subscriber does
can reach the game's code path; with no subscriber a Raise is one null check. The game's own statements are unchanged.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

N = 401
TAG = f'// PORT (port/REPAIRS.md #{N})'
NEW = 'Footlong/Footlong/PortCompat/PortGameEvents.cs'
if not os.path.exists(path('Footlong/Footlong/FirearmBase.cs')):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)

SHIM = '''// Port-added (port/REPAIRS.md #401) - NOT recovered code: gunshot / explosion notifications for port features (the
// PC spectator camera's shake). Raised from FirearmBase.Fire, SosigGun.TryToFire and the *Explosion.Explode methods.
// Each subscriber runs in its own try/catch: nothing a subscriber does can reach the game's code path.
using System;
using UnityEngine;

namespace Footlong.PortCompat
{
	public static class PortGameEvents
	{
		// (position, source object)
		public static event Action<Vector3, UnityEngine.Object> Shot;

		public static event Action<Vector3, UnityEngine.Object> Explosion;

		public static void RaiseShot(Vector3 position, UnityEngine.Object source)
		{
			Raise(Shot, position, source);
		}

		public static void RaiseExplosion(Vector3 position, UnityEngine.Object source)
		{
			Raise(Explosion, position, source);
		}

		private static void Raise(Action<Vector3, UnityEngine.Object> handlers, Vector3 position, UnityEngine.Object source)
		{
			if (handlers == null)
			{
				return;
			}
			foreach (Delegate d in handlers.GetInvocationList())
			{
				try
				{
					((Action<Vector3, UnityEngine.Object>)d)(position, source);
				}
				catch (Exception ex)
				{
					Debug.LogException(ex);
				}
			}
		}
	}
}
'''

# FirearmBase.Fire's gunshot sound, found by shape (the Audio singleton's local renumbers: i3 up to v200599, i6 in v200609)
_fb = read('Footlong/Footlong/FirearmBase.cs')
_m = list(re.finditer(r'(?m)^(\t+)(i\d+)\.PlaySound\(e, soundParamsGunshot\);\r?\n', _fb))
if len(_m) != 1 and TAG not in _fb:
    raise SystemExit(f'{N}: FirearmBase.cs: the gunshot PlaySound x{len(_m)} (expected 1)')
_fb_old = _m[0].group(0) if _m else '\0'
_fb_new = (_m[0].group(0) + f'{_m[0].group(1)}global::Footlong.PortCompat.PortGameEvents.RaiseShot(this.transform.position, this); {TAG}: gunshot (spectator shake)\n') if _m else ''

EDITS = [
    ('Footlong/Footlong/FirearmBase.cs', _fb_old, _fb_new),
    ('Footlong/Footlong/SosigGun.cs', _anchor('A1:223:2:0:41:fd2479c6e5703e3a:eae2722e9627cdea3f855125:876101fdc50f20dcdafa55ce'),  # anchor: 2 line(s) of SosigGun.cs, SosigGun.TryToFire
     '\t\t\t\t\ti.PlaySound(e, soundParamsGunshot);\n'
     f'\t\t\t\t\tglobal::Footlong.PortCompat.PortGameEvents.RaiseShot(Muzzle != null ? Muzzle.position : this.transform.position, this); {TAG}: sosig gunshot (spectator shake)\n'),
]
for name in ('ChaffExplosion', 'CleanseExplosion', 'CryoExplosion', 'ForceExplosion', 'FragExplosion', 'GravSinkExplosion',
             'StunExplosion', 'VoltExplosion'):
    EDITS.append((f'Footlong/Footlong/{name}.cs', '\t\tpublic void Explode()\n\t\t{\n',
                  '\t\tpublic void Explode()\n\t\t{\n'
                  f'\t\t\tglobal::Footlong.PortCompat.PortGameEvents.RaiseExplosion(this.transform.position, this); {TAG}: explosion (spectator shake)\n'))

# check every anchor before changing anything
texts = {}
for p, old, new in EDITS:
    s = texts.get(p) or read(p)
    texts[p] = s
    if _resolve(s, TAG) in s:
        continue
    if s.count(_resolve(s, old)) != 1:
        raise SystemExit(f'{N}: {p}: anchor found {s.count(_resolve(s, old))} times (expected 1)')
changed = 0
for p, old, new in EDITS:
    s = texts[p]
    if _resolve(s, TAG) in s:
        continue
    texts[p] = s.replace(_resolve(s, old), new)
    write(p, texts[p])
    changed += 1
print(f'{N}: {changed} raise site(s) added' if changed else f'{N}: raise sites already applied')
os.makedirs(os.path.dirname(path(NEW)), exist_ok=True)
cur = open(path(NEW), encoding='utf-8').read() if os.path.exists(path(NEW)) else None
if cur != SHIM:
    with open(path(NEW), 'w', encoding='utf-8', newline='\n') as f:
        f.write(SHIM)
    print(f'{N}: wrote', NEW)
else:
    print(f'{N}: PortGameEvents.cs already current')
