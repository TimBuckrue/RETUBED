"""Developer tool: what a new game build adds to the content, by kind, for the probes of a new build.

    python recomp/dev/new_content.py <old footlong.base.hdog> <new footlong.base.hdog> [--out recomp/player/new_items.json]
                                     [--diff <entries_diff.json>] [--summary]

Compares the two builds' content containers (recomp/player/hdog.py reads them):
  entries   the container manifests by name: new, gone, and changed (by size) entries; written with --diff in the shape
            of the hand-made comparison of the v200609 move ({"new": {name: [size, fourcc]}, "gone": ..., "changed":
            {name: [old size, new size]}})
  kinds     each new bundle's MonoBehaviour classes (its script references resolved against the MonoScripts of the
            module's base bundle, footlong.base), sorted into a kind by the rules in KINDS below: firearms by action
            (self-loading, pump, pump and semi-automatic, breach loading, revolver, bolt action), melee, gloves and other
            wearables, mounts (muzzle devices, adapters with a mount of their own, attachments, bayonets), store boxes,
            plain items (generic parts only), rooms, scenes, shared asset bundles
  claims    a new or changed bundle that carries a class a dedicated probe is written for (CLAIMS: SPASPumpHandle ->
            spas, MeatmasGiftSpawner -> meatmas, ...) goes to that probe; a class the old build's base bundle does not
            have and no probe claims is reported as a new kind
  coverage  every kind names the probe that takes it (COVER); a kind no probe takes is "new kind, not covered", which
            the probes report as a failed check, so a new mechanism cannot pass untested

The list (--out, default recomp/player/new_items.json) is what selftest.py passes to the probes of a new build
(-porttest-new-items): newguns takes the firearms, knuckles the melee items, gloves the wearables, adapters the mounts,
newitems the store boxes and plain items. An item's name is its bundle's name without the module prefix, which is its
ItemDef's name (the probes fail loudly when no ItemDef has that name).

Reads only the two containers; writes only --out and --diff. Needs UnityPy (recomp/player/requirements-content.txt).
"""
import argparse
import io
import json
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'player')))
import hdog  # noqa: E402

MODULE = 'footlong.base'
PREFIX = MODULE + '_'
GENERIC = {'GrabPoint', 'Interactable', 'SerializableObjectRoot', 'Storable', 'Throwable', 'VirtualRigidbody', 'VirtualJoint',
           'Grip', 'Volume', 'HandPoseAsset', 'MenuToggleableVisuals', 'WiggleJoint', 'FirearmAiming', 'SurfaceMaterial'}
FIREARM_CLASSES = {'SelfLoadingFirearm', 'BreachLoadingFirearm', 'Revolver', 'BoltActionFirearm'}
# the firearm classes the game has; a firearm of another (a new FirearmBase subclass) is a new kind
KNOWN_FIREARM_BASES = FIREARM_CLASSES | {'ProjectileTestingToolgun'}

# a class that a dedicated probe is written for: the probe also tests the bundles carrying it; an OWNER probe takes
# such a bundle instead of the kind's general probe (the SPAS-12 goes to spas, not newguns)
OWNERS = {'spas'}
CLAIMS = {
    'SPASPumpHandle': 'spas', 'SPASActionLock': 'spas',
    'MeatmasGiftSpawner': 'meatmas',
    'MagazineCarrierHoldOpenReleaseTrigger': 'carrierholdopen',
    'ARStockFrictionLock': 'newguns',
    'MaterialRandomizer': 'meatmas',
}

# kind -> the probe that takes it
COVER = {
    'firearm.selfloading': 'newguns', 'firearm.pump': 'newguns', 'firearm.pumpsemi': 'newguns',
    'firearm.breach': 'newguns', 'firearm.revolver': 'newguns', 'firearm.boltaction': 'newguns',
    'melee': 'knuckles',
    'wearable.gloves': 'gloves', 'wearable.other': 'gloves',
    'mount.adapter': 'adapters', 'mount.muzzle': 'adapters', 'mount.attachment': 'adapters', 'mount.bayonet': 'adapters',
    'storebox': 'newitems', 'item.plain': 'newitems',
    'room': 'facility',            # rooms: the Facility probes generate levels from them (when the generator picks one)
    'scene': 'boot',               # a new scene bundle: listed; the probe that loads it must be named by hand
    'shared': None,                # shared asset bundles (dedup_*): textures and meshes only, not judged
}


