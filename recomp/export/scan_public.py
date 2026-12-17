"""Leak scanner for the public RETUBED tree: FAILS (exit 1) on anything that must not be published.

usage: python recomp/export/scan_public.py <dir> [--game-src DIR ...] [--no-game-src] [--exceptions FILE]
                                           [--name NAME ...] [--no-local-identity] [--max-bytes N] [--json FILE]

Rules (each finding names the rule, the file and the line; personal values are masked in the output):
  recovered-source   a file equal to, or partly copied from, recovered game source: whole-file hash (whitespace-
                     normalized) and shingles of 6 consecutive non-trivial lines, against --game-src (default:
                     _analysis/v200599/rewind_out/src) and the repaired versions of the same files (--patched-src,
                     default port/src; files a repair adds are not recovered source). Also counts long single lines.
  binary             a file that is not UTF-8 text (NUL bytes / undecodable), unless its extension is in BINARY_OK
  vendor-file        vendor or game binaries by name / extension: *.dll *.so *.exe *.pdb *.bank *.unity3d *.hdog
                     *.apk *.obb *.assets *.resS *.resource *.bundle; names with fmod, atmoky, haptics_sdk, UnityPlayer
  secret             high-entropy base64 / hex literals (>= 40 / >= 32 characters), private-key blocks, common token
                     formats, an editor m_AuthToken value, and the FMOD key variable (PORTTEST_FMOD_KEY) assigned a
                     literal in any language. The key itself is unknown to this tool and never searched for by value.
  personal           the local Windows user name, machine name, git identity, Wi-Fi profile names (Windows, if
                     netsh is available), --name values, e-mail addresses (not @example.*), device serial lines
                     (adb), game-save files (the save components' names, *.json.gz, *.sav) and a copied
                     recomp_settings.json
  abs-path           absolute local paths (drive letters, UNC shares, home folders under /home or /Users, /mnt/<drive>)
  log                log files (*.log, Player.log-like names) and text that is mostly time-stamped log lines
  oversized          files over --max-bytes (default 1 MB)
Exceptions (recomp/export/scan_exceptions.tsv): `<path glob> TAB <rule> TAB <sha256 or *> TAB <reason>`. An exception
covers one rule for the matching files; with a sha256 it covers only that exact content, so any later change to an
audited payload is scanned again. Exceptions never cover secret findings of the FMOD key variable.
Standard library only.
"""
import argparse, fnmatch, hashlib, json, math, os, re, subprocess, sys
from collections import Counter, defaultdict

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
DEFAULT_GAME_SRC = [os.path.join(ROOT, '_analysis', 'v200599', 'rewind_out', 'src')]
DEFAULT_PATCHED_SRC = [os.path.join(ROOT, 'port', 'src')]
DEFAULT_EXCEPTIONS = os.path.join(ROOT, 'recomp', 'export', 'scan_exceptions.tsv')
RULES = ['recovered-source', 'binary', 'vendor-file', 'secret', 'personal', 'abs-path', 'log', 'oversized']

BINARY_OK = {'.webp', '.ico'}   # documentation images (the gameplay clips of the front page), the launcher's icon
VENDOR_EXT = {'.dll', '.so', '.exe', '.pdb', '.bank', '.unity3d', '.hdog', '.apk', '.obb', '.assets', '.ress',
              '.resource', '.bundle', '.dylib', '.a', '.lib', '.jar', '.aar'}
VENDOR_NAME = re.compile(r'fmod|atmoky|haptics_sdk|unityplayer|resonanceaudio|libil2cpp|global-metadata', re.I)
SHINGLE = 6
SHINGLE_HITS = 2           # 2 shingles = at least 7 consecutive copied non-trivial lines
LONG_LINE_HITS = 25        # or this many distinct long (>= 40 chars) recovered lines in one file
TRIVIAL = re.compile(r'^[{}()\[\];,.\s]*$|^(return|break|continue|else|try|finally|default)\s*;?$')

