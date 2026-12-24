"""Tests of recomp/derive (the converter's derive stage).

    python -m unittest recomp/tests/test_derive.py -v

Synthetic tests need nothing. LocalBuild runs only where the supported APK and Rewind's rebuilt DLLs are present (the
development machine): it derives every table and checks its SHA-256 against the tables the repairs were developed with
(set RECOMP_TEST_APK / RECOMP_TEST_REWIND to point at other locations).
"""
import base64, hashlib, io, json, os, struct, sys, tempfile, unittest, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, REPO)
from recomp.derive import tables, unityfs  # noqa: E402


class Lz4(unittest.TestCase):
    def test_literals_and_overlapping_match(self):
        block = bytes([0x44]) + b'abcd' + bytes([4, 0]) + bytes([0x10]) + b'x'
        self.assertEqual(unityfs.lz4_block(block, 13), b'abcdabcdabcdx')

    def test_long_literal_and_match_lengths(self):
        lit = bytes(range(256)) * 2
        block = bytes([0xF0 | 15]) + bytes([255, 242]) + lit + bytes([1, 0]) + bytes([255, 1])
        self.assertEqual(unityfs.lz4_block(block, 512 + 275), lit + lit[-1:] * 275)

    def test_wrong_size_is_an_error(self):
        with self.assertRaises(ValueError):
            unityfs.lz4_block(bytes([0x40]) + b'abcd', 5)


def fake_apk(entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        for k, v in entries.items():
            z.writestr(k, v)
    buf.seek(0)
    return buf


class HighlightTable(unittest.TestCase):
    def dat(self, payload, name=b'Some.Resource.xml'):
        header = struct.pack('<i', 1) + struct.pack('<ii', len(payload), len(name)) + name
        return struct.pack('<i', len(header)) + header + payload

    def test_resources_dat_to_table(self):
        payload = b'<definitions>' + bytes(range(200)) + b'</definitions>'
        apk = tables.Apk.__new__(tables.Apk)
        apk.path, apk.zip = None, zipfile.ZipFile(fake_apk({
            'assets/bin/Data/Managed/Resources/BrewedInk.MarkdownSupport.Highlight.dll-resources.dat': self.dat(payload)}))
        table = tables.highlight_table(apk).decode('ascii').split('\n')
        self.assertEqual(table[0], f'//== RESOURCE Some.Resource.xml {len(payload)} {hashlib.sha256(payload).hexdigest()}')
        self.assertTrue(all(len(l) <= 76 for l in table[1:]))
        self.assertEqual(base64.b64decode(''.join(table[1:])), payload)

    def test_folder_of_entries_works_like_the_zip(self):
        payload = b'xyz' * 50
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'assets', 'bin', 'Data', 'Managed', 'Resources')
            os.makedirs(p)
            with open(os.path.join(p, 'BrewedInk.MarkdownSupport.Highlight.dll-resources.dat'), 'wb') as f:
                f.write(self.dat(payload))
            self.assertIn(base64.b64encode(payload)[:20], tables.highlight_table(tables.Apk(d)))

    def test_trailing_bytes_are_an_error(self):
        apk = tables.Apk.__new__(tables.Apk)
        apk.path, apk.zip = None, zipfile.ZipFile(fake_apk({
            'assets/bin/Data/Managed/Resources/BrewedInk.MarkdownSupport.Highlight.dll-resources.dat': self.dat(b'ab') + b'!'}))
        with self.assertRaises(ValueError):
            tables.highlight_table(apk)


class LiteralTable(unittest.TestCase):
    class FakeLits:
        def __init__(self, texts):
            self.texts = texts

        def slot(self, va):
            return self.texts.get(va)

    def test_keys_are_mapped_back_through_the_build_map(self):
        lits = self.FakeLits({1000: 'Hub', 2000: 'Café "x"'})
        bm = 'native\tA\tB\nslot\t1000\t900\n'
        self.assertEqual(tables.literal_table(lits, ['900', '2000'], bm, False), '900\tHub\n2000\tCafé "x"\n'.encode())
        self.assertEqual(tables.literal_table(lits, ['2000'], bm, True),
                         ('2000\t' + json.dumps('Café "x"', ensure_ascii=False) + '\n').encode())

    def test_unknown_slot_stops(self):
        with self.assertRaises(SystemExit):
            tables.literal_table(self.FakeLits({}), ['5'], '', False)


class CsText(unittest.TestCase):
    def test_type_names_and_literals(self):
        self.assertEqual(tables.cs_type_string('A.B.Outer+Inner`2, Asm, Version=1.0.0.0'), 'global::A.B.Outer.Inner<,>')
        self.assertEqual(tables.cs_type_string('Formatter`3'), 'global::Formatter<,,>')
        self.assertEqual(tables.lit('a"b\\c © \U0001F600'), '"a\\"b\\\\c \\u00A9 \\uD83D\\uDE00"')


APK = os.environ.get('RECOMP_TEST_APK') or os.path.join(REPO, 'v200609', 'com.rustltd.h3vr2.apk')
REWIND = os.environ.get('RECOMP_TEST_REWIND') or os.path.join(REPO, '_analysis', 'v200609', 'rewind_out')
# SHA-256 (first 24 hex digits) of the tables the repairs were developed with (the tables formerly in port/patches)
EXPECTED = {
    '050_string_literals.v200609.tsv': 'c2a51a0f0dbd1e11f222c962',
    '064_string_literal_loads.v200609.tsv': 'b443db54ec6c69911b6097ea',
    '074_hand_poses.v200609.json': 'be8759357e557377a136d64c',
    '134_sirenix_assembly_attributes.v200609.cs.txt': '99c8f8413431479727ef15a7',
    '184_markdig_assembly_attributes.v200609.cs.txt': '27eea11b7c441305672a5002',
    '185_highlight_resources.v200609.txt': '2c4bc69dff7e9abb1d468939',
    '284_humanizer_literals.v200609.tsv': '0f06c0949163aa25698d5858',
}


@unittest.skipUnless(os.path.isfile(APK) and os.path.isdir(REWIND), 'needs the supported APK and Rewind\'s rebuilt DLLs')
class LocalBuild(unittest.TestCase):
    def test_every_table_is_byte_identical(self):
        with tempfile.TemporaryDirectory() as out:
            written = tables.derive(APK, REWIND, out)
            self.assertEqual(sorted(written), sorted(EXPECTED))
            for name, sha in written.items():
                self.assertEqual(sha[:24], EXPECTED[name], name)


if __name__ == '__main__':
    unittest.main()
