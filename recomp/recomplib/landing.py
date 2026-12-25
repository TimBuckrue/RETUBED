"""Where every repair lands (standard library only): for each patch, the places in the tree it changed, as the file,
the type, and the member (by name and parameter types, compiler-made numbers masked) of each change, with a small
shape fingerprint of the text it replaced or inserted next to. recomp/dev/repair_landing.py compares two records.

Written beside the patch effects record (convert.py --patch-effects -> <work>/patch/landing.json, apply_all.py
--landing FILE). A record holds identifiers and hashes only, never source text.
"""
import difflib
import hashlib
import json
import os
import re

# masks for comparing a build's source with another's: the numbers every build renumbers
NUM_MASK = [
    (re.compile(r'__native_0x[0-9A-Fa-f]+'), '__native_0xN'),
    (re.compile(r'0x[0-9A-Fa-f]{6,}'), '0xN'),
    (re.compile(r'(?<![\w.])\d{8,10}(?:L|uL)?(?![\w.])'), 'NUM'),
    (re.compile(r'//IL_[0-9a-f]+:'), '//IL_N:'),
    (re.compile(r'\bIL_[0-9a-f]{4}\b'), 'IL_N'),
]
# compiler-made names carry a number that moves when a member is added before them (CG_Name_d__36, _g__Local_235_0,
# DisplayClass38_0); temporaries carry the decompiler's counter (num12, t406, flag3)
CG_NUM = re.compile(r'(?<=_d__)\d+|(?<=DisplayClass)\d+_\d+|(?<=_)\d+_\d+(?=\b|_)|(?<=_)[0-9A-F]{8}(?=_Burst|_\$|\b)')
TEMP_NUM = re.compile(r'\b([A-Za-z_]+?)\d+\b')
CONTROL = {'if', 'for', 'foreach', 'while', 'switch', 'catch', 'using', 'lock', 'fixed', 'else', 'do', 'try', 'finally',
           'checked', 'unchecked', 'unsafe', 'return', 'new', 'get', 'set', 'add', 'remove', 'init', 'case', 'default'}
TYPE_RX = re.compile(r'\b(class|struct|interface|enum|record)\s+([A-Za-z_]\w*)')
MEMBER_RX = re.compile(r'([A-Za-z_]\w*|operator\s*\S+|this)\s*(<[^()]*>)?\s*\(([^()]*(?:\([^()]*\)[^()]*)*)\)\s*'
                       r'(?::\s*(?:base|this)\s*\([^)]*\)\s*)?(?:where\b[^{]*)?$')
PROP_RX = re.compile(r'([A-Za-z_]\w*)\s*$')


def norm_name(n):
    return CG_NUM.sub('N', n)


def mask_numbers(text):
    for rx, rep in NUM_MASK:
        text = rx.sub(rep, text)
    return CG_NUM.sub('N', text)


def fingerprint(lines):
    """the shape of a few lines: spacing, numbers and the decompiler's counters masked"""
    t = '\n'.join(' '.join(ln.split()) for ln in lines)
    t = mask_numbers(t)
    t = TEMP_NUM.sub(r'\1N', t)
    return hashlib.sha256(t.encode('utf-8', 'surrogatepass')).hexdigest()[:12]


def param_types(params):
    out, depth, cur = [], 0, ''
    for ch in params:
        if ch in '<([':
            depth += 1
        elif ch in '>)]':
            depth -= 1
        if ch == ',' and depth == 0:
            out.append(cur); cur = ''
        else:
            cur += ch
    if cur.strip():
        out.append(cur)
    types = []
    for p in out:
        p = re.sub(r'\[[^\]]*\]\s*', '', p.split('=')[0]).strip()   # attributes, defaults
        toks = p.split()
        if len(toks) >= 2:
            toks = toks[:-1]                                     # the parameter's name
        types.append(norm_name(''.join(toks)))
    return ','.join(types)