B64 = re.compile(r'(?<![A-Za-z0-9+/_\-])[A-Za-z0-9+/]{40,}={0,2}(?![A-Za-z0-9+/_\-])')
HEX = re.compile(r'(?<![0-9A-Za-z])[0-9A-Fa-f]{32,}(?![0-9A-Za-z])')
TOKENS = re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----|\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{40,}'
                    r'|\bAKIA[0-9A-Z]{16}\b|\bxox[baprs]-[A-Za-z0-9-]{10,}|\bAIza[0-9A-Za-z_\-]{35}'
                    r'|m_AuthToken:\s*[0-9A-Za-z]{8,}')
FMOD_VAR = 'PORTTEST_FMOD_KEY'
# the variable given a literal value: VAR=..., VAR: "...", $env:VAR = '...', set VAR=..., environ['VAR'] = '...',
# SetEnvironmentVariable("VAR", "...") / putenv / setdefault. Reading it (getenv, environ.get, environ[...] used as an
# expression) is fine.
_LIT = r'@?["\'](?![<{$%])[^"\']{4,}["\']'                                          # a quoted literal, not a placeholder
FMOD_ASSIGN = re.compile(
    r'\b' + FMOD_VAR + r'\s*=(?!=)\s*' + _LIT +                                         # VAR = "x" / $env:VAR = 'x'
    r'|(?:^|[\s;&])(?:set\s+|export\s+|setx\s+)?' + FMOD_VAR + r'=(?!=)[^\s"\'$%{(<\[]{4,}'  # VAR=x (shell, .env)
    r'|\bsetx\s+' + FMOD_VAR + r'\s+' + _LIT +                                          # setx VAR "x"
    r'|\b' + FMOD_VAR + r'["\']?\s*:\s*' + _LIT +                                       # "VAR": "x" (JSON / YAML)
    r'|\[\s*["\']' + FMOD_VAR + r'["\']\s*\]\s*=(?!=)\s*' + _LIT +                      # env['VAR'] = 'x'
    r'|(?:SetEnvironmentVariable|putenv|setdefault|setenv)\(\s*["\']' + FMOD_VAR + r'["\']\s*,\s*' + _LIT, re.I | re.M)
EMAIL = re.compile(r'\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b')
EMAIL_OK = re.compile(r'@(example\.(com|org|net)|users\.noreply\.github\.com)$', re.I)
ABS = re.compile(r'(?<![A-Za-z0-9])[A-Za-z]:[\\/]{1,2}(?=[^\s"\'<>|*?]{2})[^\s"\'<>|*?]*'
                 r'|\\\\[A-Za-z0-9._\-]+\\[A-Za-z0-9.$_\-]+'
                 r'|(?<![\w.:/])/(?:home|Users|mnt/[a-z])/[^\s"\'<>|*?]+')
ADB_SERIAL = re.compile(r'^\s*[0-9A-Z]{12,20}\s+(device|unauthorized|offline)\s*$', re.M)
# game saves: the save components the game writes (<name>.json.gz in its persistent data folder), any gzip'd JSON,
# generic save extensions, and a copied Recomp settings file
SAVE_NAME = re.compile(r'(^|/)((Challenges|Cosmetics|Economy|Experience|FacilityRunHistory|Flags|HubItemsAutosave'
                       r'|Inventory|PlayerHubState|PlayStats|Stores|WorkOrders)\.json(\.gz)?'
                       r'|[^/]+\.json\.gz|[^/]+\.(sav|es3|save)|recomp_settings\.json)$', re.I)
LOG_NAME = re.compile(r'(^|/)(Player(-prev)?\.log|.*\.log(\.\d+)?|logcat.*\.txt|.*_log\.txt'
                      r'|log_\d{4}-\d{2}-\d{2}_[\d-]+\.txt|boot_play_.*\.txt)$', re.I)
LOG_LINE = re.compile(r'^\s*\[?\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}|^\s*\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3}\s+\d+\s+\d+ [VDIWEF] ')


def norm(line):
    return ' '.join(line.split())


