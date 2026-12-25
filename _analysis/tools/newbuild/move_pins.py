"""Move the build pins from one game build to the next (recomp/docs/UPDATING.md step 9): replaces the old build's
name, hashes, sizes and version names by the new build's in the files recomp/dev/check_pins.py names. Prints what it
changed; run check_pins.py afterwards.

    python _analysis/tools/newbuild/move_pins.py <old build> <new build> [old=new ...]
The values are read from the two builds' files (<build>/com.rustltd.h3vr2.apk and .../footlong.base.hdog): build
name and number, hashes, sizes, CRC, the versionName and the version the game's menu shows. Besides the pinned files
it moves, by the lists in recomp/dev/check_pins.py, the docs that state the supported build, the export allow-list's
and the leak scanner's exceptions' per-build file names, the leak scanner's source path, the probes that expect the
menu version, and adds the new build's .gitignore lines. The update's name in the docs ("Update N - ...") is not
derivable: change it by hand (check_pins.py reminds).
"""
import hashlib
import io
import os
import re
import sys
import zipfile
import zlib

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
old, new = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(ROOT, 'recomp', 'dev'))
import check_pins as CP  # noqa: E402  (the lists of places that name the build)
FILES = ['recomp/supported.json', 'recomp/release/release_pins.json', 'recomp/release/recomplauncher.json',
         'recomp/player/convert_content.py', 'recomp/release/rl_build.py', 'recomp/release/build_release.py',
         'recomp/derive/tables.py', 'port/GAME_VERSION'] + CP.DOCS + CP.EXPORT_LISTS + [CP.SCANNER] + CP.MENU_PROBES


def facts(build):
    apk = os.path.join(ROOT, build, 'com.rustltd.h3vr2.apk')
    data = os.path.join(ROOT, build, 'com.rustltd.h3vr2', 'footlong.base.hdog')

    def sha(path):
        h = hashlib.sha256()
        with open(path, 'rb') as f:
            for b in iter(lambda: f.read(1 << 20), b''):
                h.update(b)
        return h.hexdigest()

    def crc(path):
        c = 0
        with open(path, 'rb') as f:
            for b in iter(lambda: f.read(1 << 20), b''):
                c = zlib.crc32(b, c)
        return '%08x' % c

    z = zipfile.ZipFile(apk)
    d = z.read('assets/bin/Data/data.unity3d')
    return {'build': build, 'number': build[1:], 'apk_sha': sha(apk), 'apk_size': str(os.path.getsize(apk)), 'apk_crc': crc(apk),
            'data_sha': sha(data), 'data_size': str(os.path.getsize(data)), 'unity3d_sha': hashlib.sha256(d).hexdigest(),
            'version_name': CP.version_name(apk), 'menu_version': CP.menu_version(apk)}


a, b = facts(old), facts(new)
pairs = []
for k in a:
    if a[k] != b[k]:
        pairs.append((a[k], b[k]))
        if k.endswith('sha') or k.endswith('crc'):
            pairs.append((a[k].upper(), b[k].upper()))
for extra in sys.argv[3:]:           # e.g. 20261204F=20261210B
    x, y = extra.split('=')
    pairs.append((x, y))
for rel in FILES:
    p = os.path.join(ROOT, rel)
    if not os.path.isfile(p):
        print(f'   - (not there)    {rel}')
        continue
    s = io.open(p, encoding='utf-8', newline='').read()
    t, n = s, 0
    for x, y in pairs:
        c = len(re.findall(r'(?<![0-9A-Za-z])' + re.escape(x) + r'(?![0-9A-Za-z])', t))
        if c:
            t = re.sub(r'(?<![0-9A-Za-z])' + re.escape(x) + r'(?![0-9A-Za-z])', y, t)
            n += c
    if t != s:
        io.open(p, 'w', encoding='utf-8', newline='').write(t)
    print(f'{n:4} replacements  {rel}')

# the new build's folders out of git, as the old build's are
gi = os.path.join(ROOT, CP.GITIGNORE)
text = io.open(gi, encoding='utf-8', newline='').read()
have = set(ln.strip() for ln in text.splitlines())
add = [ln for ln in CP.gitignore_lines(new) if ln not in have]
if add:
    nl = '\r\n' if '\r\n' in text else '\n'
    io.open(gi, 'w', encoding='utf-8', newline='').write(text + ('' if text.endswith(nl) else nl) + nl.join(add) + nl)
print(f'{len(add):4} lines added     {CP.GITIGNORE}')
