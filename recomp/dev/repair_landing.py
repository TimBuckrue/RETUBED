"""Where every repair lands, compared between two builds (or two runs): the second record to read when moving to a new
game build, after patch_effects.py.

    python repair_landing.py <landing.json of the build that works> <landing.json of the new build>
                             [--old-src DIR --new-src DIR] [--changed real_diff/summary.tsv] [--all]

Each record is written by `convert.py ... --patch-effects` to <work>/patch/landing.json (or `apply_all.py --landing
FILE`): for every patch (the hand-edit patch counts each block), every place it changed, as the file, the type, the
member (name and parameter types; the numbers in compiler-made names masked, so a renumbered state machine is the same
member), whether it wrote the whole member, and a shape fingerprint of the old text.

A patch that applies cleanly can still be wrong on a new build. This report lists, worst first:

  MOVED          the repair now changes another member (or overload) than on the last build: an anchor that found
                 the same text in another place, or a rewrite that now lands in a neighbor
  WHOLE ON NEW   the repair writes a whole member (or removes a state machine and rewrites its kick-off), and the
                 game's own text of that member, or of its state machine, differs between the two builds' recovered
                 source (--old-src / --new-src: the sanitize stage's output, or Rewind's src folder): the old logic may
                 be written over the new one. Read the game's diff and re-derive the repair
  GONE / FEWER   places the repair changed on the last build and not now (a patch that left quietly, an "already
                 applied" that is not)
  MORE           places it changes now and did not (a doubled repair, or one that found new targets)
  CHANGED FILE   the repair lands in a file the game changed (--changed: real_diff.py's summary.tsv): read with care

With --all, the repairs in changed files are listed one by one. Exit 1 when anything is MOVED, WHOLE ON NEW, or GONE.

What it does not see: a repair that edits a few lines of a member the game changed elsewhere (only CHANGED FILE says
so), a repair that was wrong on the last build too (it compares two builds, not the machine code), and the meaning of
a change (it says that the game changed a member, not what: read the diff). A patch that fails on the new build loses
its places (GONE), and the repairs that run after it can then report places of their own as MOVED or MORE: fix the
failures first and compare again.
"""
import argparse
import collections
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from recomplib.landing import Outline, load_record, mask_numbers  # noqa: E402

HANDEDIT = '099_Footlong_hand_edits.py'


def load(path):
    return load_record(path)


def place(h):
    return (h['f'], h['t'], h['m'])


def show(p):
    f, t, m = p
    return f'{f} :: {t or "-"} :: {m or "(type level)"}'


