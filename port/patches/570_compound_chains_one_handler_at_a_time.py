"""Interactable.AddedToCompound / RemovedFromCompound: an item's parent-handler chains go on and come off the compound's
events one handler at a time (see port/REPAIRS.md #570). RETIRED in game build v200609: the game now subscribes one
forwarding method per event (OnParentGrabbed, OnParentDropped, ... each invoking its chain), so a chain never goes on
or comes off a compound's event as a multicast delegate and the fault this guard avoided cannot happen. The patch checks
that shape and stops otherwise. The history (v200596 to v200599):

When an item joins a compound (a magazine locked into a firearm, an attachment on a rail, sosig parts), it adds each of
its six parent-handler chains (OnParentGrab, OnParentDrop, OnParentHoverStart, OnParentHoverEnd, OnParentFirstGrab,
OnParentLastDrop) to the compound's matching event as one delegate, and takes it off again as one delegate when it
leaves (machine code 0x4C8AA34 / 0x4C8AB10, v200596: the fields go straight to the add / remove accessors). Taking a
chain of two or more handlers off with one Delegate.Remove can leave a multicast delegate whose list holds a single
handler; the class library does not fold that back into a plain delegate (Quest's IL2CPP MulticastDelegate.RemoveImpl
0x895D838..0x895D8DC, and Mono's, the same code). The next removal of a single handler from it throws
InvalidOperationException (0x895D80C). That is what happens when the compound is destroyed: Throwable.OnDestroy stops
at its first such removal, and its later unsubscriptions are skipped. Quest throws the same; the PC build no longer does.
The same removal leaves an empty multicast list when the event holds just that chain's handlers in another array
(an array of length 0, 0x895D884). Quest's multicast invoke runs no handler for it (InteractEvent stub 0x4108C0C reads the
length first); the PC player's Mono throws IndexOutOfRangeException on invoke. The guard never makes that list either.

The guard: two helpers on Interactable. RecompAddChain adds the chain's handlers one by one (the same list as the one
Delegate.Combine makes). RecompRemoveChain finds the chain where Delegate.Remove finds it (the last place its handlers
stand together, in order; a single handler it holds when the event has only one), takes the handlers from the end of the
event's list down to that place off one by one, and puts the ones after the chain back in order. The event ends with the
same handlers in the same order as with Delegate.Remove, always as a well-formed delegate. Handlers repeated in several
chains (SosigBody.LinkGrabbed on every link, a VirtualJoint's GrabChanged on both of its bodies) stay where the original
leaves them; taking the chain's own handlers off from their last place would not do that.

Nothing is quoted from the recovered code: the six add and the six remove statements (an event of the compound's
Interactable, a parent-handler field of this one) are found by their shape inside the two methods, the backing field of
each event by its declaration.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 570
P = 'Footlong/Footlong/Interactable.cs'
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
if not os.path.exists(path(P)):
    print(f'{N}: Interactable not in this tree - skipped'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
NL = '\r\n' if '\r\n' in s else '\n'
FWD = ('OnParentGrabbed', 'OnParentDropped', 'OnParentHoverStarted', 'OnParentHoverEnded', 'OnParentFirstGrabbed',
       'OnParentLastDropped')
if all(re.search(rf'private void {f}\(InteractionHand \w+\)', s) for f in FWD) and not re.search(r'\+= this\.m_OnParent', s) \
        and not re.search(r'-= this\.m_OnParent', s):
    print(f'{N}: retired - the game subscribes one forwarding handler per compound event since v200609 (nothing to repair)')
    sys.exit(0)
raise SystemExit(f'{N}: neither the v200609 forwarding handlers nor a shape this patch knows (the v200599 version is in git history)')
