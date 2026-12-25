"""recomplib/landing.py and recomp/dev/repair_landing.py: where a repair lands, and the comparison of two records."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from recomplib.landing import Outline, landings, norm_name  # noqa: E402

SRC = '''namespace N
{
	public class Station
	{
		private struct CG_AddLoot_d__36 : IAsyncStateMachine
		{
			private void MoveNext()
			{
				int a = 1;
			}
		}

		public Awaitable AddLoot(IList<ItemDef> loot)
		{
			CG_AddLoot_d__36 sm = default;
			sm.Start();
			return sm.Task;
		}

		public Awaitable AddLoot(IList<LootItem> loot)
		{
			CG_AddLoot_d__37 sm = default;
			sm.Start();
			return sm.Task;
		}

		public int Price
		{
			get
			{
				return 1;
			}
		}
	}
}
'''


class OutlineTests(unittest.TestCase):
    def test_members_by_name_and_parameter_types(self):
        o = Outline(SRC)
        keys = set(o.members)
        self.assertIn(('Station', 'AddLoot(IList<ItemDef>)'), keys)
        self.assertIn(('Station', 'AddLoot(IList<LootItem>)'), keys)
        self.assertIn(('Station.CG_AddLoot_d__N', 'MoveNext()'), keys)
        self.assertIn(('Station', 'Price'), keys)

    def test_compiler_numbers_masked(self):
        self.assertEqual(norm_name('CG_AddLoot_d__36'), norm_name('CG_AddLoot_d__37'))
        self.assertEqual(norm_name('CG__c__DisplayClass38_0'), 'CG__c__DisplayClassN')

    def test_a_change_lands_in_its_overload(self):
        new = SRC.replace('\t\t\tCG_AddLoot_d__37 sm = default;\n', '\t\t\tvar sm = Make();\n')
        res = landings(SRC, new)
        self.assertEqual([(h['t'], h['m']) for h in res], [('Station', 'AddLoot(IList<LootItem>)')])
        self.assertFalse(res[0]['w'])

    def test_a_whole_member_written(self):
        a = SRC.index('\t\tpublic Awaitable AddLoot(IList<LootItem> loot)')
        b = SRC.index('\t\tpublic int Price')
        new = SRC[:a] + '\t\tpublic async Awaitable AddLoot(IList<LootItem> loot)\n\t\t{\n\t\t\tawait X();\n\t\t}\n\n' + SRC[b:]
        res = landings(SRC, new)
        self.assertTrue(any(h['w'] and h['m'] == 'AddLoot(IList<LootItem>)' for h in res), res)


class CompareTests(unittest.TestCase):
    def run_compare(self, old, new):
        with tempfile.TemporaryDirectory() as d:
            pa, pb = os.path.join(d, 'a.json'), os.path.join(d, 'b.json')
            for p, rec in ((pa, old), (pb, new)):
                with open(p, 'w', encoding='utf-8') as f:
                    json.dump(rec, f)
            r = subprocess.run([sys.executable, os.path.join(HERE, '..', 'dev', 'repair_landing.py'), pa, pb],
                               capture_output=True, encoding='utf-8')
            return r.returncode, r.stdout

    def test_moved_to_another_overload(self):
        h = {'f': 'F.cs', 't': 'N.Station', 'k': 'replace', 'w': False, 'fp': 'abc', 'n': 3, 'p': 3}
        old = {'build': 'v1', 'patches': {'099_x.py': [dict(h, m='AddLoot(IList<LootItem>)')]}}
        new = {'build': 'v2', 'patches': {'099_x.py': [dict(h, m='AddLoot(IList<ItemDef>)')]}}
        rc, out = self.run_compare(old, new)
        self.assertEqual(rc, 1)
        self.assertIn('MOVED', out)
        self.assertIn('AddLoot(IList<ItemDef>)', out)

    def test_gone(self):
        h = {'f': 'F.cs', 't': 'N.Station', 'm': 'Price', 'k': 'replace', 'w': False, 'fp': 'abc', 'n': 1, 'p': 1}
        rc, out = self.run_compare({'build': 'v1', 'patches': {'068_x.py': [h]}}, {'build': 'v2', 'patches': {'068_x.py': []}})
        self.assertEqual(rc, 1)
        self.assertIn('GONE', out)


if __name__ == '__main__':
    unittest.main()
