"""GridStorage.AddToStack does not throw when nobody listens to onPlayerStoreOrRemove. RUNTIME.

`Action action = onPlayerStoreOrRemove; action();` threw NullReferenceException when the event had no subscriber
(6 times in the 2026-12-09 headset session, from InteractionHand.Update): onStoreOrRemove and UpdateStoredMass after
it were skipped and the rest of that hand's Update was aborted. The sibling path of the same class has
`onPlayerStoreOrRemove?.Invoke()`. Fix: the same null-conditional call. Not compared with the machine code.
RETIRED in game build v200609: the game calls `onPlayerStoreOrRemove?.Invoke()` there itself. The patch checks that and
stops on a build that has the old two-statement call without its repair.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 554
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
REL = 'Footlong/Footlong/GridStorage.cs'
if not os.path.exists(path(REL)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)
s = read(REL)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
OLD = ('\t\t\t\tAction action = onPlayerStoreOrRemove;\n'
       '\t\t\t\taction();\n')
if s.count(OLD):
    raise SystemExit(f'{N}: the unguarded call is back (the v200599 repair, in git history, has to be re-applied)')
if s.count('onPlayerStoreOrRemove?.Invoke();') < 2:
    raise SystemExit(f'{N}: expected the game\'s own null-conditional call in AddToStack (v200609)')
print(f'{N}: retired - the game guards the callback itself since v200609 (nothing to repair)')
