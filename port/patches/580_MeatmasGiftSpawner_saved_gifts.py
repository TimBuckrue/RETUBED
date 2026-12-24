"""MeatmasGiftSpawner.SaveData / LoadSavedData: which gifts were opened, kept in the profile (see port/REPAIRS.md #580).
RUNTIME. New in game build v200609 (the "Meatmas" update).

The spawner places one gift box per entry of `_gifts` and remembers the opened ones in `_openedGifts` (a gift that was
opened is not placed again). Both methods reach the profile through the interface ISaveDataScope's generic method
GetOrCreateComponent<T>(string, string), a generic virtual call: Rewind left the interface dispatch, the generic method
lookup, and every use of the result opaque (9 and 14 parts not recovered), so the first Start of a spawner threw.

Read from v200609's machine code:
  SaveData (0x4D34290): profile = SaveManager.CurrentProfile (0x4DBD988); name = GiftSaveLocation (0x4D3422C:
    NamespacedName("footlong.base", GiftGroupID)); profile null -> NullReferenceException (0x4D34304); the interface
    slot of ISaveDataScope is looked up in the profile's class (the ldrh #0x12E / ldur #-8 loop, InterfaceInvokeDataSlow
    when absent) and its generic method resolved for the method-ref slot 0xA62A930 (metadata usage kind 6, MethodRef);
    called with (name.Namespace, name.Name); the result's field +0x28 is set to _openedGifts.ToArray(), then
    SetDirtyAndSave() on it.
  LoadSavedData (0x4D331AC): _openedGifts.Clear(); the same lookup and call; null result -> return; field +0x28 null ->
    return; for each element (the length re-read every pass): if _openedGifts does not contain it, Add it (inlined
    List.Add, fast path and AddWithResize).
The type argument: the result is written at +0x28 and is a VersionedJsonSaveComponent (SetDirtyAndSave); the class
with a string[] at +0x28 there is the spawner's own nested SavedMeatmasGiftState (dump: <OpenedGifts>k__BackingField
0x28, size 0x30, JsonProperty OpenedGifts, Version 0), the only save class the type declares. The overload with two
strings matches the two get_Namespace / get_Name arguments of the call.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, replace_method

N = 580
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/MeatmasGiftSpawner.cs'
if not os.path.exists(path('Footlong')):
    print(f'{N}: Footlong not in this tree - nothing to do'); sys.exit(0)
if not os.path.exists(path(P)):
    raise SystemExit(f'{N}: {P} is missing (the spawner came with v200609; look for it under a new name)')
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
for sig in (r'private void SaveData\(\)', r'private void LoadSavedData\(\)'):
    i = s.find(sig.replace('\\', ''))
    if i < 0 or '__Rewind.' not in s[i:i + 1500]:
        raise SystemExit(f'{N}: {sig} not found as an unrecovered body (the recovery changed: check it again)')

SAVE = f'''		private void SaveData()
		{{
			{TAG}: generic virtual call through ISaveDataScope (0x4D34290)
			ISaveDataScope currentProfile = SaveManager.CurrentProfile;
			NamespacedName giftSaveLocation = GiftSaveLocation;
			SavedMeatmasGiftState savedMeatmasGiftState = currentProfile.GetOrCreateComponent<SavedMeatmasGiftState>(giftSaveLocation.Namespace, giftSaveLocation.Name);
			savedMeatmasGiftState.OpenedGifts = _openedGifts.ToArray();
			savedMeatmasGiftState.SetDirtyAndSave();
		}}
'''
LOAD = f'''		private void LoadSavedData()
		{{
			{TAG}: generic virtual call through ISaveDataScope (0x4D331AC)
			_openedGifts.Clear();
			ISaveDataScope currentProfile = SaveManager.CurrentProfile;
			NamespacedName giftSaveLocation = GiftSaveLocation;
			SavedMeatmasGiftState savedMeatmasGiftState = currentProfile.GetOrCreateComponent<SavedMeatmasGiftState>(giftSaveLocation.Namespace, giftSaveLocation.Name);
			if (savedMeatmasGiftState == null || savedMeatmasGiftState.OpenedGifts == null)
			{{
				return;
			}}
			for (int i = 0; i < savedMeatmasGiftState.OpenedGifts.Length; i++)
			{{
				if (!_openedGifts.Contains(savedMeatmasGiftState.OpenedGifts[i]))
				{{
					_openedGifts.Add(savedMeatmasGiftState.OpenedGifts[i]);
				}}
			}}
		}}
'''
s = replace_method(s, r'private void SaveData\(\)', SAVE)
s = replace_method(s, r'private void LoadSavedData\(\)', LOAD)
write(P, s)
print(f'{N}: SaveData and LoadSavedData rebuilt')
