"""Repair #586 (port/REPAIRS.md): the round carrier's chamberable range tested where the closing bolt crosses the load
point, on by default, `-carrier-feed-at-crossing off` turns it off.

The patch is run on a small stand-in tree written here (our own text in the shapes the patch looks for, no game code):
both load crossings run inside Begin / End, UpdateCyclic keeps the blend first, IsWithinChamberableRange asks the
crossing first, a second run says "already applied", a tree with one load crossing is refused. The helper text is the
one in port/src, its switch reads "off" only, and the game's switch reaches the game after `--` unchanged."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
PATCH = os.path.join(ROOT, 'port', 'patches', '586_carrier_feed_at_crossing.py')
HELPER = os.path.join(ROOT, 'port', 'patches', '586_PortCarrierCrossing.cs')
SRC_HELPER = os.path.join(ROOT, 'port', 'src', 'Footlong', 'Footlong', 'PortCompat', 'PortCarrierCrossing.cs')
sys.path.insert(0, os.path.join(ROOT, 'recomp', 'release'))
sys.path.insert(0, os.path.join(ROOT, 'recomp', 'player'))

LOAD = '''\t\t\t\t\tif (breeches[k].HasConnectedRoundHolder && !breeches[k].HasRoundOrChambered && {cur} <= breeches[k].ConnectedLoadThreshold)
\t\t\t\t\t{{
\t\t\t\t\t\tfloat {pv} = posNrm;
\t\t\t\t\t\tif (breeches[k].ConnectedLoadThreshold <= {pv})
\t\t\t\t\t\t{{
\t\t\t\t\t\t\tbreeches[k].LoadRoundFromOwnRoundHolder();
\t\t\t\t\t\t}}
\t\t\t\t\t}}
'''

BOLT = '''namespace Footlong.FirearmModules
{
\tpublic class CyclicBolt
\t{
\t\tprivate void StepA(float a)
\t\t{
\t\t\tfor (int k = 0; k < 1; k++)
\t\t\t\t{
''' + LOAD.format(cur='a', pv='p1') + '''\t\t\t\t}
\t\t}

\t\tprivate void StepB(float b)
\t\t{
\t\t\tfor (int k = 0; k < 1; k++)
\t\t\t\t{
''' + LOAD.format(cur='b', pv='p2') + '''\t\t\t\t}
\t\t}
\t}
}
'''

LIFTER = '''using UnityEngine;

namespace Footlong
{
\tpublic class MagazineCarrierLifter : MonoBehaviour
\t{
\t\tpublic class RoundCarrier
\t\t{
\t\t\tpublic Vector2 chamberableAnimationRange = new Vector2(0.6f, 1f);

\t\t\tprivate MagazineCarrierLifter carrier;

\t\t\tpublic bool IsWithinChamberableRange()
\t\t\t{
\t\t\t\treturn true;
\t\t\t}
\t\t}

\t\tprivate bool hasSplitForwardRearAnimation = true;
\t\tprivate Vector2 transitionToForwards = new Vector2(0.9f, 1f);
\t\tprivate Vector2 transitionToRearwards = new Vector2(0f, 0.1f);
\t\tprivate FireControlGroup.KnownComponentRelativePositioning _rearwardAnimation;
\t\tprivate FireControlGroup.KnownComponentRelativePositioning _forwardAnimation;
\t\tprivate bool _hasHoldOpen;
\t\tprivate float _holdOpenMaxCarrierPos;
\t\tprivate float animPosNrm;
\t\tprivate float rearwardForwardT;

\t\tpublic float GetHoldOpenPos()
\t\t{
\t\t\treturn 0f;
\t\t}

\t\tpublic void UpdateCyclic(float cur, float prev)
\t\t{
\t\t\tanimPosNrm = cur;
\t\t}
\t}
}
'''

BOLT_P = os.path.join('Footlong', 'Footlong', 'FirearmModules', 'CyclicBolt.cs')
LIFTER_P = os.path.join('Footlong', 'Footlong', 'MagazineCarrierLifter.cs')


class PatchOnStandIn(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='t586_')
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def write(self, rel, text):
        p = os.path.join(self.tmp, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w', encoding='utf-8', newline='') as f:
            f.write(text)

    def read(self, rel):
        with open(os.path.join(self.tmp, rel), encoding='utf-8') as f:
            return f.read()

    def run_patch(self):
        env = dict(os.environ, PORT_SRC=self.tmp, PORT_GAME_VERSION='v200609')
        return subprocess.run([sys.executable, PATCH], capture_output=True, text=True, env=env)

    def test_applies_once(self):
        self.write(BOLT_P, BOLT)
        self.write(LIFTER_P, LIFTER)
        r = self.run_patch()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        bolt, lifter = self.read(BOLT_P), self.read(LIFTER_P)
        self.assertEqual(bolt.count('PortCarrierCrossing.Begin(breeches[k].ConnectedLoadThreshold, p1)'), 1)
        self.assertEqual(bolt.count('PortCarrierCrossing.Begin(breeches[k].ConnectedLoadThreshold, p2)'), 1)
        self.assertEqual(bolt.count('PortCarrierCrossing.End();'), 2)
        self.assertEqual(bolt.count('LoadRoundFromOwnRoundHolder();'), 2)
        # the load sits in the try, End in the finally
        self.assertRegex(bolt, r'try\s*\{\s*breeches\[k\]\.LoadRoundFromOwnRoundHolder\(\);\s*\}\s*finally')
        # UpdateCyclic keeps the blend before anything else
        self.assertRegex(lifter, r'public void UpdateCyclic\(float cur, float prev\)\s*\{\s*_portRearwardForwardTBefore = rearwardForwardT;')
        # IsWithinChamberableRange asks the crossing first, then the game's own statements
        self.assertRegex(lifter, r'public bool IsWithinChamberableRange\(\)\s*\{\s*if \(global::Footlong\.PortCompat\.PortCarrierCrossing\.Active\)')
        self.assertIn('internal float PortAnimPosAtCrossing(float boltPos, float boltPrev)', lifter)
        self.assertEqual(self.read(os.path.join('Footlong', 'Footlong', 'PortCompat', 'PortCarrierCrossing.cs')),
                         open(HELPER, encoding='utf-8').read())
        r2 = self.run_patch()
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertIn('already applied', r2.stdout)
        self.assertEqual(self.read(BOLT_P), bolt)
        self.assertEqual(self.read(LIFTER_P), lifter)

    def test_refuses_one_load_crossing(self):
        one = BOLT.split('\t\tprivate void StepB')[0] + '\t}\n}\n'
        self.write(BOLT_P, one)
        self.write(LIFTER_P, LIFTER)
        r = self.run_patch()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('x1 (expected 2)', r.stdout + r.stderr)
        self.assertNotIn('PortCarrierCrossing', self.read(LIFTER_P))


class Helper(unittest.TestCase):
    def test_src_copy_is_the_patch_text(self):
        a = open(HELPER, encoding='utf-8').read().replace('\r\n', '\n')
        b = open(SRC_HELPER, encoding='utf-8').read().replace('\r\n', '\n')
        self.assertEqual(a, b)

    def test_on_by_default_off_only_by_value(self):
        s = open(HELPER, encoding='utf-8').read()
        self.assertIn('public const string Switch = "-carrier-feed-at-crossing";', s)
        body = s[s.index('public static bool Read(string[] args)'):]
        body = body[:body.index('\n\t\t}\n') + 5]
        # true when nothing says off; false only for the switch followed by "off"
        self.assertEqual(len(re.findall(r'return true;', body)), 2)
        self.assertEqual(len(re.findall(r'return false;', body)), 1)
        self.assertIn('"off"', body)


class GameSwitchReachesTheGame(unittest.TestCase):
    def test_after_double_dash_unchanged(self):
        import rl_play as RP
        import launcher as LP
        argv = ['--play', '--', '-carrier-feed-at-crossing', 'off']
        out, flags = RP.game_flags(list(argv))
        self.assertEqual(out, argv)
        self.assertEqual(flags, [])
        opts, values, extra, unknown = LP.parse(['--', '-carrier-feed-at-crossing', 'off'])
        self.assertEqual(extra, ['-carrier-feed-at-crossing', 'off'])
        self.assertEqual(unknown, [])


if __name__ == '__main__':
    unittest.main()