def keep(n):
    return len(n) >= 8 and not TRIVIAL.match(n)


def entropy(s):
    c = Counter(s)
    return -sum(v / len(s) * math.log2(v / len(s)) for v in c.values())


def mask(v):
    return v[0] + '*' * (len(v) - 1) if len(v) > 1 else '*'


def h(text):
    return hashlib.sha1(text.encode('utf-8', 'replace')).digest()[:10]


def cs_files(d):
    out = {}
    for base, _, names in os.walk(d):
        for n in names:
            if n.endswith('.cs'):
                p = os.path.join(base, n)
                out[os.path.relpath(p, d).replace(os.sep, '/').lower()] = p
    return out


class GameIndex:
    """Whole-file hashes, line shingles and long lines of the recovered game source: every file of the `dirs`
    (Rewind's output), plus the repaired version of those same files from `patched` (port/src). Files a repair ADDS
    to the tree (PortCompat/..., generated attribute files) are not recovered source and are left out; repairs that
    write them are checked by the patch audit instead."""
    def __init__(self, dirs, patched=()):
        self.files, self.shingles, self.long = set(), set(), set()
        self.count = 0
        recovered = {}
        for d in dirs:
            recovered.update(cs_files(d))
        paths = list(recovered.values())
        for d in patched:
            paths += [p for rel, p in cs_files(d).items() if rel in recovered]
        for p in paths:
            with open(p, encoding='utf-8', errors='replace') as f:
                self.add(f.read())

    def add(self, text):
        self.count += 1
        lines = [norm(l) for l in text.split('\n')]
        self.files.add(h('\n'.join(l for l in lines if l)))
        kept = [l for l in lines if keep(l)]
        for i in range(len(kept) - SHINGLE + 1):
            self.shingles.add(h('\n'.join(kept[i:i + SHINGLE])))
        self.long.update(h(l) for l in kept if len(l) >= 40)

    def match(self, text):
        lines = [norm(l) for l in text.split('\n')]
        if h('\n'.join(l for l in lines if l)) in self.files and any(lines):
            return 'whole file equals a recovered source file', None
        kept, where = [], []
        for i, l in enumerate(lines):
            if keep(l):
                kept.append(l); where.append(i + 1)
        hits = [where[i] for i in range(len(kept) - SHINGLE + 1) if h('\n'.join(kept[i:i + SHINGLE])) in self.shingles]
        longs = {kept[i] for i in range(len(kept)) if len(kept[i]) >= 40 and h(kept[i]) in self.long}
        if len(hits) >= SHINGLE_HITS:
            return f'{len(hits)} copied {SHINGLE}-line runs (first at line {hits[0]}), {len(longs)} long lines', hits[0]
        if len(longs) >= LONG_LINE_HITS:
            return f'{len(longs)} long lines found in recovered source', None
        return None, None


def local_identity(no_local):
    names = []
    if no_local:
        return names
    import getpass, platform
    for v in (os.environ.get('USERNAME'), os.environ.get('USER'), getpass.getuser(), os.path.basename(os.path.expanduser('~')),
              os.environ.get('COMPUTERNAME'), platform.node()):
        if v and len(v) >= 3:
            names.append(v)
    for key in ('user.name', 'user.email'):
        try:
            v = subprocess.run(['git', 'config', key], capture_output=True, text=True, cwd=ROOT).stdout.strip()
            if v and len(v) >= 3:
                names.append(v)
        except OSError:
            pass
    if os.name == 'nt':
        try:
            out = subprocess.run(['netsh', 'wlan', 'show', 'profiles'], capture_output=True, text=True, timeout=20).stdout
            names += [m.strip() for m in re.findall(r':\s*(.+)$', out, re.M) if len(m.strip()) >= 4
                      and 'profile' not in m.lower()]
        except (OSError, subprocess.SubprocessError):
            pass
    return sorted(set(names), key=str.lower)


