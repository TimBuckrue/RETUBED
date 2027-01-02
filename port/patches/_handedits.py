"""Apply a hand-edit file: exact-text replacements recorded from by-hand repairs of port/src.

Format (one block per replacement, applied in order; each OLD must occur exactly once in the file at that point):

    ### FILE: Footlong/Footlong/Some.cs
    <<<<<<< OLD
    ...old lines...
    =======
    ...new lines...
    >>>>>>> NEW

or, without quoting the recovered text (anchors by hash, see port/patches/ANCHORS.md):

    <<<<<<< OLD-ANCHOR A1:<line>:<lines>:<offset>:<length>:<hashes>
    =======
    ...new lines...
    >>>>>>> NEW

A block whose OLD is gone and whose NEW is present counts as already applied (patches must be re-runnable).
Hand-edit files are produced by _analysis/tools/handedits/capture.py (diff of a snapshot against port/src) and
reviewed; the commentary for each batch is in port/REPAIRS.md.
"""
import os, sys
from _lib import SRC, gamever, anchor, resolve, Anchor

# PORT_KEEP_GOING=1 (apply_all.py --keep-going): apply every block that still matches, list the rest in a report
# (_analysis/<game build>/pipeline_report/) and exit 3 - for replaying the edits on a newer game build
KEEP_GOING = os.environ.get('PORT_KEEP_GOING') == '1'
REPORT_DIR = os.path.join(gamever.ROOT, '_analysis', gamever.VERSION, 'pipeline_report')

MARKS = ('### FILE: ', '<<<<<<< OLD\n', '=======\n', '>>>>>>> NEW\n')
ANCHOR_MARK = '<<<<<<< OLD-ANCHOR '


def _line_starts(s, needle):
    """positions where needle occurs starting at a line start"""
    out, i = [], s.find(needle)
    while i >= 0:
        if i == 0 or s[i - 1] == '\n': out.append(i)
        i = s.find(needle, i + 1)
    return out


def parse(text):
    """[(file, old, new)]; old is the text, or an Anchor for an OLD-ANCHOR block"""
    blocks, i, lines = [], 0, text.splitlines(keepends=True)
    # Hand-edit captures may be CRLF while the parser's sentinels are LF.
    # Keep captured line endings in old/new text; normalize only comparisons.
    def marker(line, value):
        return line.rstrip('\r\n') == value.rstrip('\r\n')
    cur_file = None
    while i < len(lines):
        l = lines[i]
        if l.startswith(MARKS[0]):
            cur_file = l[len(MARKS[0]):].strip(); i += 1; continue
        if marker(l, MARKS[1]) or l.startswith(ANCHOR_MARK):
            j = next(n for n in range(i + 1, len(lines)) if marker(lines[n], MARKS[2]))
            k = next(n for n in range(j + 1, len(lines)) if marker(lines[n], MARKS[3]))
            old = ''.join(lines[i + 1:j]) if marker(l, MARKS[1]) else anchor(l[len(ANCHOR_MARK):].strip())
            new = ''.join(lines[j + 1:k])
            # The recovered tree is LF-normalized, while captured hand-edit
            # files can retain CRLF.  Compare and apply using the tree's line
            # endings so an already-applied edit is detected reliably.
            if not isinstance(old, Anchor):
                old = old.replace('\r\n', '\n').replace('\r', '\n')
            new = new.replace('\r\n', '\n').replace('\r', '\n')
            blocks.append((cur_file, old, new))
            i = k + 1; continue
        i += 1
    return blocks


def apply(data_path, tag):
    blocks = parse(open(data_path, encoding='utf-8', newline='').read())
    done = skipped = 0
    failed = []
    cache = {}
    for rel, old, new in blocks:
        p = os.path.join(SRC, *rel.split('/'))
        s = cache.get(p)
        if s is None:
            if KEEP_GOING and not os.path.exists(p):
                failed.append((rel, 'file missing', old, new)); continue
            s = cache[p] = open(p, encoding='utf-8', newline='').read()
        spec = old.spec if isinstance(old, Anchor) else None
        old = resolve(s, old)
        hits = [i for i in _line_starts(s, old)] if old else []
        n = len(hits)
        if n == 1:
            i = hits[0]; cache[p] = s[:i] + new + s[i + len(old):]; done += 1
        elif n == 0 and new and _line_starts(s, new):
            skipped += 1
        elif KEEP_GOING:
            failed.append((rel, f'OLD found {n} times', old if spec is None else f'(anchor {spec})\n', new))
        else:
            raise SystemExit(f'{tag}: {rel}: OLD occurs {n} times:\n' + (f'anchor {spec}' if spec else old[:400]))
    for p, s in cache.items():
        if open(p, encoding='utf-8', newline='').read() != s:
            open(p, 'w', encoding='utf-8', newline='').write(s)
    print(f'{tag}: {done} hand edits applied, {skipped} already present, {len(cache)} files')
    if failed:
        os.makedirs(REPORT_DIR, exist_ok=True)
        rp = os.path.join(REPORT_DIR, f'{tag}_failed_hand_edits.txt')
        with open(rp, 'w', encoding='utf-8', newline='') as f:
            for rel, why, old, new in failed:
                f.write(f'{MARKS[0]}{rel}   ({why})\n{MARKS[1]}{old}{MARKS[2]}{new}{MARKS[3]}\n')
        print(f'{tag}: {len(failed)} hand edits NOT applied (keep-going) -> {rp}')
        raise SystemExit(3)


def anchor_file(data_path, src_root, out_path):
    """Write data_path with every OLD block replaced by its anchor, computed by replaying the blocks on the tree at
    src_root in memory (nothing is written there). Returns (anchored blocks, blocks kept as text)."""
    from _lib import make_anchor
    text = open(data_path, encoding='utf-8', newline='').read()
    lines = text.splitlines(keepends=True)
    cache, out, i, cur, n_a, n_t = {}, [], 0, None, 0, 0
    while i < len(lines):
        l = lines[i]
        if l.startswith(MARKS[0]):
            cur = l[len(MARKS[0]):].strip(); out.append(l); i += 1; continue
        if l == MARKS[1]:
            j = lines.index(MARKS[2], i + 1)
            k = lines.index(MARKS[3], j + 1)
            old, new = ''.join(lines[i + 1:j]), ''.join(lines[j + 1:k])
            p = os.path.join(src_root, *cur.split('/'))
            s = cache.get(p)
            if s is None:
                s = cache[p] = open(p, encoding='utf-8', newline='').read()
            hits = _line_starts(s, old) if old else []
            if len(hits) == 1:
                out.append(ANCHOR_MARK + make_anchor(s, hits[0], len(old)) + '\n')
                cache[p] = s[:hits[0]] + new + s[hits[0] + len(old):]
                n_a += 1
            else:
                out += lines[i:j]                          # keep the text (not found once at this point)
                n_t += 1
            out += lines[j:k + 1]
            i = k + 1; continue
        out.append(l); i += 1
    with open(out_path, 'w', encoding='utf-8', newline='') as f:
        f.write(''.join(out))
    return n_a, n_t
