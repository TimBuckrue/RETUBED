"""LocalizationManager: the two FindObjectsOfTypeAll results are cast, not converted with as (see port/REPAIRS.md #791).

The machine code (v200609) of RegisterSceneSources (0x86e1538) and DoLocalizeAll (0x86e2ba4) tests the returned Object[]
against LanguageSource[] and Localize[] (0x86e15dc and 0x86e2c3c, the IsInst helper) and, on a mismatch, calls the
InvalidCastException thrower (0x86e16bc and 0x86e2d04): a castclass. The recovered C# used as, which turns a wrongly
typed array into null and throws NullReferenceException at its Length instead. Only the exception type differs, and
Unity returns an array of the requested type, so no player saw it. Both are casts again. Found by shape: the one
FindObjectsOfTypeAll(typeof(X)) as X[] in each method.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 791
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'I2.Runtime/I2/Loc/LocalizationManager.cs'
if not os.path.exists(path(P)):
    print(f'{N}: LocalizationManager not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
done = 0
for t in ('LanguageSource', 'Localize'):
    rx = re.compile(r'(?P<pre>' + t + r'\[\] \w+ = )Resources\.FindObjectsOfTypeAll\(typeof\(' + t + r'\)\) as ' + t + r'\[\];')
    ms = list(rx.finditer(s))
    if len(ms) != 1:
        raise SystemExit(f'{N}: FindObjectsOfTypeAll as {t}[] x{len(ms)} (expected 1)')
    m = ms[0]
    s = s[:m.start()] + f"{m['pre']}({t}[])Resources.FindObjectsOfTypeAll(typeof({t})); {TAG}: a cast" + s[m.end():]
    done += 1
write(P, s)
print(f'{N}: LocalizationManager: {done} FindObjectsOfTypeAll results cast')