class Outline:
    """the types and members of one C# file, line by line (0-based lines)"""

    def __init__(self, text):
        self.lines = text.split('\n')
        n = len(self.lines)
        self.owner = [('', '')] * n          # (type path, member key) of each line
        # (type path, member key) -> [[first line, last line], ...] (header .. closing); a key can stand for several
        # spans once the compiler's numbers are masked (the state machines of three overloads are one type path)
        self.members = {}
        self.types = {}                       # type path -> [[first line, last line], ...]
        self._parse(text)

    def _parse(self, s):
        stack = []                            # (kind, name, header line)
        header, header_line = '', 0
        line, i, n = 0, 0, len(s)
        line_owner = {}
        depth_owner = ('', '')

        def cur_owner():
            tpath = '.'.join(nm for k, nm, _ in stack if k == 'type')
            mem = next((nm for k, nm, _ in stack if k == 'member'), '')
            return tpath, mem

        while i < n:
            c = s[i]
            if c == '\n':
                line_owner.setdefault(line, cur_owner())
                line += 1; i += 1
                continue
            if c == '/' and s.startswith('//', i):
                j = s.find('\n', i); i = n if j < 0 else j; continue
            if c == '/' and s.startswith('/*', i):
                j = s.find('*/', i + 2); j = n if j < 0 else j + 2
                line += s.count('\n', i, j); i = j; continue
            if c == '"' or (c == '@' and s.startswith('@"', i)) or (c == '$' and (s.startswith('$"', i) or s.startswith('$@"', i))):
                verbatim = '@"' in s[i:i + 3]
                j = s.find('"', i) + 1
                while j < n:
                    if not verbatim and s[j] == '\\': j += 2; continue
                    if s[j] == '"':
                        if verbatim and j + 1 < n and s[j + 1] == '"': j += 2; continue
                        break
                    j += 1
                line += s.count('\n', i, j); header += ' "" '; i = j + 1; continue
            if c == "'":
                j = i + 1
                while j < n and s[j] != "'":
                    j += 2 if s[j] == '\\' else 1
                header += " '' "; i = j + 1; continue
            if c == '{':
                h = ' '.join(header.split())
                h = re.sub(r'^(\[[^\]]*\]\s*)+', '', h)
                kind, name = 'block', ''
                in_member = any(k == 'member' for k, _, _ in stack)
                tm = TYPE_RX.search(h)
                if tm and not in_member and '(' not in h.split(tm.group(0))[0]:
                    kind, name = 'type', norm_name(tm.group(2))
                elif not in_member and stack and stack[-1][0] == 'type' and h:
                    mm = MEMBER_RX.search(h)
                    if mm and mm.group(1) not in CONTROL:
                        nm = mm.group(1)
                        kind, name = 'member', f'{norm_name(nm)}({param_types(mm.group(3))})'
                    else:
                        pm = PROP_RX.search(h)
                        if pm and pm.group(1) not in CONTROL and not h.endswith('='):
                            kind, name = 'member', norm_name(pm.group(1))
                stack.append((kind, name, header_line if header.strip() else line))
                header = ''; header_line = line; i += 1
                continue
            if c == '}':
                if stack:
                    kind, name, hl = stack.pop()
                    if kind in ('type', 'member'):
                        tpath = '.'.join(nm for k, nm, _ in stack if k == 'type')
                        if kind == 'type':
                            tpath = (tpath + '.' if tpath else '') + name
                            self.types.setdefault(tpath, []).append([hl, line])
                        else:
                            self.members.setdefault((tpath, name), []).append([hl, line])
                header = ''; header_line = line; i += 1
                continue
            if c == ';':
                header = ''; header_line = line; i += 1
                continue
            if not header.strip():
                header_line = line
            header += c
            i += 1
        line_owner.setdefault(line, cur_owner())
        own = [('', '')] * len(self.lines)
        last = ('', '')
        for k in range(len(self.lines)):
            last = line_owner.get(k, last)
            own[k] = last
        # a member's own header lines (attributes, signature) belong to it
        for key, spans in self.members.items():
            for a, b in spans:
                for k in range(a, min(b + 1, len(own))):
                    if own[k][1] in ('', key[1]):
                        own[k] = key
        self.owner = own

    def member_at(self, k):
        return self.owner[k] if 0 <= k < len(self.owner) else ('', '')

    def members_in(self, a, b):
        """[(key, span)] of the members wholly inside lines [a, b)"""
        return [(key, (x, y)) for key, spans in self.members.items() for x, y in spans if a <= x and y < b]

    def types_in(self, a, b):
        """[(type path, span)] of the types wholly inside lines [a, b)"""
        return [(t, (x, y)) for t, spans in self.types.items() for x, y in spans if a <= x and y < b]

    def span_of(self, key, k):
        """the span of a member that holds line k"""
        for x, y in self.members.get(key, ()):
            if x <= k <= y:
                return x, y
        sp = self.members.get(key)
        return tuple(sp[0]) if sp else (k, k)

    def text_of(self, key):
        """the text of a member (of all its spans, when masking made one key of several)"""
        spans = self.members.get(key)
        return None if not spans else '\n'.join('\n'.join(self.lines[x:y + 1]) for x, y in spans)

    def text_of_type(self, t):
        spans = self.types.get(t)
        return None if not spans else '\n'.join(sorted('\n'.join(self.lines[x:y + 1]) for x, y in spans))


