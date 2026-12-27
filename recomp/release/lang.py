"""The language of RETUBED's window (recomp/release/launcher/*.cs) and of the sentences gui.py and modman.py show in it.

English is the source and the fallback: the window's own text (LauncherText, ModsText, SavesText) and the TEXT tables
of gui.py and modman.py stay in the code, and anything a language does not name is shown as written there. A language
is one JSON file in launcher/lang/ named by its code:

  {"name": "简体中文",                       the language's own name, as the window's Options shows it
   "strings": {"LauncherText.Title": "...",   keyed as in the source: class.field of the window's C#, and the TEXT key
               "gui.busy": "...",              of gui.py and modman.py with its module in front
               "modman.installed": "..."},
   "text": {"Checking your APK": "..."}}     whole English lines of other modules (rl_build.py's progress lines, ...)
                                              -> the same line in this language (L.tr)

Which language is in use: RETUBED_LANG (a code; tests and a look at another language), else <data>\\launcher.json
"lang" (written on the window's first start from the Windows display language, and by Options -> Language), else
English. The window has the same rules in recomp/release/launcher/Lang.cs (which also reads the catalog files).
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
LANG_DIR = os.path.join(HERE, 'launcher', 'lang')
SETTINGS = 'launcher.json'      # in <data>: {"lang": "zh-CN"}
ENGLISH = 'en'

_catalogs = {}                  # code -> the catalog dict ({} when there is no such file)
_active = None                  # the catalog of the language in use (L.use, or from RETUBED_LANG)
_code = None


def catalog(code):
    """the catalog of a language code ({} for English and for a code that has no file here)"""
    if not code or code == ENGLISH:
        return {}
    if code not in _catalogs:
        cat = {}
        if isinstance(code, str) and code.replace('-', '').replace('_', '').isalnum():
            try:
                with open(os.path.join(LANG_DIR, code + '.json'), encoding='utf-8') as f:
                    got = json.load(f)
                if isinstance(got, dict):
                    cat = got
            except (OSError, ValueError):
                pass
        _catalogs[code] = cat
    return _catalogs[code]


def available():
    """[{'code': 'en', 'name': 'English'}, ...]: English first, then the catalog files by code"""
    out = [{'code': ENGLISH, 'name': 'English'}]
    try:
        names = sorted(f for f in os.listdir(LANG_DIR) if f.lower().endswith('.json'))
    except OSError:
        names = []
    for f in names:
        code = f[:-5]
        out.append({'code': code, 'name': str(catalog(code).get('name') or code)})
    return out


def setting(data):
    """the language saved for this data folder (<data>\\launcher.json), or ''"""
    try:
        with open(os.path.join(data, SETTINGS), encoding='utf-8') as f:
            got = json.load(f)
        v = got.get('lang') if isinstance(got, dict) else None
        return v.strip() if isinstance(v, str) else ''
    except (OSError, ValueError):
        return ''


def current(data=''):
    """the language code in use: RETUBED_LANG, else the one saved in <data>\\launcher.json, else English"""
    for code in (os.environ.get('RETUBED_LANG', '').strip(), setting(data) if data else ''):
        if code:
            return code if code == ENGLISH or catalog(code) else ENGLISH
    return ENGLISH


def set_language(data, code):
    """remember the language for this data folder (the window's Options -> Language: gui.py set --lang)"""
    path = os.path.join(data, SETTINGS)
    s = {}
    try:
        with open(path, encoding='utf-8') as f:
            got = json.load(f)
        if isinstance(got, dict):
            s = got
    except (OSError, ValueError):
        pass
    s['lang'] = code
    os.makedirs(data, exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(s, f, ensure_ascii=False, indent=1)


def use(data=''):
    """the language of this run: gui.py main() calls it once with the data folder"""
    global _active, _code
    _code = current(data)
    _active = catalog(_code)
    return _code


def _cat():
    if _active is None:
        use()
    return _active


def T(key, english):
    """the text of key in the language in use, or english when that language has none"""
    v = _cat().get('strings')
    v = v.get(key) if isinstance(v, dict) else None
    return v if isinstance(v, str) and v else english


def tr(text):
    """a whole line printed by another module (rl_build.py, update.py, ...): the language's line, or the line itself"""
    if not isinstance(text, str):
        return text
    v = _cat().get('text')
    v = v.get(text) if isinstance(v, dict) else None
    return v if isinstance(v, str) and v else text
