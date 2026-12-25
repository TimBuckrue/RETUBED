"""The converter compiles the kit's PortTest.Game from recomp/assemblies.json, Unity from PortTest.Game.asmdef: every
assembly the asmdef names must be a reference in the converter's description too, or a player's setup stops at
PortTest.Game's compile (as it did when the wrist menu brought in TextMeshPro)."""
import json
import os
import unittest

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))


class KitReferences(unittest.TestCase):
    def test_asmdef_references_in_description(self):
        asmdef = json.load(open(os.path.join(ROOT, 'port', 'unity_test_kit', 'Assets', 'PortTest', 'Game',
                                             'PortTest.Game.asmdef'), encoding='utf-8'))
        desc = json.load(open(os.path.join(ROOT, 'recomp', 'assemblies.json'), encoding='utf-8'))
        entry = [e for e in desc['assemblies'] if e['name'] == 'PortTest.Game']
        self.assertEqual(len(entry), 1)
        missing = [r for r in asmdef['references'] if r not in entry[0]['references']]
        self.assertEqual(missing, [], 'in PortTest.Game.asmdef, not in recomp/assemblies.json')


if __name__ == '__main__':
    unittest.main()
