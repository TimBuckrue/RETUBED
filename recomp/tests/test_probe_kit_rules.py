"""The rules of the probes for a new game build that can be checked in the source (port/unity_test_kit/Assets/PortTest/
Game/NewBuildKit.cs states them all): every probe built on the kit (class X : NewBuildProbe) leaves the run, the pause,
and the loading of chambers to the kit, never racks a bolt by teleporting it, installs itself from its own switch, and
selftest.py knows that switch and the probe's summary line. Also the new-items list the new-build probes read: every
item has a probe or is reported as not covered. Nothing here starts the game or Unity."""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
GAME = os.path.join(ROOT, 'port', 'unity_test_kit', 'Assets', 'PortTest', 'Game')
sys.path.insert(0, os.path.join(ROOT, 'recomp', 'player'))
import selftest as ST  # noqa: E402

# (pattern, why) a kit probe must not contain
BANNED = [
    (r'\.SetPosDirect\b|"SetPosDirect"', 'SetPosDirect only writes the bolt position: no carrier or chambering event fires (kit rule 4)'),
    (r'\bLoadAllChambers\s*\(', 'LoadAllChambers puts one RoundData in every chamber: use LoadEachChamber (kit rule 2)'),
    (r'\bStartCoroutine\s*\(', 'a coroutine of its own escapes the kit\'s Guarded runner (kit rule 8)'),
    (r'\b(IEnumerator|void)\s+Start\s*\(', 'the kit owns Start: its runner writes the summary line (kit rules 8, 9)'),
    (r'\bvoid\s+(LateUpdate|Awake)\s*\(', 'the kit owns Awake (the pause hold) and the pause (kit rule 7)'),
    (r'\bPause\.', 'the pause is the kit\'s (ProbePauseHold, kit rule 7)'),
]


def read(path):
    with open(path, encoding='utf-8-sig') as f:
        return f.read()


def kit_probes():
    out = {}
    for fn in sorted(os.listdir(GAME)):
        if not fn.endswith('.cs') or fn == 'NewBuildKit.cs':
            continue
        src = read(os.path.join(GAME, fn))
        if re.search(r'class\s+\w+\s*:\s*NewBuildProbe\b', src):
            out[fn] = src
    return out


def strip_comments(src):
    src = re.sub(r'/\*.*?\*/', '', src, flags=re.S)
    return re.sub(r'//[^\n]*', '', src)


class KitRules(unittest.TestCase):
    def test_kit_probes_found(self):
        self.assertGreaterEqual(len(kit_probes()), 10)

    def test_banned_patterns(self):
        for fn, src in kit_probes().items():
            code = strip_comments(src)
            for pat, why in BANNED:
                m = re.search(pat, code)
                self.assertIsNone(m, f'{fn}: "{m.group(0) if m else ""}": {why}')

    def test_switch_tag_and_selftest_entry(self):
        flags = {f: name for name, v in ST.PROBES.items() for f in v[1]}
        for fn, src in kit_probes().items():
            m = re.search(r'Install<\w+>\("(-porttest-[a-z0-9-]+)"\)', src)
            self.assertIsNotNone(m, f'{fn}: installs itself from a -porttest- switch (Install<T>("-porttest-..."))')
            tag = re.search(r'Tag\s*=>\s*"([a-z0-9]+)"', src)
            self.assertIsNotNone(tag, f'{fn}: has a Tag')
            self.assertIn(m.group(1), flags, f'{fn}: selftest.py has no probe with {m.group(1)}')
            rx = ST.PROBES[flags[m.group(1)]][4]
            self.assertRegex(f'[PortTest] {tag.group(1)}: 3 passed, 0 failed', rx, f'{fn}: selftest.py reads its summary line')

    def test_kit_writes_summary_and_holds_pause(self):
        kit = read(os.path.join(GAME, 'NewBuildKit.cs'))
        self.assertIn('Summary();', kit)
        self.assertIn('ProbePauseHold.Ensure()', kit)
        self.assertIn('ExWhere(ex)', kit)


class NewItemsList(unittest.TestCase):
    def test_every_item_has_a_probe_or_is_reported(self):
        path = ST.NEW_ITEMS
        if not os.path.isfile(path):
            self.skipTest('no new-items list (recomp/dev/new_content.py writes it)')
        d = json.loads(read(path))
        known = set(ST.PROBES) | {'facility'}
        for it in d['items']:
            if it['kind'] == 'shared':
                continue
            if it['probe'] is None:
                self.assertIn(it['name'], d['not_covered'], f'{it["name"]}: no probe and not reported as not covered')
            else:
                self.assertIn(it['probe'], known, f'{it["name"]}: its probe {it["probe"]} is not a selftest.py probe')


if __name__ == '__main__':
    unittest.main()