def hunks(a, b):
    """non-equal opcodes of two line lists (common head and tail trimmed first: most patches change a few lines)"""
    h = 0
    while h < len(a) and h < len(b) and a[h] == b[h]:
        h += 1
    t = 0
    while t < len(a) - h and t < len(b) - h and a[-1 - t] == b[-1 - t]:
        t += 1
    sm = difflib.SequenceMatcher(None, a[h:len(a) - t], b[h:len(b) - t], autojunk=False)
    return [(op, i1 + h, i2 + h, j1 + h, j2 + h) for op, i1, i2, j1, j2 in sm.get_opcodes() if op != 'equal']


def landings(old_text, new_text):
    """[{t, m, k, w, fp, n, p}] for the changes of one file; t type path, m member key, k replace/insert/delete,
    w whole member written, fp shape of the old lines (or of the line before an insert), n / p old / new line counts"""
    a, b = old_text.split('\n'), new_text.split('\n')
    out_ = Outline(old_text)
    res, touched = [], {}
    for op, i1, i2, j1, j2 in hunks(a, b):
        whole = out_.members_in(i1, i2)
        types = out_.types_in(i1, i2)
        if whole or types:
            for t, (x, y) in types:     # a type removed or rewritten whole (a state machine re-lifted into its member)
                res.append({'t': t, 'm': '(type)', 'k': op, 'w': True,
                            'fp': fingerprint(a[x:y + 1]), 'n': y + 1 - x, 'p': j2 - j1})
            inner = [tp for tp, _ in types]
            for key, (x, y) in whole:
                if any(key[0] == tp or key[0].startswith(tp + '.') for tp in inner):
                    continue            # inside a type already recorded whole
                res.append({'t': key[0], 'm': key[1], 'k': op, 'w': True,
                            'fp': fingerprint(a[x:y + 1]), 'n': y + 1 - x, 'p': j2 - j1})
            continue
        at = i1 if op != 'insert' else max(i1 - 1, 0)
        t, m = out_.member_at(at)
        ctx = a[i1:i2] if op != 'insert' else a[max(i1 - 2, 0):i1]
        res.append({'t': t, 'm': m, 'k': op, 'w': False, 'fp': fingerprint(ctx), 'n': i2 - i1, 'p': j2 - j1})
        if m:
            touched.setdefault((t, m, out_.span_of((t, m), at)), set()).update(range(i1, i2))
    # a member whose body (the lines between its opening and closing brace) was rewritten nearly all over, by one or
    # several changes of this patch, counts as written whole
    whole_keys = set()
    for (t, m, (x, y)), lines in touched.items():
        open_ = next((k for k in range(x, y + 1) if a[k].rstrip().endswith('{')), x)
        body = set(range(open_ + 1, y))
        if len(body) >= 3 and len(lines & body) >= 0.9 * len(body):
            whole_keys.add((t, m))
    for h in res:
        if (h['t'], h['m']) in whole_keys:
            h['w'] = True
    return res