def kind_of(classes):
    """the kind of a bundle from its MonoBehaviour classes (a set of names); None for a kind the rules do not know"""
    fa = classes & KNOWN_FIREARM_BASES
    if fa:
        if 'SelfLoadingFirearm' in fa:
            if 'SPASPumpHandle' in classes: return 'firearm.pumpsemi'
            if 'ActionLock' in classes: return 'firearm.pump'
            return 'firearm.selfloading'
        if 'BreachLoadingFirearm' in fa: return 'firearm.breach'
        if 'Revolver' in fa: return 'firearm.revolver'
        if 'BoltActionFirearm' in fa: return 'firearm.boltaction'
        return None
    if 'MeleeWeapon' in classes: return 'melee'
    if 'Wearable' in classes:
        return 'wearable.gloves' if classes & {'Gloves', 'GlovesFloppyFingers'} else 'wearable.other'
    if 'BayonetAttachment' in classes: return 'mount.bayonet'
    if 'Attachment' in classes:
        if 'AttachmentMount' in classes: return 'mount.adapter'
        if 'MuzzleDevice' in classes: return 'mount.muzzle'
        return 'mount.attachment'
    if 'StoreBox' in classes: return 'storebox'
    if 'RoomInstance' in classes: return 'room'
    if classes and classes <= GENERIC: return 'item.plain'
    return None


class Container:
    def __init__(self, path):
        import UnityPy
        UnityPy.config.FALLBACK_UNITY_VERSION = '6000.3.3f1'
        self.UnityPy = UnityPy
        self.path = path
        self.manifest = {e['name']: e for e in hdog.manifest(path)}
        self._scripts = None

    def load(self, name):
        e = self.manifest[name]
        return self.UnityPy.load(io.BytesIO(hdog.read_bundle(e['off'], e['size'], self.path)))

    def scripts(self):
        """{MonoScript path id: class name} from the module's base bundle"""
        if self._scripts is None:
            self._scripts = {}
            for o in self.load(MODULE).objects:
                if o.type.name == 'MonoScript':
                    self._scripts[o.path_id] = o.read().m_ClassName
        return self._scripts

    def classes(self, name):
        """(set of MonoBehaviour class names, unresolved count, is a scene bundle)"""
        env = self.load(name)
        out, unresolved, scene = set(), 0, False
        for o in env.objects:
            t = o.type.name
            if t == 'AssetBundle':
                try:
                    scene = bool(o.read().m_IsStreamedSceneAssetBundle)
                except Exception:
                    pass
            elif t == 'MonoBehaviour':
                try:
                    s = o.read(check_read=False).m_Script
                except Exception:
                    unresolved += 1
                    continue
                cn = self.scripts().get(s.m_PathID)
                if cn: out.add(cn)
                else: unresolved += 1
        return out, unresolved, scene


def entry_hash(path, e):
    import hashlib
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        f.seek(e['off']); left = e['size']
        while left > 0:
            b = f.read(min(left, 8 << 20))
            if not b: break
            h.update(b); left -= len(b)
    return h.hexdigest()


