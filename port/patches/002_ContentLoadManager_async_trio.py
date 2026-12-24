"""Re-lift three more ContentLoadManager async state machines (see port/REPAIRS.md #002).

UninitializeAsync  (30 gaps): BundleLoadData +40 LoadedBundle, ModuleData +32 PersistentBundle, statics block
                              +8 ExtRef/+16 ExtRefRemaps/+24 ByType/+32 AssetsByGuid/+40 BundlesByName/+48 ModulesByName.
                              load1(0xA918F11-style) once-flags are IL2CPP metadata init: dropped.
LoadBundleAsync    (19 gaps): statics +4 = ContentTracing backing field. Faithful quirk kept: an unknown dependency logs
                              and returns, leaving the CompletionSource created above it unresolved (original behavior).
LoadInternalAssetAsync (4):   only the native targets were missing (FromAsyncOperation / SetResult / SetException).
Native targets: 0x4BFC330 = Awaitable.FromAsyncOperation, 0x4BDFB20 = builder.SetResult, 0x4BDFA50 = builder.SetException.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import relift, read

F = 'Footlong.Content.System/Footlong/Content/ContentLoadManager.cs'

relift(F, 'private struct CG_UninitializeAsync_d__21 : IAsyncStateMachine',
       r'private static Awaitable UninitializeAsync\(\)', '''		// REPAIRED (port/REPAIRS.md #002): re-lifted from CG_UninitializeAsync_d__21.
		private static async Awaitable UninitializeAsync()
		{
			Debug.Log("[Content] Unloading existing content");
			foreach (KeyValuePair<string, BundleLoadData> pair in BundlesByName)
			{
				BundleLoadData bundle = pair.Value;
				if (bundle.LoadedBundle != null)
				{
					await Awaitable.FromAsyncOperation(bundle.LoadedBundle.UnloadAsync(unloadAllLoadedObjects: true));
				}
			}
			foreach (KeyValuePair<string, ModuleData> pair in ModulesByName)
			{
				await Awaitable.FromAsyncOperation(pair.Value.PersistentBundle.UnloadAsync(unloadAllLoadedObjects: true));
			}
			ReferencableAssetsByExtRef.Clear();
			ExtRefRemaps.Clear();
			foreach (KeyValuePair<Type, List<ReferencableAsset>> pair in ReferencableAssetsByType)
			{
				pair.Value.Clear();
			}
			AssetsByGuid.Clear();
			BundlesByName.Clear();
			ModulesByName.Clear();
		}
''', '002a UninitializeAsync')

relift(F, 'private struct CG_LoadBundleAsync_d__34 : IAsyncStateMachine',
       r'private static Awaitable LoadBundleAsync\(BundleLoadData data\)', '''		// REPAIRED (port/REPAIRS.md #002): re-lifted from CG_LoadBundleAsync_d__34.
		private static async Awaitable LoadBundleAsync(BundleLoadData data)
		{
			if (data.LoadedBundle != null)
			{
				return;
			}
			if (data.CompletionSource != null)
			{
				if (ContentTracing)
				{
					Debug.Log("[Content] Bundle " + data.File.FileName + " is already loading, waiting for completion.");
				}
				await data.WaitTask;
				return;
			}
			data.CompletionSource = new AwaitableCompletionSource();
			data.WaitTask = AsSystemTask(data.CompletionSource.Awaitable);
			foreach (string dependency in data.Dependencies)
			{
				if (!BundlesByName.TryGetValue(dependency, out BundleLoadData dependencyBundle))
				{
					// Original behavior: bail out without completing data.CompletionSource.
					Debug.LogError("[Content] Could not load " + data.File.FileName + ": unknown dependency " + dependency);
					return;
				}
				await LoadBundleAsync(dependencyBundle);
				IncrementBundleRefCount(dependencyBundle);
			}
			if (ContentTracing)
			{
				Debug.Log("[Content] Loading asset bundle asynchronously " + data.File.FileName);
			}
			data.AsyncOperation = AssetBundle.LoadFromFileAsync(data.File.SourceFile, 0u, data.File.Offset);
			await Awaitable.FromAsyncOperation(data.AsyncOperation);
			if (data.AsyncOperation != null)
			{
				if (ContentTracing)
				{
					Debug.Log("[Content] Asynchronous load for bundle " + data.File.FileName + " completed");
				}
				data.CompleteAsyncOperation();
			}
			else if (ContentTracing)
			{
				Debug.Log("[Content] Asynchronous load for bundle " + data.File.FileName + " was preempted");
			}
		}
''', '002b LoadBundleAsync')

relift(F, 'private struct CG_LoadInternalAssetAsync_d__36 : IAsyncStateMachine',
       r'private static Awaitable LoadInternalAssetAsync\(AssetLoadData data, InternalReference reference\)', '''		// REPAIRED (port/REPAIRS.md #002): re-lifted from CG_LoadInternalAssetAsync_d__36.
		private static async Awaitable LoadInternalAssetAsync(AssetLoadData data, InternalReference reference)
		{
			await LoadBundleAsync(data.Bundle);
			IncrementBundleRefCount(data.Bundle);
			if (data.LoadedObject != null)
			{
				return;
			}
			if (data.CompletionSource != null)
			{
				if (ContentTracing)
				{
					Debug.Log("[Content] Waiting for existing asynchronous asset load " + data.AssetName);
				}
				await data.WaitTask;
				return;
			}
			if (ContentTracing)
			{
				Debug.Log("[Content] Loading asset asynchronously " + data.AssetName);
			}
			data.CompletionSource = new AwaitableCompletionSource();
			data.WaitTask = AsSystemTask(data.CompletionSource.Awaitable);
			data.AsyncOperation = data.Bundle.LoadedBundle.LoadAssetWithSubAssetsAsync(data.AssetName);
			await Awaitable.FromAsyncOperation(data.AsyncOperation);
			if (data.AsyncOperation != null)
			{
				if (ContentTracing)
				{
					Debug.Log("[Content] Completed asynchronous asset load " + data.AssetName);
				}
				data.CompleteAsyncOperation(reference);
			}
			else if (ContentTracing)
			{
				Debug.Log("[Content] Asynchronous asset load was preempted " + data.AssetName);
			}
		}
''', '002c LoadInternalAssetAsync')

# A state machine that is gone because its name changed (v200609 renumbered d__33 / d__35 to d__34 / d__36) must not
# pass as "already applied": every re-lift has to be in the file.
_s = read(F)
for _m in ('CG_UninitializeAsync_d__21', 'CG_LoadBundleAsync_d__34', 'CG_LoadInternalAssetAsync_d__36'):
    if f'// REPAIRED (port/REPAIRS.md #002): re-lifted from {_m}.' not in _s:
        raise SystemExit(f'002: {_m} was neither re-lifted nor found (renamed in this game build?)')