class RepairLanding:
    """kept beside PatchEffects: the .cs files' text before each patch, and where each patch changed them"""

    def __init__(self, tree):
        self.tree = tree
        self.text = {}
        self.stat = {}
        self.patches = {}
        self._scan()

    def _scan(self):
        changed, seen = {}, set()
        for dp, _, fns in os.walk(self.tree):
            for fn in fns:
                if not fn.endswith('.cs'):
                    continue
                p = os.path.join(dp, fn)
                rel = os.path.relpath(p, self.tree).replace(os.sep, '/')
                seen.add(rel)
                st = os.stat(p)
                key = (st.st_size, st.st_mtime_ns)
                if self.stat.get(rel) == key:
                    continue
                with open(p, encoding='utf-8', errors='surrogateescape', newline='') as f:
                    t = f.read().replace('\r\n', '\n')
                if self.text.get(rel) != t:
                    changed[rel] = (self.text.get(rel), t)
                self.stat[rel] = key
                self.text[rel] = t
        for rel in [r for r in self.text if r not in seen]:
            changed[rel] = (self.text.pop(rel), None)
            self.stat.pop(rel, None)
        return changed

    def after(self, name):
        rec = []
        for rel, (old, new) in sorted(self._scan().items()):
            if old is None:
                rec.append({'f': rel, 't': '', 'm': '', 'k': 'file-added', 'w': False, 'fp': '', 'n': 0, 'p': new.count('\n')})
            elif new is None:
                rec.append({'f': rel, 't': '', 'm': '', 'k': 'file-removed', 'w': False, 'fp': '', 'n': old.count('\n'), 'p': 0})
            else:
                for h in landings(old, new):
                    h['f'] = rel
                    rec.append(h)
        self.patches[name] = rec

    def save(self, path, build):
        save_record(path, build, self.patches)


def save_record(path, build, patches):
    """compact form: per patch, per file, [type, member, kind, whole (0/1), fingerprint] (one line per patch)"""
    out = {}
    for name, rec in patches.items():
        files = {}
        for h in rec:
            files.setdefault(h['f'], []).append([h['t'], h['m'], h['k'], 1 if h['w'] else 0, h['fp']])
        out[name] = files
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('{"build":' + json.dumps(build) + ',"format":2,"patches":{\n')
        f.write(',\n'.join(json.dumps(n) + ':' + json.dumps(out[n], separators=(',', ':')) for n in sorted(out)))
        f.write('\n}}\n')


def load_record(path):
    """{'build', 'patches': {name: [{f, t, m, k, w, fp}]}} from either form"""
    with open(path, encoding='utf-8') as f:
        r = json.load(f)
    if r.get('format') == 2:
        r['patches'] = {n: [{'f': fn, 't': h[0], 'm': h[1], 'k': h[2], 'w': bool(h[3]), 'fp': h[4]}
                            for fn, hs in files.items() for h in hs] for n, files in r['patches'].items()}
    for rec in r['patches'].values():          # names as this version masks them (records of an older version too)
        for h in rec:
            h['t'] = '.'.join(norm_name(x) for x in h['t'].split('.')) if h['t'] else h['t']
            h['m'] = norm_name(h['m']) if h['m'] else h['m']
    return r
