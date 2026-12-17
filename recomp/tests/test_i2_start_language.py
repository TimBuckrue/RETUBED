"""The start language when the system language is not one of the game's (port/REPAIRS.md #575): the kit's
RecompI2StartLanguage and the self-test runs that stand in for a system set to Danish, Turkish, or French.
Nothing here starts the game: the switch names in the kit's C# against selftest.py's probe table, the probes' shape
(the before run alone carries the no-fix switch, all four run on request only), and I2's start-language rule run in
Python over a table shaped like the game's (a notes column without a code first), as the strings probe's oracle does."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'recomp', 'player'))
import selftest  # noqa: E402

KIT = os.path.join(ROOT, 'port', 'unity_test_kit', 'Assets', 'PortTest', 'Game')
FIX = os.path.join(KIT, 'RecompI2StartLanguage.cs')
PROBE = os.path.join(KIT, 'StringsProbe.cs')
LANG_PROBES = {'langdanishbefore': ('Danish', 'da-DK', 'English', True), 'langdanish': ('Danish', 'da-DK', 'English', False),
               'langturkish': ('Turkish', 'tr-TR', 'English', False), 'langfrench': ('French', 'fr-FR', 'French', False)}


def const(src, name):
    m = re.search(r'const string ' + name + r'\s*=\s*"([^"]+)"', src)
    return m.group(1) if m else None


def arg(flags, name):
    return flags[flags.index(name) + 1] if name in flags else None


class SwitchesAndProbes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(FIX, encoding='utf-8') as f:
            cls.fix = f.read()
        with open(PROBE, encoding='utf-8') as f:
            cls.probe = f.read()

    def test_the_kit_reads_the_switches_selftest_passes(self):
        for name, flag in (('NoFixSwitch', '-porttest-no-i2-english'), ('DeviceLanguageSwitch', '-porttest-device-language'),
                           ('CultureSwitch', '-porttest-culture')):
            self.assertEqual(const(self.fix, name), flag)
        self.assertIn('"-porttest-strings-language"', self.probe)

    def test_the_test_switches_run_at_the_earliest_stage_and_the_fix_after_the_table(self):
        stages = re.findall(r'RuntimeInitializeLoadType\.(\w+)\)\]\s*static void (\w+)', self.fix)
        self.assertEqual(dict((m, s) for s, m in stages), {'TestSwitches': 'SubsystemRegistration', 'Apply': 'AfterSceneLoad'})

    def test_the_fix_does_not_save_the_language_nor_touch_the_culture(self):
        # SetLanguageAndCode(name, code, RememberLanguage, Force): RememberLanguage false
        self.assertRegex(self.fix, r'set\.Invoke\(null, new object\[\] \{ Fallback, FallbackCode, false, true \}\)')
        apply = self.fix[self.fix.index('static void Apply()'):]
        self.assertNotIn('CurrentCulture', apply)
        self.assertNotIn('EnableChangingCultureInfo', self.fix)

    def test_the_four_probes(self):
        for name, (device, culture, expect, before) in LANG_PROBES.items():
            scene, flags, seconds, timeout, summary = selftest.PROBES[name]
            self.assertEqual(scene, selftest.HUB, name)
            self.assertIn('-porttest-strings', flags, name)
            self.assertEqual(arg(flags, '-porttest-device-language'), device, name)
            self.assertEqual(arg(flags, '-porttest-culture'), culture, name)
            self.assertEqual(arg(flags, '-porttest-strings-language'), expect, name)
            self.assertEqual('-porttest-no-i2-english' in flags, before, name)
            self.assertIn(name, selftest.ON_REQUEST)
            self.assertLess(seconds, timeout)
            self.assertTrue(re.search(summary, '[PortTest] strings: 40 passed, 0 failed'), name)
            self.assertIn(name, selftest.__doc__)

    def test_the_default_run_is_unchanged(self):
        self.assertTrue(set(LANG_PROBES).isdisjoint(selftest.probes_for([])))
        self.assertNotIn('-porttest-strings-language', selftest.PROBES['strings'][1])


# I2 2.8.22's start language and lookup, as the game's table is laid out (first column "Description": no code, no texts)
LANGS = [('Description', ''), ('FullKey', ''), ('English', 'en'), ('French', 'fr'), ('German', 'de'), ('Italian', 'it'),
         ('Portuguese', 'pt'), ('Spanish', 'es'), ('Title_English', '')]
DISABLED = {'FullKey'}
TERM = 'VendOS/SpawnR/FillableSpawnPrefix'
ROW = {'English': 'Spawn \u00d7'}
FR_TERM = 'ItemSpawner/Blade/ItemSpawner'
FR_ROW = {'FullKey': FR_TERM, 'English': 'Item Spawner', 'French': "G\u00e9n\u00e9rateur d'objets"}


def start_language(device):
    """SelectStartupLanguage without a saved choice: the device language when the table has it, else the first
    enabled column."""
    for name, code in LANGS:
        if name.lower() == device.lower() and name not in DISABLED:
            return name, code
    return next((n, c) for n, c in LANGS if n not in DISABLED)


def lookup(row, term, lang):
    """TryGetTranslation + fallback (skipDisabled false), GetTranslation returns the term when nothing is found."""
    names = [n for n, _ in LANGS]
    i = names.index(lang)
    v = row.get(lang, '')
    if v:
        return v
    code = LANGS[i][1]
    if not code:
        return term
    for j, (n, c) in enumerate(LANGS):
        if j != i and c.startswith(code) and row.get(n):
            return row[n]
    for j, (n, c) in enumerate(LANGS):
        if j != i and not c.startswith(code) and row.get(n):
            return row[n]
    return term


def with_fix(device):
    name, code = start_language(device)
    return ('English', 'en') if not code else (name, code)


class StartLanguageRule(unittest.TestCase):
    def test_a_language_the_table_lacks_starts_in_the_notes_column_and_shows_keys(self):
        for device in ('Danish', 'Turkish', 'Japanese'):
            lang, code = start_language(device)
            self.assertEqual((lang, code), ('Description', ''))
            self.assertEqual(lookup(ROW, TERM, lang), TERM)

    def test_with_the_fix_those_read_in_english(self):
        for device in ('Danish', 'Turkish', 'Japanese'):
            lang, _ = with_fix(device)
            self.assertEqual(lookup(ROW, TERM, lang), 'Spawn \u00d7')
            self.assertEqual(lookup(FR_ROW, FR_TERM, lang), 'Item Spawner')

    def test_a_language_the_table_has_is_left_alone(self):
        for device in ('English', 'French', 'German', 'Spanish'):
            self.assertEqual(with_fix(device), start_language(device))
        self.assertEqual(lookup(FR_ROW, FR_TERM, with_fix('French')[0]), "G\u00e9n\u00e9rateur d'objets")
        # a French system: a term without a French text falls back to English, as on the Quest
        self.assertEqual(lookup(ROW, TERM, 'French'), 'Spawn \u00d7')


if __name__ == '__main__':
    unittest.main()
