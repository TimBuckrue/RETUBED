"""Audio.LoadBankInternal: FMOD BANK_INFO setup merged into an ExternalReference local (see port/REPAIRS.md #014).

Rewind reused the `ExternalReference refId` local (same-size struct) for the BANK_INFO initialization, giving
`new ExternalReference(Reference<string>(SizeOf), null, (string)openCallback, Reference<ReferencableAsset>(SelfPtr))`
followed by reads of its private fields into `info.*` (Note: "a reference stored over the fields of a struct").
The data flow maps each info field to its source unambiguously: size = Marshal.SizeOf<BANK_INFO>(),
userdata = LoadedBankData.SelfPtr, userdatalength = 0 (the null), opencallback = PackedBankOpenCallback —
FMOD's standard custom-file-callback setup for RuntimeManager.LoadBank(name, BANK_INFO, …).
Since game build v200609 the game passes its own cached delegates (CachedPackedBank{Open,Close,Read,Seek}Callback-
Delegate, static fields set in the static constructor; the open one is the value merged into the struct) and
declares `info` itself: the block from the SizeOf local to the seek callback is found by shape and rewritten.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, _block_end

F = 'Footlong/Audio.cs'
TAG = '// REPAIRED (port/REPAIRS.md #014)'
s = read(F)
m = re.search(r'private void LoadBankInternal\(FmodBankDef bank, FmodBankLanguage language\)\s*\{', s)
if not m:
    raise SystemExit('014: LoadBankInternal not found')
a = m.end() - 1
b = _block_end(s, a)
body = s[a:b]
if TAG in body:
    print('014: already applied'); sys.exit(0)
nl = '\r\n' if '\r\n' in body else '\n'
blk = re.search(r'^(?P<i>\t+)int (?P<n>\w+) = Marshal\.SizeOf<BANK_INFO>\(\);\r?\n(?P<mid>(?:(?P=i)[^\n]*\n)*?)(?P=i)info\.seekcallback = (?P<seek>\w+);\r?\n', body, re.M)
if not blk:
    raise SystemExit('014: the BANK_INFO block (SizeOf ... seekcallback) was not found')
mid = blk['mid']
if 'new ExternalReference(__Rewind.Reference<string>' not in mid or 'CachedPackedBankOpenCallbackDelegate' not in mid \
        or 'SelfPtr' not in mid or mid.count('string bankName = localizedBank.BankName;') != 1:
    raise SystemExit('014: the BANK_INFO block does not have the v200609 shape (cached delegates, merged ExternalReference)')
i = blk['i']
L = [f'{TAG}: BANK_INFO init was merged into an ExternalReference local; the game\'s cached delegates',
     'string bankName = localizedBank.BankName;',
     'info.size = Marshal.SizeOf<BANK_INFO>();',
     'info.userdata = loadedBankData.SelfPtr;',
     'info.userdatalength = 0;',
     'info.opencallback = CachedPackedBankOpenCallbackDelegate;',
     'info.closecallback = CachedPackedBankCloseCallbackDelegate;',
     'info.readcallback = CachedPackedBankReadCallbackDelegate;',
     'info.seekcallback = CachedPackedBankSeekCallbackDelegate;']
body = body[:blk.start()] + ''.join(i + l + nl for l in L) + body[blk.end():]
write(F, s[:a] + body + s[b:])
print('014: applied')
