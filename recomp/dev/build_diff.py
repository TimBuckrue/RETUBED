"""The first look at a new game build: what changed in its files, and whether the engine moved.

    python build_diff.py <old build folder> <new build folder>

A build folder is what `recomp/headset.py extract` (or a copy from the store client's install) leaves: the APK
com.rustltd.h3vr2.apk and the folder com.rustltd.h3vr2/ with the content containers (*.hdog: footlong.base, the
pre-order pack, ...). Prints the APK entries that differ (by size and CRC, read from the zip directories, so it takes
seconds), the verdict on the engine (lib/arm64-v8a/libunity.so: when it differs, the empty player, the Unity packages,
and recomp/assemblies.json move first, see UPDATING.md), and each content container: the same bytes, different, new,
or gone (the pre-order pack is pinned in recomp/headset.py: a different one needs a look before the release).
Standard library only; reads files, changes nothing. Exit 2 when the engine changed.
"""
import hashlib
import os
import sys
import zipfile

APK = 'com.rustltd.h3vr2.apk'
CONTENT = 'com.rustltd.h3vr2'
ENGINE = ('lib/arm64-v8a/libunity.so', 'lib/arm64-v8a/libmain.so')


def entries(apk):
    with zipfile.ZipFile(apk) as z:
        return {i.filename: (i.file_size, i.CRC) for i in z.infolist()}


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(8 << 20), b''):
            h.update(b)
    return h.hexdigest()


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    old, new = sys.argv[1], sys.argv[2]
    a, b = entries(os.path.join(old, APK)), entries(os.path.join(new, APK))
    diff = sorted(n for n in set(a) | set(b) if a.get(n) != b.get(n))
    print(f'APK: {len(diff)} of {len(set(a) | set(b))} entries differ')
    for n in diff:
        st = 'new' if n not in a else 'gone' if n not in b else f'{a[n][0]} -> {b[n][0]} bytes'
        print(f'    {n}  ({st})')
    engine = [n for n in ENGINE if a.get(n) != b.get(n)]
    print('engine: ' + (f'CHANGED ({", ".join(engine)}): move the empty player, the Unity packages, and '
                        'recomp/assemblies.json first' if engine else 'unchanged'))
    oc, nc = os.path.join(old, CONTENT), os.path.join(new, CONTENT)
    names = sorted(set(os.listdir(oc) if os.path.isdir(oc) else []) | set(os.listdir(nc) if os.path.isdir(nc) else []))
    print('content containers:')
    for n in names:
        if not n.endswith('.hdog'):
            continue
        po, pn = os.path.join(oc, n), os.path.join(nc, n)
        if not os.path.isfile(po):
            print(f'    {n}: new ({os.path.getsize(pn)} bytes)')
        elif not os.path.isfile(pn):
            print(f'    {n}: gone')
        elif os.path.getsize(po) != os.path.getsize(pn):
            print(f'    {n}: different ({os.path.getsize(po)} -> {os.path.getsize(pn)} bytes)')
        else:
            print(f'    {n}: ' + ('the same bytes' if sha(po) == sha(pn) else f'different (same size, {os.path.getsize(pn)} bytes)'))
    return 2 if engine else 0


if __name__ == '__main__':
    sys.exit(main())