def load_exceptions(path):
    ex = []
    if not path or not os.path.exists(path):
        return ex
    with open(path, encoding='utf-8') as f:
        text = f.read()
    for n, line in enumerate(text.split('\n'), 1):
        if not line.strip() or line.startswith('#'):
            continue
        parts = line.split('\t')
        if len(parts) < 4 or parts[1] not in RULES or not parts[3].strip():
            raise SystemExit(f'{path}:{n}: expected <glob> TAB <rule> TAB <sha256|*> TAB <reason>')
        ex.append({'glob': parts[0], 'rule': parts[1], 'sha': parts[2].strip().lower(), 'reason': parts[3], 'used': 0})
    return ex


class Scanner:
    def __init__(self, game_dirs, names, max_bytes, exceptions, patched_dirs=()):
        self.index = GameIndex(game_dirs, patched_dirs) if game_dirs else None
        self.names = [n for n in names if n]
        self.name_re = re.compile('|'.join(r'(?<![A-Za-z0-9])' + re.escape(n) + r'(?![A-Za-z0-9])' for n in self.names),
                                  re.I) if self.names else None
        self.max_bytes = max_bytes
        self.exceptions = exceptions
        self.findings = []

    def add(self, rule, rel, line, detail, sha, never_excepted=False):
        if not never_excepted:
            for e in self.exceptions:
                if e['rule'] == rule and fnmatch.fnmatch(rel, e['glob']) and e['sha'] in ('*', sha):
                    e['used'] += 1
                    return
        self.findings.append({'rule': rule, 'path': rel, 'line': line, 'detail': detail})

    def scan_file(self, root, rel):
        p = os.path.join(root, *rel.split('/'))
        with open(p, 'rb') as f:
            data = f.read()
        sha =hashlib.sha256(data).hexdigest()
        ext = os.path.splitext(rel)[1].lower()
        base = rel.rsplit('/', 1)[-1]
        if ext in VENDOR_EXT or VENDOR_NAME.search(base):
            self.add('vendor-file', rel, None, f'vendor / game binary by name ({base})', sha)
        if len(data) > self.max_bytes:
            self.add('oversized', rel, None, f'{len(data):,} bytes', sha)
        if LOG_NAME.search(rel):
            self.add('log', rel, None, 'log file by name', sha)
        if SAVE_NAME.search(rel):
            self.add('personal', rel, None, 'game-save / settings file by name', sha)
        try:
            if b'\0' in data:
                raise UnicodeDecodeError('utf-8', b'', 0, 1, 'NUL byte')
            text = data.decode('utf-8')
        except UnicodeDecodeError:
            if ext not in BINARY_OK:
                self.add('binary', rel, None, 'not UTF-8 text', sha)
            return
        self.scan_text(rel, text, sha)

    def scan_text(self, rel, text, sha):
        if self.index is not None and rel.lower().endswith(('.cs', '.txt', '.py', '.md', '.tsv', '.shader', '.json')):
            why, line = self.index.match(text)
            if why:
                self.add('recovered-source', rel, line, why, sha)
        lines = text.split('\n')
        logs = sum(1 for l in lines if LOG_LINE.match(l))
        if logs >= 20 and logs >= len(lines) // 2:
            self.add('log', rel, None, f'{logs} time-stamped log lines', sha)
        for i, l in enumerate(lines, 1):
            if FMOD_VAR.lower() in l.lower() and FMOD_ASSIGN.search(l):
                self.add('secret', rel, i, f'{FMOD_VAR} assigned a literal', sha, never_excepted=True)
            for m in TOKENS.finditer(l):
                self.add('secret', rel, i, f'token / key format ({m.group(0)[:12]}...)', sha)
            for m in B64.finditer(l):
                s = m.group(0)
                if entropy(s) >= 4.5 and not re.fullmatch(r'[A-Za-z/]+', s):
                    self.add('secret', rel, i, f'high-entropy base64 literal, {len(s)} chars', sha)
            for m in HEX.finditer(l):
                s = m.group(0)
                if entropy(s.lower()) >= 3.0:
                    self.add('secret', rel, i, f'long hex literal, {len(s)} chars', sha)
            for m in ABS.finditer(l):
                self.add('abs-path', rel, i, 'absolute local path ' + re.sub(r'([\\/])([^\\/]+)', lambda k: k.group(1) + mask(k.group(2)), m.group(0))[:60], sha)
            for m in EMAIL.finditer(l):
                if not EMAIL_OK.search(m.group(0)):
                    self.add('personal', rel, i, 'e-mail address ' + mask(m.group(0)), sha)
            if self.name_re:
                for m in self.name_re.finditer(l):
                    self.add('personal', rel, i, 'local identity ' + mask(m.group(0)), sha)
        for m in ADB_SERIAL.finditer(text):
            self.add('personal', rel, text.count('\n', 0, m.start()) + 1, 'device serial (adb devices line)', sha)


