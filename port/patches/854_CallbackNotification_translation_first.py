"""I2 CallbackNotification.OnModifyLocalization: the translation is fetched before MainTranslation is read (see
port/REPAIRS.md #854). The machine code (0x86bd83c) calls GetTranslation (0x86bd900) and only then loads
Localize.MainTranslation (0x86bd904..0x86bd90c) as the receiver of Replace. Found by shape (machine code comparison
sweep, third pass).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 854
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'I2.Runtime/I2/Loc/CallbackNotification.cs'
if not os.path.exists(path(P)):
    print(f'{N}: CallbackNotification not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)


def one(rx, what, a=0, b=None):
    ms = list(re.compile(rx, re.M).finditer(s, a, len(s) if b is None else b))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {what} x{len(ms)} (expected 1)')
    return ms[0]


def body(sig, what):
    m = one(sig + r'\s*\{', what)
    return m.end() - 1, _block_end(s, m.end() - 1)


m = one(r'^(?P<i>\t+)Localize\.MainTranslation = Localize\.MainTranslation\.Replace\((?P<k>"[^"]*"), (?P<t>LocalizationManager\.GetTranslation\("[^"]*"\))\);(?P<e>\r?\n)', 'the replace')
i, e = m['i'], m['e']
s = s[:m.start()] + f"{i}string portTranslation{N} = {m['t']}; {TAG}: fetched first, as compiled{e}{i}Localize.MainTranslation = Localize.MainTranslation.Replace({m['k']}, portTranslation{N}); {TAG}{e}" + s[m.end():]
write(P, s)
print(f'{N}: CallbackNotification fetches the translation before reading MainTranslation')
