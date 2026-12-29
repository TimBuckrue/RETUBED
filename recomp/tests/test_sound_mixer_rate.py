"""game_settings.py: FMOD's mixer rate and buffer, written into the player's resources.assets at assembly (#865)."""
import os
import shutil
import struct
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'player'))
import game_settings as G  # noqa: E402

ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
PLAYER_DATA = os.environ.get('RECOMP_EMPTY_PLAYER_DATA') or \
    os.path.join(ROOT, 'unity', 'RecompEmpty', 'Builds', 'RETUBED', 'RETUBED_Data')


def text(s):
    b = s.encode()
    return struct.pack('<i', len(b)) + b + b'\0' * (-len(b) % 4)


def platform(ident='default', parent='', name='FMODStudioSettingsPlatform', build_dir='', flag=0):
    values = b''.join(text(build_dir) + struct.pack('<i', 0) if f == 'BuildDirectory' else struct.pack('<ii', i, flag)
                      for i, f in enumerate(G.FMOD_PROPERTIES))
    return b'\0' * 28 + text(name) + text(ident) + text(parent) + struct.pack('<i', 1) + values + b'\0' * 40


class LayoutTests(unittest.TestCase):
    def test_finds_every_property(self):
        for build_dir in ('', 'Desktop'):
            raw = platform(build_dir=build_dir)
            at = G.fmod_default_platform(raw)
            for i, f in enumerate(G.FMOD_PROPERTIES):
                if f != 'BuildDirectory':
                    self.assertEqual(struct.unpack_from('<ii', raw, at[f]), (i, 0), f)

    def test_other_objects_are_not_taken(self):
        self.assertIsNone(G.fmod_default_platform(platform(name='SomethingElse')))
        self.assertIsNone(G.fmod_default_platform(platform(ident='playInEditor')))
        self.assertIsNone(G.fmod_default_platform(platform(ident='2c5177b1', parent='default')))

    def test_an_unknown_layout_stops(self):
        with self.assertRaises(SystemExit):
            G.fmod_default_platform(platform(flag=7))

    def test_the_buffer_is_no_longer_than_windows_default(self):
        m = G.FMOD_MIXER
        self.assertLessEqual(m['DSPBufferLength'] * m['DSPBufferCount'] / m['SampleRate'], 512 * 4 / 48000)

    def test_a_player_without_the_file_is_left_alone(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(G.ensure_fmod_mixer(d))


@unittest.skipUnless(os.path.isfile(os.path.join(PLAYER_DATA, 'resources.assets')), 'no empty player here')
class PlayerTests(unittest.TestCase):
    def test_only_the_three_settings_change(self):
        with tempfile.TemporaryDirectory() as d:
            p = shutil.copy2(os.path.join(PLAYER_DATA, 'resources.assets'), d)
            with open(p, 'rb') as f: before = f.read()
            self.assertTrue(G.ensure_fmod_mixer(d))
            with open(p, 'rb') as f: after = f.read()
            self.assertEqual(len(before), len(after))
            self.assertLessEqual(sum(a != b for a, b in zip(before, after)), 24)
            got = []
            for o in next(iter(G.UnityPy.load(after).files.values())).objects.values():
                if o.type.name == 'MonoBehaviour':
                    r = o.get_raw_data()
                    at = G.fmod_default_platform(r) if r[32:58] == b'FMODStudioSettingsPlatform' else None
                    if at: got.append({f: struct.unpack_from('<ii', r, at[f]) for f in G.FMOD_MIXER})
            self.assertEqual(got, [{f: (v, 1) for f, v in G.FMOD_MIXER.items()}])
            self.assertFalse(G.ensure_fmod_mixer(d))


if __name__ == '__main__':
    unittest.main()
