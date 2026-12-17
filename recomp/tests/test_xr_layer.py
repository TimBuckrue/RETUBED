"""The OpenXR API layer for the Vulkan start (recomp/player/xr_layer): it builds, and in the stand-in checks the
runtime sees one OpenXR instance with one Vulkan instance where it used to see two. Nothing here starts the game or
reaches a VR runtime: standin_check.py plays the loader and the runtime; loader_check.py runs the real OpenXR loader
against the stand-in runtime only (RECOMP_TEST_OPENXR_LOADER names the game's openxr_loader.dll; skipped without it).
Needs MSVC's cl.exe and link.exe and the Windows SDK's kernel32.lib; skipped without them."""
import io
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'player', 'xr_layer')))
import build_xr_layer as BX  # noqa: E402

HAVE_TOOLS = sys.platform == 'win32' and bool(BX.find_msvc_bin()) and bool(BX.find_kernel32_lib_dir())
LOADER = os.environ.get('RECOMP_TEST_OPENXR_LOADER', '')


@unittest.skipUnless(HAVE_TOOLS, 'needs MSVC cl.exe/link.exe and the Windows SDK')
class XrLayerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix='xr_layer_')
        with redirect_stdout(io.StringIO()):
            cls.rc = BX.build(cls.tmp)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_build(self):
        self.assertEqual(self.rc, 0)
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, BX.DLL)))
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, BX.MANIFEST)))
        # only the layer's own manifest in the folder the loader scans
        self.assertEqual([f for f in os.listdir(self.tmp) if f.endswith('.json')], [BX.MANIFEST])

    def test_standin_checks(self):
        out = io.StringIO()
        with redirect_stdout(out):
            rc = BX.check(self.tmp)
        self.assertEqual(rc, 0, out.getvalue())
        self.assertNotIn('FAIL', out.getvalue())
        with open(os.path.join(self.tmp, 'standin_fixed.txt'), encoding='utf-8') as f:
            log = f.read()
        self.assertIn('refused (XR_ERROR_RUNTIME_UNAVAILABLE)', log)
        self.assertIn('asked 1 time(s), 0 refused, with 1 Vulkan instance(s)', log)

    @unittest.skipUnless(os.path.isfile(LOADER), 'needs RECOMP_TEST_OPENXR_LOADER (the game\'s openxr_loader.dll)')
    def test_real_loader(self):
        out = io.StringIO()
        with redirect_stdout(out):
            rc = BX.check(self.tmp, LOADER)
        self.assertEqual(rc, 0, out.getvalue())
        self.assertIn('refuse: 0 failure(s)', out.getvalue())
        self.assertIn('passthrough: 0 failure(s)', out.getvalue())


if __name__ == '__main__':
    unittest.main()