def diff_entries(old, new):
    """new, gone, and changed entries by name; an entry of the same size counts as changed when its bytes differ"""
    o, n = old.manifest, new.manifest
    changed = {}
    for k, v in n.items():
        if k not in o: continue
        if o[k]['size'] != v['size'] or entry_hash(old.path, o[k]) != entry_hash(new.path, v):
            changed[k] = [o[k]['size'], v['size']]
    return {'new': {k: [v['size'], v['fourcc']] for k, v in n.items() if k not in o},
            'gone': {k: [v['size'], v['fourcc']] for k, v in o.items() if k not in n},
            'changed': changed}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('old'); ap.add_argument('new')
    ap.add_argument('--out', default=os.path.normpath(os.path.join(HERE, '..', 'player', 'new_items.json')))
    ap.add_argument('--diff', help='also write the entries comparison here')
    ap.add_argument('--summary', action='store_true', help='print the list by kind')
    a = ap.parse_args()
    old, new = Container(a.old), Container(a.new)
    d = diff_entries(old, new)
    if a.diff:
        json.dump(d, open(a.diff, 'w', encoding='utf-8'), indent=1)
    old_classes = set(old.scripts().values())
    new_classes = set(new.scripts().values())
    added_classes = sorted(new_classes - old_classes)
    items, notes = [], []
    for name in sorted(d['new']):
        if not name.startswith(PREFIX) or d['new'][name][1] not in ('UABR', 'UABP'):
            continue
        short = name[len(PREFIX):]
        if short.startswith('dedup_'):
            items.append({'name': short, 'bundle': name, 'kind': 'shared', 'probe': None, 'classes': []})
            continue
        cls, unresolved, scene = new.classes(name)
        kind = 'scene' if scene else kind_of(cls)
        claimed = sorted({CLAIMS[c] for c in cls if c in CLAIMS})
        owner = [p for p in claimed if p in OWNERS]
        probe = owner[0] if owner else (COVER.get(kind) if kind else None)
        items.append({'name': short, 'bundle': name, 'kind': kind or 'new kind, not covered', 'probe': probe,
                      'claimed_by': claimed, 'classes': sorted(cls - GENERIC), 'unresolved_scripts': unresolved})
    # changed bundles (scenes, rooms): new classes they now carry
    changed = []
    for name in sorted(d['changed']):
        if not name.startswith(PREFIX) or name[len(PREFIX):].startswith('dedup_') or new.manifest[name]['fourcc'] not in ('UABR', 'UABP'):
            continue
        if name == MODULE:
            continue
        cls_new, _, scene = new.classes(name)
        cls_old, _, _ = old.classes(name)
        gained = sorted(cls_new - cls_old)
        if gained:
            changed.append({'bundle': name, 'scene': scene, 'gained_classes': gained,
                            'claimed_by': sorted({CLAIMS[c] for c in gained if c in CLAIMS}),
                            'not_claimed': [c for c in gained if c not in CLAIMS and c in added_classes]})
    uncovered = [i for i in items if i['probe'] is None and i['kind'] != 'shared']
    new_unclaimed = [c for c in added_classes if c not in CLAIMS]
    out = {'old': os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(a.old)))) or a.old,
           'new': os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(a.new)))) or a.new,
           'items': items, 'changed_bundles': changed, 'added_classes': added_classes,
           'added_classes_not_claimed': new_unclaimed,
           'not_covered': [i['name'] for i in uncovered]}
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(out, open(a.out, 'w', encoding='utf-8'), indent=1)
    by = Counter(i['kind'] for i in items)
    print(f'{len(d["new"])} new, {len(d["gone"])} gone, {len(d["changed"])} changed entries; '
          f'{len(items)} new bundles of the module: ' + ', '.join(f'{k} {v}' for k, v in sorted(by.items())))
    if a.summary:
        for k in sorted(by):
            if k == 'shared': continue
            print(f'  {k}: ' + ', '.join(f'{i["name"]}' + (f' (-> {i["probe"]})' if i['probe'] != COVER.get(k) else '') for i in items if i['kind'] == k))
        for c in changed:
            print(f'  changed {c["bundle"]}: gained {", ".join(c["gained_classes"])}' + (f' (claimed by {", ".join(c["claimed_by"])})' if c['claimed_by'] else ''))
        print(f'  classes new in this build: {", ".join(added_classes) or "none"}')
    if uncovered or new_unclaimed:
        print(f'NOT COVERED: items {", ".join(i["name"] for i in uncovered) or "none"}; new classes no probe claims: '
              f'{", ".join(new_unclaimed) or "none"} (the probes report these as failed checks)')
    print(f'wrote {a.out}')


if __name__ == '__main__':
    main()
