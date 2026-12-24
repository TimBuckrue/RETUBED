"""Audio: keep the FMOD bank-file callback delegates alive (see port/REPAIRS.md #068). RETIRED in game build v200609.

The game itself now caches the four file callbacks in static fields (CachedPackedBank*CallbackDelegate, set in the
static constructor beside its event callback) and #014 passes them, so nothing is left to repair. The patch checks
that the game's cached fields are there and stops otherwise. The history (v200551 to v200599):

Audio.LoadBankInternal hands FMOD four file callbacks (open/close/read/seek) through BANK_INFO, written as method
groups: `info.readcallback = PackedBankReadCallback;` - a new delegate each time, referenced by nothing once the
call returns. Under IL2CPP (the shipped Quest build) a static [MonoPInvokeCallback] method is a fixed native function
pointer, so that is harmless. Under Mono (the PC player) FMOD keeps the delegate's native thunk and calls it from
its own threads for the whole life of the bank (sample data and streamed sounds are read on demand); once the
garbage collector has reclaimed the delegate, those calls run through freed memory and corrupt the managed heap.
Found by the first player runs: a crash inside the Mono GC a few seconds in, at a random frame and player-loop
phase, sooner the more often the GC ran (unity_test_kit GcStress, -porttest-gcstress). The game already caches its
FMOD event callback this way (CachedCallbackDelegate); the four file callbacks get the same treatment.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read

REL = 'Footlong/Audio.cs'
s = read(REL)
need = [f'private static readonly FILE_{k.upper()}_CALLBACK CachedPackedBank{k}CallbackDelegate;' for k in ('Open', 'Close', 'Read', 'Seek')]
missing = [n for n in need if s.count(n) != 1]
if missing:
    raise SystemExit(f'068: the game\'s cached file callbacks (v200609) are not there: {missing}')
print('068: retired - the game caches its FMOD bank file callbacks itself since v200609 (nothing to repair)')
