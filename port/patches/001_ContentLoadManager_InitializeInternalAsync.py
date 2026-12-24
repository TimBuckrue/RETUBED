"""Re-lift ContentLoadManager.InitializeInternalAsync from its IL2CPP async state machine back to an async method.

Removes 224 __Rewind gap sites. Evidence used (see port/REPAIRS.md, entry 001):
  * state-machine field order -> offsets (+24 contentPath, +32 allowedModules, +40 foundModules, +64/+72 files/index,
    +80 entries, +88 manifest, +96 fs, +120 gzs, +144 reader, +192 enumerator, +216 module, +224/+232 load requests)
  * ModuleData (+16 Namespace, +24 Manifest, +32 PersistentBundle, +40 Files),
    PackedFileManifest (+16 ModuleNamespace, +24 FileIndex:int, +32 AssetToBundleMap, +40 BundleDependencyMap, +48 RefIdRemaps)
  * class statics block (+8 ReferencableAssetsByExtRef ... +24 ReferencableAssetsByType ... +48 ModulesByName)
  * await kinds from awaiter fields: BackgroundThreadAwaitable, TaskAwaiter<string> (ReadToEndAsync),
    ValueTaskAwaiter x2 (await using fs / gzs), MainThreadAwaitable, Awaitable.Awaiter x2 (bundle + LoadAllAssetsAsync)
  * unresolved literal at 0xA627A68 = "[Content] Failed to read packed file entries from " (only unused [Content] literal
    of that shape in global-metadata.dat)
  * RefIdRemaps: Rewind merged locals; ExtRefRemaps is consumed as fullRef -> fullRef (see GetReferencableAsset), so the
    raw key/value strings are what is stored.
Idempotent: refuses to run if the state machine is already gone.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import SRC  # honors PORT_SRC
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
P = os.path.join(SRC, 'Footlong.Content.System', 'Footlong', 'Content', 'ContentLoadManager.cs')
s = open(P, encoding='utf-8').read()

start_marker = _anchor('A1:764:4:0:125:d8f2a76bdd5f6c7c:71c9d97fb06dd73bc055afc4:9ea3926d4b51545034f62634')  # anchor: 4 line(s) of ContentLoadManager.cs, CG_Initialize_d__20.SetStateMachine
end_marker = _anchor('A1:1707:4:0:120:d8f2a76bdd5f6c7c:747c5301336baf7f6f46c96e:747c5301336baf7f6f46c96e')  # anchor: the header of the next state machine (CG_LoadBundleAsync_d__34 since v200609, which added AbandonLoadRequest and renumbered the later ones)
if _resolve(s, start_marker) not in s:
    sys.exit('already applied (state machine not found)')
a = s.index(_resolve(s, start_marker)); b = s.index(_resolve(s, end_marker))
s = s[:a] + s[b:]

old_kickoff = _anchor('A1:2596:12:0:536:8cf303994961a6e9:be18fe759011d6cf46695a90:be18fe759011d6cf46695a90')  # anchor: 12 line(s) of ContentLoadManager.cs, CG_UninitializeAsync_d__21.UninitializeAsync
new_method = '''		// REPAIRED (port/REPAIRS.md #001): re-lifted from the IL2CPP state machine CG_InitializeInternalAsync_d__22.
		private static async Awaitable InitializeInternalAsync(string contentPath, string[] allowedModules)
		{
			await Awaitable.BackgroundThreadAsync();
			if (File.Exists(Path.Combine(contentPath, "do_content_trace")))
			{
				ContentTracing = true;
				Debug.Log("[Content] Content tracing is enabled!");
			}
			string[] files = Directory.GetFiles(contentPath, "*.hdog");
			Debug.Log("[Content] Dir: " + contentPath + "; files: " + string.Join(", ", files.Select(Path.GetFileName)));
			Debug.Log("[Content] Starting pre-pass");
			Dictionary<string, ModuleData> foundModules = new Dictionary<string, ModuleData>();
			foreach (string file in files)
			{
				if (!PackedFile.TryGetFileEntries(file, out PackedFileEntry[] entries))
				{
					Debug.LogError("[Content] Failed to read packed file entries from " + file);
					continue;
				}
				PackedFileEntry infoEntry = entries.FirstOrDefault((PackedFileEntry e) => e.FileType == FourCC.FileTypeInfo);
				if (infoEntry == null)
				{
					Debug.LogError("[Content] Packed file " + file + " has no manifest file entry?");
					continue;
				}
				Debug.Log("[Content] Reading manifest from " + file);
				PackedFileManifest manifest;
				await using (Stream fs = infoEntry.GetStream())
				{
					await using (GZipStream gzs = new GZipStream(fs, CompressionMode.Decompress))
					{
						using (StreamReader reader = new StreamReader(gzs))
						{
							manifest = Newtonsoft.Json.JsonConvert.DeserializeObject<PackedFileManifest>(await reader.ReadToEndAsync());
						}
					}
				}
				if (!foundModules.TryGetValue(manifest.ModuleNamespace, out ModuleData module))
				{
					module = new ModuleData(manifest.ModuleNamespace);
					foundModules.Add(manifest.ModuleNamespace, module);
				}
				if (manifest.FileIndex == 0)
				{
					module.Manifest = manifest;
				}
				// entries[0] is the info/manifest entry; the native loop starts at index 1.
				for (int i = 1; i < entries.Length; i++)
				{
					module.Files.Add(entries[i]);
				}
			}
			await Awaitable.MainThreadAsync();
			Debug.Log("[Content] Finished pre-pass");
			foreach (ModuleData module in foundModules.Values)
			{
				if (module.Namespace.StartsWith("footlong") && !allowedModules.Contains(module.Namespace))
				{
					Debug.Log("[Content] Skipping module " + module.Namespace + " because it is not allowed.");
					continue;
				}
				ModulesByName.Add(module.Namespace, module);
				Debug.Log("[Content] Loading content from module " + module.Namespace);
				PackedFileEntry persistentEntry = module.Files.FirstOrDefault((PackedFileEntry f) => f.FileType == FourCC.FileTypeAssetBundlePersistent);
				if (persistentEntry == null)
				{
					Debug.LogError("[Content] Module " + module.Namespace + " has no persistent bundle entry?");
					continue;
				}
				AssetBundleCreateRequest persistentBundleLoadReq = AssetBundle.LoadFromFileAsync(persistentEntry.SourceFile, 0u, persistentEntry.Offset);
				await Awaitable.FromAsyncOperation(persistentBundleLoadReq);
				module.PersistentBundle = persistentBundleLoadReq.assetBundle;
				AssetBundleRequest refAssetsLoadReq = module.PersistentBundle.LoadAllAssetsAsync<ReferencableAsset>();
				await Awaitable.FromAsyncOperation(refAssetsLoadReq);
				int externalCount = 0;
				foreach (ReferencableAsset asset in refAssetsLoadReq.allAssets.Cast<ReferencableAsset>())
				{
					if (asset.RefId.ModuleName != module.Namespace)
					{
						Debug.LogError(string.Format("[Content] {0} does not match module's namespace ({1}). Skipping.", asset.RefId, module.Namespace));
						continue;
					}
					Type type = asset.GetType();
					if (!ReferencableAssetsByType.TryGetValue(type, out List<ReferencableAsset> byType))
					{
						byType = new List<ReferencableAsset>();
						ReferencableAssetsByType.Add(type, byType);
					}
					ReferencableAssetsByExtRef.Add(asset.RefId.RefId, asset);
					byType.Add(asset);
					externalCount++;
				}
				foreach (PackedFileEntry f in module.Files.Where((PackedFileEntry e) => e.FileType == FourCC.FileTypeAssetBundleReferenced))
				{
					BundleLoadData bundleLoadData = new BundleLoadData
					{
						File = f
					};
					BundlesByName.Add(f.FileName, bundleLoadData);
					if (module.Manifest.BundleDependencyMap.TryGetValue(f.FileName, out List<string> dependencies))
					{
						bundleLoadData.Dependencies = dependencies;
					}
				}
				int internalCount = 0;
				foreach (KeyValuePair<string, string> pair in module.Manifest.AssetToBundleMap)
				{
					string assetName = pair.Key;
					string bundleName = pair.Value;
					if (BundlesByName.TryGetValue(bundleName, out BundleLoadData bundle))
					{
						if (!AssetsByGuid.TryAdd(assetName, new AssetLoadData
						{
							Bundle = bundle,
							AssetName = assetName
						}))
						{
							Debug.LogError("[Content] Two modules have an asset with the same name? What? '" + assetName);
						}
						else
						{
							internalCount++;
						}
					}
					else
					{
						Debug.LogError("[Content] Asset " + assetName + " in module " + module.Namespace + " is in bundle " + bundleName + ", but that bundle doesn't exist?");
					}
				}
				int remapCount = 0;
				foreach (KeyValuePair<string, string> pair in module.Manifest.RefIdRemaps)
				{
					string fromRef = pair.Key;
					string toRef = pair.Value;
					if (!ReferenceUtils.TryParseRef(fromRef, out string fromModule, out string _))
					{
						Debug.LogError("[Content] Module '" + module.Namespace + "' tried to remap from an invalid RefID '" + fromRef + "'.");
					}
					else if (fromModule != module.Namespace)
					{
						Debug.LogError("[Content] Module '" + module.Namespace + "' tried to remap a RefID that doesn't belong to it '" + fromRef + "'.");
					}
					else if (!ReferenceUtils.TryParseRef(toRef, out string _, out string _))
					{
						Debug.LogError("[Content] Module '" + module.Namespace + "' tried to remap to an invalid RefID '" + toRef + "'.");
					}
					else if (!ExtRefRemaps.TryAdd(fromRef, toRef))
					{
						Debug.LogError("[Content] Module '" + module.Namespace + "' contains more than one remap for RefID '" + fromRef + "'.");
					}
					else
					{
						remapCount++;
					}
				}
				Debug.Log(string.Format("[Content] Registered {0} external, {1} internal, and {2} remapped assets from {3}", externalCount, internalCount, remapCount, module.Namespace));
			}
			Debug.Log("[Content] Finished registering assets from modules.");
		}
'''
if _resolve(s, old_kickoff) not in s:
    sys.exit('kickoff stub not found; file changed?')
s = s.replace(_resolve(s, old_kickoff), new_method)
open(P, 'w', encoding='utf-8').write(s)
print('applied 001')