class Source:
    """a build's recovered source, members by (file, type, member key), masked"""

    def __init__(self, root):
        self.root, self.cache = root, {}

    def outline(self, rel):
        if rel not in self.cache:
            p = os.path.join(self.root, *rel.split('/'))
            if not os.path.isfile(p):
                self.cache[rel] = None
            else:
                with open(p, encoding='utf-8', errors='surrogateescape', newline='') as f:
                    self.cache[rel] = Outline(f.read().replace('\r\n', '\n'))
        return self.cache[rel]

    def member(self, rel, t, m):
        o = self.outline(rel)
        if o is None:
            return None
        txt = o.text_of((t, m))
        return None if txt is None else mask_numbers(txt)

    def state_machines(self, rel, t, m):
        """the compiler-made type(s) of an async or iterator member: CG_<name>_d__N inside the same type"""
        o = self.outline(rel)
        if o is None or not m:
            return {}
        name = m.split('(')[0]
        res = {}
        for tp in o.types:
            last = tp.split('.')[-1]
            if tp.startswith(t + '.') and (last.startswith(f'CG_{name}_d__') or last.startswith(f'CG_CG_{name}_')):
                res[last] = mask_numbers(o.text_of_type(tp))
        return res

    def type_text(self, rel, t):
        o = self.outline(rel)
        if o is None:
            return None
        txt = o.text_of_type(t)
        return None if txt is None else mask_numbers(txt)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('old')
    ap.add_argument('new')
    ap.add_argument('--old-src')
    ap.add_argument('--new-src')
    ap.add_argument('--changed', help="real_diff.py's summary.tsv for the two builds")
    ap.add_argument('--all', action='store_true')
    a = ap.parse_args()
    A, B = load(a.old), load(a.new)
    pa, pb = A['patches'], B['patches']
    changed = set()
    if a.changed:
        for ln in open(a.changed, encoding='utf-8'):
            parts = ln.rstrip('\n').split('\t')
            if len(parts) >= 2 and parts[1] in ('changed', 'removed'):
                changed.add(parts[0])
    srcA = Source(a.old_src) if a.old_src else None
    srcB = Source(a.new_src) if a.new_src else None

    moved, whole_new, gone, more, in_changed = [], [], [], [], collections.defaultdict(list)
    for name in sorted(set(pa) | set(pb)):
        ha, hb = pa.get(name, []), pb.get(name, [])
        # the same shape in another member: the anchor or the rewrite found its text elsewhere
        byfp_a = collections.defaultdict(set)
        for h in ha:
            if h['fp']:
                byfp_a[(h['f'], h['fp'], h['k'])].add(place(h))
        ca = collections.Counter(place(h) for h in ha)
        cb = collections.Counter(place(h) for h in hb)
        for h in hb:
            key = (h['f'], h['fp'], h['k'])
            if key in byfp_a and place(h) not in byfp_a[key] and place(h) not in ca:
                moved.append((name, place(h), sorted(byfp_a[key])))
        moved_to = {m[1] for m in moved if m[0] == name}
        moved_from = {p for m in moved if m[0] == name for p in m[2]}
        g, m_ = [], []
        for p in sorted(set(ca) | set(cb)):
            if p in moved_to or p in moved_from:
                continue
            if ca[p] > cb[p]:
                g.append((name, p, ca[p], cb[p]))
            elif cb[p] > ca[p]:
                m_.append((name, p, ca[p], cb[p]))
        # a place lost and a place gained by the same repair in the same type, with the same member name: the repair
        # changed overload (its text there differs, so the fingerprints did not pair them)
        for x in list(g):
            for y in list(m_):
                if x[1][:2] == y[1][:2] and x[1][2].split('(')[0] == y[1][2].split('(')[0] and x[1][2] != y[1][2]:
                    moved.append((name, y[1], [x[1]]))
                    g.remove(x); m_.remove(y)
                    break
        gone += g
        more += m_
        # whole members written over a member the game changed
        if srcA and srcB:
            seen = set()
            for h in hb:
                if not h['w'] or not h['m'] or place(h) in seen:
                    continue
                seen.add(place(h))
                f, t, m = place(h)
                if m == '(type)':
                    ma, mb = srcA.type_text(f, t), srcB.type_text(f, t)
                    if ma is not None and mb is not None and ma != mb:
                        whole_new.append((name, place(h), 'the type'))
                    continue
                ma, mb = srcA.member(f, t, m), srcB.member(f, t, m)
                why = []
                if ma is not None and mb is not None and ma != mb:
                    why.append('the member')
                sa, sb = srcA.state_machines(f, t, m), srcB.state_machines(f, t, m)
                for k in sorted(set(sa) | set(sb)):
                    if sa.get(k) != sb.get(k):
                        why.append(f'its state machine {k}')
                if ma is None and mb is not None and not sa:
                    why.append('the member (not in the old build)')
                if why:
                    whole_new.append((name, place(h), ', '.join(why)))
        for h in hb:
            if h['f'] in changed:
                in_changed[name].append(place(h))

    bad = 0
    print(f'{A.get("build")}: {len(pa)} patches   ->   {B.get("build")}: {len(pb)} patches')
    for name, p, frm in moved:
        bad += 1
        print(f'MOVED        {name}  now in {show(p)}')
        for q in frm:
            print(f'    was in   {show(q)}')
    for name, p, why in whole_new:
        bad += 1
        print(f'WHOLE ON NEW {name}  writes {show(p)}; the game changed {why}')
    for name, p, x, y in gone:
        bad += 1
        print(f'{"GONE" if y == 0 else "FEWER":12} {name}  {show(p)}  ({x} -> {y})')
    for name, p, x, y in more:
        print(f'MORE         {name}  {show(p)}  ({x} -> {y})')
    for name in sorted(in_changed):
        places = sorted(set(in_changed[name]))
        files = sorted({p[0] for p in places})
        print(f'CHANGED FILE {name}  {len(places)} place(s) in {", ".join(files)}')
        if a.all:
            for p in places:
                print(f'    {show(p)}')
    print(f'{len(moved)} MOVED, {len(whole_new)} WHOLE ON NEW, {len(gone)} GONE / FEWER, {len(more)} MORE, '
          f'{len(in_changed)} patches in changed files')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
