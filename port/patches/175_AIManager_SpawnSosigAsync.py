"""AIManager.SpawnSosigAsync re-lifted from the machine code (see port/REPAIRS.md #175). RUNTIME.

<SpawnSosigAsync>d__38.MoveNext (0x4CF6164) spawns the body, then awaits Items.SpawnItemAsync (0x4CE12AC) three more
times: each outfit item, the held item of each hand, each inventory item. For the rotation of those three spawns
the code reads the 16 bytes at offset 0 of the static fields (`ldr x8,[x22]; ldr x8,[x8,#0xB8]; ldp s11,s12,[x8];
ldp s13,s14,[x8,#8]`) of the class in slot 0xA5BFCC8 - the same slot and the same instructions that the
synchronous twin AIManager.SpawnSosig (0x4CF2F30, 0x4CF3584..0x4CF359C) uses for the argument Rewind recovered there
as `Quaternion.identity` (Vector3.zero likewise comes from slot 0xA5C3628 in both). In the async state machine Rewind
left those reads opaque (`__load8((__load8(173612688L) + 184L))`, `__load4(tN)` x4). The first one threw inside
the async method on the first outfit item: the exception went into the Awaitable<Sosig> that SosigSpawner.SpawnAsync
discards, so nothing was logged, and every sosig spawned this way kept only its body, stats and mustard - no outfit,
no weapon in hand, no inventory, no behaviors (SosigBrain.AddBehavior), no neutral-threat assessment, no Scannable
def, no AIManager.onSosigSpawned and no onSpawned (SosigSpawnParams.InitializeSosig) callback. 9 per Facility run in
the gap-coverage log (boot_gapcov_fac.log).

Re-lifted whole (as #002 / #103 did for other async methods). Read from the machine code, in order:
  profile == null -> ArgumentNullException("profile"); random = new DeterministicRandom(seed) (0x4CF6470);
  profile.SosigBody (+0x40) TryGetAsset, else LogError(string.Format("Sosig body is unset or missing on profile
  '{0}'", Utils.RefId(profile))) and result null; await SpawnItemAsync(body, position, rotation);
  GetComponent<Sosig>; team (+0x50); stats (+0x78) = Stats.GetAsset() or SosigStatsProfile.Default; linkStats (+0x80)
  likewise; profile (+0x58); Stats TryGetAsset -> body.hasMustard (+0xD8) = HasMustard (+0x5C), SetMustard(HasMustard ?
  MustardVolume (+0x64) : 100f), body.damageRenderer.enableBlood = HasMustard, NaniteGrowthAmount (+0x68) > 0 and
  TryGetComponent<SosigNaniteGrowths> -> growthAmount (+0x38);
  Outfit (+0xA0) TryGetAsset -> GetOutfit(random.Int), for each: await spawn at (Vector3.zero, Quaternion.identity),
  sosig.body.WearWearable(GetComponent<SosigWearable>());
  value = random.Value; leftHanded = value < LeftHandedIncidence (+0x150); hands (+0x30).dominantHandSide (+0x28) =
  !(value < incidence) ? Right : Left;
  Equipment (+0xC0) TryGetAsset -> equipmentList = loot.GetLoot(random.Int); removeTreasure = Facility.I != null &&
  Facility.Run != null && !Run.config.GetMode().keepExtractedLoot (+0x44); backwards over the list: skip null; noLoot
  and not HasProperty<ItemSosigHoldableDef> -> RemoveAt; else removeTreasure and TryGetProperty<ItemLootDef> and
  Treasure (+0x48) -> RemoveAt;
  for hand 0 (right: holdInHandRight +0x148, holdTypeRight +0x14C) and 1 (left: +0x140, +0x144):
  TakeEquipment(type) (0x4CF5314, the recovered local-function helper), if set: hand = hands.GetHand(leftHanded !=
  (i == 0) ? Right : Left), await spawn at (hand.GetDefaultHoldPos, Quaternion.identity), hand.Grab(
  GetComponent<SosigHoldable>());
  then each remaining non-null item: await spawn at (Vector3.zero, Quaternion.identity), and if
  !sosig.body.TryStoreInInventory(GetComponent<Storable>(), false) Destroy it;
  Behaviors (+0x158): sosig.brain.AddBehavior(Behaviors[i].GetAsset()) for each; brain.neutralThreatAssessment
  (+0x50) = NeutralThreatAssessment (+0x160) TryGetAsset, else this.defaultNeutralThreatAssessment (+0x28).GetAsset();
  TryGetComponent<Scannable> -> scannableDef (+0x30) = Scannable (+0xE0);
  links[0..2].rigidbody.AddTorque(Random.insideUnitSphere * 0.25f, VelocityChange);
  onSosigSpawned (+0xD8)?.Invoke(sosig); onSpawned?.Invoke(sosig); result sosig.
v200609 (Facility loot scores only marked items) added Items.SetScoreableLoot on each spawned outfit item (before
WearWearable), held item (before Grab), and inventory item (after the store or Destroy), and Rewind now recovers the
rotation as Quaternion.identity itself (the slot read is gone). Re-derived on that state machine: the three calls
added at those places, nothing else in it changed.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import relift, path

P = 'Footlong/Footlong/AIManager.cs'
if not os.path.exists(path(P)):
    print('175: Footlong not in this tree'); sys.exit(0)

NEW = '''		public async Awaitable<Sosig> SpawnSosigAsync(SosigProfile profile, Vector3 position, Quaternion rotation, Team team, bool noLoot, int seed, Action<Sosig> onSpawned)
		{
			// REPAIRED (port/REPAIRS.md #175): re-lifted from CG_SpawnSosigAsync_d__38 (MoveNext 0x4CF6164); the three item spawns' rotation is Quaternion.identity
			if (profile == null)
			{
				throw new ArgumentNullException("profile");
			}
			DeterministicRandom random = new DeterministicRandom(seed);
			if (!profile.SosigBody.TryGetAsset(out ItemDef bodyItem))
			{
				Debug.LogError(string.Format("Sosig body is unset or missing on profile '{0}'", Utils.RefId(profile)));
				return null;
			}
			Sosig sosig = (await Items.SpawnItemAsync(bodyItem, position, rotation)).GetComponent<Sosig>();
			sosig.team = team;
			sosig.stats = profile.Stats.GetAsset();
			if (!sosig.stats)
			{
				sosig.stats = SosigStatsProfile.Default;
			}
			sosig.linkStats = profile.LinkStats.GetAsset();
			if (!sosig.linkStats)
			{
				sosig.linkStats = SosigLinkStatsProfile.Default;
			}
			sosig.profile = profile;
			if (profile.Stats.TryGetAsset(out SosigStatsProfile statsProfile))
			{
				SosigBody sosigBody = sosig.body;
				sosigBody.SetMustard((!(sosigBody.hasMustard = statsProfile.HasMustard)) ? 100f : statsProfile.MustardVolume);
				float naniteGrowthAmount = statsProfile.NaniteGrowthAmount;
				sosig.body.damageRenderer.enableBlood = statsProfile.HasMustard;
				if (0f < naniteGrowthAmount && sosig.TryGetComponent<SosigNaniteGrowths>(out SosigNaniteGrowths naniteGrowths))
				{
					naniteGrowths.growthAmount = statsProfile.NaniteGrowthAmount;
				}
			}
			if (profile.Outfit.TryGetAsset(out SosigOutfitProfile outfitProfile))
			{
				List<ItemDef> outfit = outfitProfile.GetOutfit(random.Int);
				for (int i = 0; i < outfit.Count; i++)
				{
					GameObject wearable = await Items.SpawnItemAsync(outfit[i], Vector3.zero, Quaternion.identity);
					Items.SetScoreableLoot(wearable); // v200609
					sosig.body.WearWearable(wearable.GetComponent<SosigWearable>());
				}
			}
			float value = random.Value;
			float leftHandedIncidence = profile.LeftHandedIncidence;
			bool leftHanded = value < leftHandedIncidence;
			sosig.hands.dominantHandSide = ((!(value < leftHandedIncidence)) ? SosigHands.Side.Right : SosigHands.Side.Left);
			if (profile.Equipment.TryGetAsset(out ILootAsset lootAsset))
			{
				CG__c__DisplayClass38_0 equipment = default;
				equipment.equipmentList = lootAsset.GetLoot(random.Int);
				bool removeTreasure = Singleton<Facility>.I != null && Facility.Run != null && !Facility.Run.config.GetMode().keepExtractedLoot;
				for (int j = equipment.equipmentList.Count - 1; j >= 0; j--)
				{
					if (equipment.equipmentList[j] == null)
					{
						continue;
					}
					if (noLoot && !equipment.equipmentList[j].HasProperty<ItemSosigHoldableDef>())
					{
						equipment.equipmentList.RemoveAt(j);
					}
					else if (removeTreasure && equipment.equipmentList[j].TryGetProperty(out ItemLootDef lootDef) && lootDef.Treasure)
					{
						equipment.equipmentList.RemoveAt(j);
					}
				}
				for (int k = 0; k < 2; k++)
				{
					ItemSosigHoldableDef.Type type;
					if (k != 0)
					{
						if (!profile.HoldInHandLeft)
						{
							continue;
						}
						type = profile.HoldTypeLeft;
					}
					else
					{
						if (!profile.HoldInHandRight)
						{
							continue;
						}
						type = profile.HoldTypeRight;
					}
					ItemDef heldItem = CG_SpawnSosigAsync_g__TakeEquipment_38_0(type, ref equipment);
					if (!heldItem)
					{
						continue;
					}
					SosigHands.Hand hand = sosig.hands.GetHand((leftHanded != (k == 0)) ? SosigHands.Side.Right : SosigHands.Side.Left);
					GameObject holdable = await Items.SpawnItemAsync(heldItem, hand.GetDefaultHoldPos, Quaternion.identity);
					Items.SetScoreableLoot(holdable); // v200609
					hand.Grab(holdable.GetComponent<SosigHoldable>());
				}
				for (int m = 0; m < equipment.equipmentList.Count; m++)
				{
					if ((bool)equipment.equipmentList[m])
					{
						GameObject carried = await Items.SpawnItemAsync(equipment.equipmentList[m], Vector3.zero, Quaternion.identity);
						if (!sosig.body.TryStoreInInventory(carried.GetComponent<Storable>(), easeIn: false))
						{
							UnityEngine.Object.Destroy(carried);
						}
						Items.SetScoreableLoot(carried); // v200609: after the store (and after the Destroy, which takes effect later)
					}
				}
			}
			if (profile.Behaviors != null)
			{
				for (int n = 0; n < profile.Behaviors.Length; n++)
				{
					sosig.brain.AddBehavior(profile.Behaviors[n].GetAsset());
				}
			}
			sosig.brain.neutralThreatAssessment = (profile.NeutralThreatAssessment.TryGetAsset(out SosigNeutralThreatAssessmentDef threatAssessment) ? threatAssessment : defaultNeutralThreatAssessment.GetAsset());
			if (sosig.TryGetComponent<Scannable>(out Scannable scannable))
			{
				scannable.scannableDef = profile.Scannable;
			}
			for (int t = 0; t < 3; t++)
			{
				sosig.body.links[t].rigidbody.AddTorque(UnityEngine.Random.insideUnitSphere * 0.25f, ForceMode.VelocityChange);
			}
			onSosigSpawned?.Invoke(sosig);
			onSpawned?.Invoke(sosig);
			return sosig;
		}
'''
relift(P, 'private struct CG_SpawnSosigAsync_d__38 : IAsyncStateMachine',
       r'public Awaitable<Sosig> SpawnSosigAsync\(SosigProfile profile, Vector3 position, Quaternion rotation, Team team, bool noLoot, int seed, Action<Sosig> onSpawned\)',
       NEW, '175: AIManager.SpawnSosigAsync')
