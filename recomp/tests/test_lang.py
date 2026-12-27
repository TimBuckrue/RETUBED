"""The languages of RETUBED's window: recomp/release/lang.py, the catalogs in recomp/release/launcher/lang/ (read by
lang.py and launcher/Lang.cs), gui.py's and modman.py's texts in another language, and the window's own text table."""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
RELEASE = os.path.normpath(os.path.join(HERE, '..', 'release'))
sys.path.insert(0, HERE)
sys.path.insert(0, RELEASE)
import gui as G  # noqa: E402
import lang as L  # noqa: E402
import modman as MM  # noqa: E402

LAUNCHER = os.path.join(RELEASE, 'launcher')
CATALOG = os.path.join(LAUNCHER, 'lang', 'zh-CN.json')


def cs_unescape(lit):
    """the text of a C# string literal (between the quotes)"""
    return re.sub(r'\\(.)', lambda m: {'n': '\n', 'r': '\r', 't': '\t'}.get(m.group(1), m.group(1)), lit)


def placeholders(text):
    return sorted(re.findall(r'\{[A-Za-z0-9_]+\}', text))


class LangTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='retubed_lang_')
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.data = os.path.join(self.tmp, 'data')
        os.makedirs(self.data)
        p = mock.patch.dict(os.environ)
        p.start()
        self.addCleanup(p.stop)
        os.environ.pop('RETUBED_LANG', None)
        self.addCleanup(self.forget)

    def forget(self):
        L._active = None
        L._code = None

    def run_cmd(self, *argv):
        out = []
        with mock.patch.object(G, 'OUT', out):
            code = G.main(list(argv) + ['--data', self.data])
        self.assertEqual(out[-1]['e'], 'result', out)
        self.assertEqual(out[-1]['code'], code, out)
        return out[-1]

    # ---- which language is in use
    def test_english_by_default_and_the_languages_here(self):
        self.assertEqual(L.current(self.data), 'en')
        self.assertEqual(L.available()[0], {'code': 'en', 'name': 'English'})
        self.assertIn({'code': 'zh-CN', 'name': '简体中文'}, L.available())
        self.assertEqual(L.catalog('zh-CN')['name'], '简体中文')
        self.assertEqual(L.catalog('nope'), {})
        self.assertEqual(L.catalog('../launcher/lang/zh-CN'), {})

    def test_retubed_lang_first_then_the_saved_language(self):
        L.set_language(self.data, 'zh-CN')
        self.assertEqual(L.setting(self.data), 'zh-CN')
        self.assertEqual(L.current(self.data), 'zh-CN')
        with mock.patch.dict(os.environ, {'RETUBED_LANG': 'en'}):
            self.assertEqual(L.current(self.data), 'en')
        with mock.patch.dict(os.environ, {'RETUBED_LANG': 'xx-YY'}):
            self.assertEqual(L.current(self.data), 'en', 'a language that is not here is English')
        # the other keys of <data>\launcher.json stay (the window's Lang.cs writes its own)
        with open(os.path.join(self.data, L.SETTINGS), 'w', encoding='utf-8') as f:
            json.dump({'lang': 'zh-CN', 'other': 1}, f)
        L.set_language(self.data, 'en')
        with open(os.path.join(self.data, L.SETTINGS), encoding='utf-8') as f:
            self.assertEqual(json.load(f), {'lang': 'en', 'other': 1})

    def test_set_lang_and_status(self):
        r = self.run_cmd('status')
        self.assertEqual(r['lang'], {'current': 'en', 'available': L.available()})
        r = self.run_cmd('set', '--lang', 'zh-CN')
        self.assertTrue(r['ok'])
        self.assertEqual(r['lang'], 'zh-CN')
        self.assertEqual(L.setting(self.data), 'zh-CN')
        self.assertEqual(self.run_cmd('status')['lang']['current'], 'zh-CN')
        r = self.run_cmd('set', '--lang', 'xx-YY')
        self.assertFalse(r['ok'])
        self.assertEqual(L.setting(self.data), 'zh-CN', 'nothing was changed')
        self.assertTrue(r['lines'][0].startswith('xx-YY'), r['lines'])

    # ---- the texts
    def test_gui_and_modman_texts_in_chinese(self):
        self.assertEqual(G.T('busy'), 'RETUBED is already setting up the game in another window.')
        self.assertEqual(MM.T('installed', name='A v1'), 'Installed A v1.')
        L.set_language(self.data, 'zh-CN')
        L.use(self.data)
        self.assertEqual(G.T('busy'), '另一个窗口里的 RETUBED 正在设置游戏。')
        self.assertEqual(MM.T('installed', name='A v1'), '已安装 A v1。')
        self.assertEqual(MM.T('problem_missing_dep', dep='test.lib'), '需要 test.lib，但它没有安装。')
        self.assertEqual(G.T('build_code', code=3), '构建已停止，代码 3。')
        # the whole lines of the other modules (rl_build.py's progress, gui.py's own)
        self.assertEqual(L.tr('Checking your APK'), '正在检查你的 APK')
        self.assertEqual(L.tr('not a line the catalog has'), 'not a line the catalog has')

    def test_gui_line_progress_and_result_are_translated(self):
        L.set_language(self.data, 'zh-CN')
        L.use(self.data)
        out = []
        with mock.patch.object(G, 'OUT', out):
            G.line('Checking your APK')
            G.progress('Recovering the game code')
            G.result(False, 1, lines=['No headset found.'])
        self.assertEqual([e['text'] for e in out if e['e'] == 'line'], ['正在检查你的 APK'])
        self.assertEqual([e['text'] for e in out if e['e'] == 'progress'], ['正在恢复游戏代码'])
        self.assertEqual([e for e in out if e['e'] == 'result'][0]['lines'], ['未找到头显。'])

    # ---- the catalog and the code agree
    def test_the_chinese_catalog_has_every_text_of_the_window_and_the_commands(self):
        with open(CATALOG, encoding='utf-8') as f:
            cat = json.load(f)
        strings = cat['strings']
        keys, english = set(), {}
        for fn in ('Retubed.cs', 'ModsView.cs', 'SavesView.cs'):
            with open(os.path.join(LAUNCHER, fn), encoding='utf-8') as f:
                src = f.read()
            self.assertNotIn('public const string', src, f'{fn}: the window text goes through Lang.T')
            for m in re.finditer(r'Lang\.T\("([^"]+)",\s*"((?:[^"\\]|\\.)*)"\)', src):
                keys.add(m.group(1))
                english[m.group(1)] = cs_unescape(m.group(2))
        for k, (_, text) in G.TEXT.items():
            keys.add('gui.' + k)
            english['gui.' + k] = text
        for k, (_, text) in MM.TEXT.items():
            keys.add('modman.' + k)
            english['modman.' + k] = text
        self.assertEqual(sorted(keys - set(strings)), [], 'the code has text the catalog does not name')
        self.assertEqual(sorted(set(strings) - keys), [], 'the catalog names keys the code does not have')
        for k in keys:
            self.assertEqual(placeholders(strings[k]), placeholders(english[k]), f'{k}: its {{placeholders}} changed')
        self.assertEqual(strings['LauncherText.Title'], 'RETUBED')
        self.assertTrue(all(isinstance(v, str) and v for v in strings.values()))

    def test_the_whole_line_table_names_real_lines(self):
        with open(CATALOG, encoding='utf-8') as f:
            cat = json.load(f)
        srcs = ''
        for path in (os.path.join(RELEASE, 'rl_build.py'), os.path.join(RELEASE, 'gui.py'), os.path.join(RELEASE, 'update.py'),
                     os.path.join(HERE, '..', 'headset.py')):
            with open(path, encoding='utf-8') as f:
                srcs += f.read()
        for line in cat['text']:
            # headset.py joins the first two lines of a refusal with a space (saves-json "message"): two lines here
            joined = any(line[i] == ' ' and line[:i] in srcs and line[i + 1:] in srcs for i in range(1, len(line) - 1))
            self.assertTrue(line in srcs or joined, 'not a line of the sources any more: ' + line)
        self.assertEqual(cat['text']['Checking your APK'], '正在检查你的 APK')

    def test_the_window_reads_the_same_files(self):
        # Lang.cs and lang.py read the same folder and the same setting; the window starts in another language
        # after Options -> Language only when both name the language list from the catalog files
        with open(os.path.join(LAUNCHER, 'Lang.cs'), encoding='utf-8') as f:
            cs = f.read()
        self.assertIn('launcher", "lang")', cs)
        self.assertIn('"launcher.json"', cs)
        self.assertIn('RETUBED_LANG', cs)
        with open(os.path.join(LAUNCHER, 'Retubed.cs'), encoding='utf-8') as f:
            cs = f.read()
        self.assertIn('Lang.Init(app, data)', cs)
        self.assertIn('set --lang ', cs)


if __name__ == '__main__':
    unittest.main()