def walk(root):
    out = []
    for base, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d != '.git']
        for n in names:
            out.append(os.path.relpath(os.path.join(base, n), root).replace(os.sep, '/'))
    return sorted(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('dir')
    ap.add_argument('--game-src', action='append', help='recovered game source to compare with (repeatable; '
                    'default: _analysis/v200599/rewind_out/src)')
    ap.add_argument('--patched-src', action='append', help='a repaired tree of the same files (repeatable; default: '
                    'port/src); only its files that exist in --game-src are used')
    ap.add_argument('--no-game-src', action='store_true', help='skip recovered-source (CI has no game source)')
    ap.add_argument('--exceptions', default=DEFAULT_EXCEPTIONS)
    ap.add_argument('--name', action='append', default=[], help='extra personal names to fail on (repeatable)')
    ap.add_argument('--no-local-identity', action='store_true', help='do not read user / machine / git / Wi-Fi names')
    ap.add_argument('--max-bytes', type=int, default=1 << 20)
    ap.add_argument('--json', help='write all findings as JSON here (outside the scanned tree)')
    ap.add_argument('--top', type=int, default=8)
    a = ap.parse_args(argv)
    game = [] if a.no_game_src else (a.game_src or DEFAULT_GAME_SRC)
    patched = [] if a.no_game_src else (a.patched_src if a.patched_src is not None else
                                        (DEFAULT_PATCHED_SRC if not a.game_src else []))
    missing = [d for d in game + patched if not os.path.isdir(d)]
    if missing:
        print(f'game source folder(s) missing: {len(missing)}; recovered-source cannot run (use --no-game-src '
              f'explicitly to skip it)', file=sys.stderr)
        return 2
    sc = Scanner(game, local_identity(a.no_local_identity) + a.name, a.max_bytes, load_exceptions(a.exceptions),
                 patched)
    files = walk(a.dir)
    for rel in files:
        sc.scan_file(a.dir, rel)
    by_rule = defaultdict(list)
    for f in sc.findings:
        by_rule[f['rule']].append(f)
    print(f'scanned {len(files)} files' + (f' against {sc.index.count} recovered source files' if sc.index else
                                          ' (recovered-source SKIPPED)'))
    for r in RULES:
        fs = by_rule.get(r, [])
        per_file = Counter(f['path'] for f in fs)
        print(f'{r:17} {len(fs):6} findings in {len(per_file):4} files')
        for path, n in per_file.most_common(a.top):
            first = next(f for f in fs if f['path'] == path)
            print(f'    {n:5}  {path}' + (f':{first["line"]}' if first['line'] else '') + f'  {first["detail"]}')
    used = [e for e in sc.exceptions if e['used']]
    unused = [e for e in sc.exceptions if not e['used']]
    print(f'exceptions applied: {sum(e["used"] for e in used)} findings by {len(used)} entries; unused entries: {len(unused)}')
    for e in unused:
        print(f'    unused exception: {e["glob"]} {e["rule"]}')
    if a.json:
        json.dump({'findings': sc.findings, 'files': len(files)}, open(a.json, 'w', encoding='utf-8'), indent=1)
    if sc.findings:
        print(f'FAIL: {len(sc.findings)} findings')
        return 1
    print('PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
