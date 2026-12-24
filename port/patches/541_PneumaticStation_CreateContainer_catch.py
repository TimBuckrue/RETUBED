"""PneumaticStation.CreateContainer re-lifted with its catch clause (the extraction tube's container). RUNTIME
(exception path). Recovered code, no PORT change.

The pneumatic station (the Facility's extraction tube) spawns its container through CreateContainer (awaited by
SpawnContainer, ContainerArrive and the three AddLoot overloads). Rewind noted "exception handling not reconstructed:
try inside a catch clause" and wrote the state machine without any try (dropcalls/hits.tsv row of 0x509E964).

<CreateContainer>d__31.MoveNext (0x509E964..0x509EFFC), state machine +0x18 this, +0x20 asyncOperation, +0x28 awaiter;
PneumaticStation +0x20 containerPrefab, +0x28 defaultContainerGridSizes, +0x31 useExtractCapacityChart, +0x38
extractCapacityFlag, +0x58 extractCapacityChart, +0x68 containerMover, +0xB0 Container; PneumaticContainer +0x20
storageMode; ExtractCapacityChart +0x18 Levels; Entry +0x10 Grids. LSDA (lsda.py 0x509E964): every call site from
InstantiateAsync (0x509EA58) to the end of the body (0x509ECEC), the await included, lands in the clause at 0x509EE7C:
  try {
    op = Object.InstantiateAsync(containerPrefab, new InstantiateParameters { originalImmutable = true }) (x2 =
      0x10000000000, 0x509EA50); await op; Container = op.Result[0].GetComponent<PneumaticContainer>();
    Container.transform.parent = containerMover; Container.transform.SetLocalPositionAndRotation(zero, identity);
    if (Container.storageMode == Grid) { if (useExtractCapacityChart) { flag TryGetAsset else throw
      UnassignedReferenceException("Extract capacity flag is not set on prefab or is invalid."); chart == null -> throw
      UnassignedReferenceException("Extract capacity chart is not set on prefab."); i = FlagManager.GetFlagValue(flag)
      clamped to [0, Levels.Length - 1] (0x509EC98..0x509ECAC); Container.SetGrids(Levels[i].Grids) } else
      Container.SetGrids(defaultContainerGridSizes) }
  } catch (Exception ex) {   // class slot 0xA3C37C8 = System.Exception
    Debug.LogError("Error while spawning pneumatic container. See next error for details.", this) (0x509EEF8);
    Debug.LogError(ex, this) (0x509EF08);
  }
  then the method completes normally (0x509EF10 -> SetResult 0x509ED00).
Effect in the port before this patch: an exception in the spawn (e.g. the capacity flag or chart missing) escaped
CreateContainer into its caller, which faulted: ContainerArrive never played the arrival, AddLoot never added the
loot. The Quest build logs the two errors and goes on (the container, if it was instantiated, keeps its default grids).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, remove_type, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (wp-export)

N = 541
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/PneumaticStation.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Footlong not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
# v200609 renumbered the state machine (d__31 -> d__32; its code is unchanged)
DECL = 'private struct CG_CreateContainer_d__32 : IAsyncStateMachine'
if s.count(DECL) != 1:
    raise SystemExit(f'{N}: state machine x{s.count(DECL)}')
if s.count('[AsyncStateMachine(typeof(CG_CreateContainer_d__32))]') != 1:
    raise SystemExit(f'{N}: kick-off attribute not found exactly once')
if s.count(_resolve(s, _anchor('A1:11:1:0:32:129a33132741f0f2:129a33132741f0f211cf0969:129a33132741f0f211cf0969'))) != 1:  # anchor: 1 line(s) of GraphicsSetter.cs, ?
    raise SystemExit(f'{N}: expected the Debug alias')

NEW = f'''		private async Awaitable CreateContainer()
		{{
			{TAG}: re-lifted from <CreateContainer>d__31.MoveNext (0x509E964); the catch from its LSDA
			try
			{{
				InstantiateParameters parameters = default;
				parameters.parent = null;
				parameters.scene = default;
				parameters.worldSpace = false;
				parameters.originalImmutable = true;
				AsyncInstantiateOperation<GameObject> asyncOperation = UnityEngine.Object.InstantiateAsync(containerPrefab, parameters);
				await asyncOperation;
				Container = asyncOperation.Result[0].GetComponent<PneumaticContainer>();
				Container.transform.parent = containerMover;
				Container.transform.SetLocalPositionAndRotation(Vector3.zero, Quaternion.identity);
				PneumaticContainer container = Container;
				if (container.storageMode == PneumaticContainer.StorageMode.Grid)
				{{
					if (useExtractCapacityChart)
					{{
						if (!extractCapacityFlag.TryGetAsset(out FacilityFlagDef asset))
						{{
							throw new UnassignedReferenceException("Extract capacity flag is not set on prefab or is invalid.");
						}}
						if (extractCapacityChart == null)
						{{
							throw new UnassignedReferenceException("Extract capacity chart is not set on prefab.");
						}}
						int flagValue = FlagManager.GetFlagValue(asset);
						ExtractCapacityChart.Entry[] levels = extractCapacityChart.Levels;
						int last = levels.Length - 1;
						Container.SetGrids(levels[(flagValue >= 0) ? ((flagValue >= last) ? last : flagValue) : 0].Grids);
					}}
					else
					{{
						container.SetGrids(defaultContainerGridSizes);
					}}
				}}
			}}
			catch (Exception ex)
			{{
				Debug.LogError("Error while spawning pneumatic container. See next error for details.", this);
				Debug.LogError(ex, this);
			}}
		}}
'''
s = remove_type(s, DECL)
try:
    s = replace_method(s, r'private Awaitable CreateContainer\(\)', NEW)
except KeyError as e:
    raise SystemExit(f'{N}: kick-off: {e}')
if 'CG_CreateContainer_d__32' in s:
    raise SystemExit(f'{N}: state machine still referenced')
write(P, s)
print(f'{N}: PneumaticStation.CreateContainer re-lifted (a failed spawn logs two errors and completes, as on Quest)')
