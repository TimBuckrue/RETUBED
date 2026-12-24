"""Footlong.Content.System: the hand repairs the real Unity compile asked for (see port/REPAIRS.md #025).

* FourCC: the two constructors stored only bytes[0] - the native code read the four bytes with ONE 32-bit load,
  which Rewind typed as the first byte. Real behavior: _value = little-endian uint of the four bytes (ToString writes
  them back low byte first). ToString had lost bytes 2 and 3 ("__chunk()"). This was a RUNTIME bug too: the HDOG
  manifest loader compares FourCCs to tell bundles from FMOD banks.
* readonly structs (FourCC, ContentLoadRequestAwaiter<T>): `this = new X { _f = v }` -> `_f = v`; object
  initializers on private readonly fields -> the constructor.
* PackedFile.TryGetFileEntries (HDOG manifest): magic check came back as `==` joined by `||` (accepts a file if ANY
  byte of "HDOG" matches); restored to all four + version 0. try/catch-rethrow + manual Dispose -> using.
  v200609 fixed the magic check itself and opens the file for reading, shared (FileAccess.Read, FileShare.Read): the
  rewrite opens it the same way (it opened with the mode alone, as the game did up to v200599).
* PackedFileEntry.BoundedFileStream.DisposeAsync: hand-expanded async state machine -> await _fs, await base.
* Utils.DereferenceArray: walked the array with a raw ref + 32-byte stride -> indexed loop.
* ExternalReference<T>.TryCreate: shared-generic ctor over `object` + field copy -> new ExternalReference<T>(...).
* ContentLoadManager.DereferenceExternalAsset: `(T)null` on an unconstrained T -> `value is T`.
* ContentLoadManager.GetInternalAssetAsync: ObjectHandle built with GetUninitializedObject + `..ctor` + a field-wise
  CallerInformation copy -> `new ObjectHandle<T>(reference, obj, callerInformation)`.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method, remove_type
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (wp-export)

TAG = 'REPAIRED (port/REPAIRS.md #025)'
D = 'Footlong.Content.System/Footlong/Content/'
done = 0

def edit(rel, fn):
    global done
    s = read(D + rel)
    if TAG in s: return
    t = fn(s)
    assert t != s and TAG in t, rel
    write(D + rel, t); done += 1

# ---------------------------------------------------------------- FourCC
def fourcc(s):
    s = replace_method(s, r'public FourCC\(string chars\)', '''		// REPAIRED (port/REPAIRS.md #025): the four bytes are one little-endian uint (was: bytes[0] only)
		public FourCC(string chars)
		{
			if (chars == null)
			{
				throw new ArgumentNullException("chars");
			}
			byte[] bytes = Encoding.ASCII.GetBytes(chars);
			if (bytes.Length != 4)
			{
				throw new ArgumentException("FourCC must be exactly four ASCII characters.", "chars");
			}
			_value = BitConverter.ToUInt32(bytes, 0);
		}''')
    s = replace_method(s, r'public FourCC\(byte\[\] bytes\)', '''		public FourCC(byte[] bytes)
		{
			if (bytes.Length != 4)
			{
				throw new ArgumentException("FourCC must be exactly four bytes", "bytes");
			}
			_value = BitConverter.ToUInt32(bytes, 0);
		}''')
    s = replace_method(s, r'public FourCC\(uint value\)', '''		public FourCC(uint value)
		{
			_value = value;
		}''')
    s = replace_method(s, r'public override string ToString\(\)', '''		public override string ToString()
		{
			byte[] bytes = new byte[4]
			{
				(byte)_value,
				(byte)(_value >> 8),
				(byte)(_value >> 16),
				(byte)(_value >> 24)
			};
			return Encoding.ASCII.GetString(bytes);
		}''')
    return s
edit('FourCC.cs', fourcc)

# ---------------------------------------------------------------- awaiter
edit('ContentLoadRequestAwaiter_1.cs', lambda s: replace_method(s, r'public ContentLoadRequestAwaiter\(IContentLoadRequest<T> loadRequest\)', '''		public ContentLoadRequestAwaiter(IContentLoadRequest<T> loadRequest)
		{
			_loadRequest = loadRequest; // REPAIRED (port/REPAIRS.md #025)
		}'''))
edit('AsyncExtensions.cs', lambda s: replace_method(s, r'public static ContentLoadRequestAwaiter<T> GetAwaiter<T>\(this IContentLoadRequest<T> loadRequest\)', '''		public static ContentLoadRequestAwaiter<T> GetAwaiter<T>(this IContentLoadRequest<T> loadRequest) where T : UnityEngine.Object
		{
			return new ContentLoadRequestAwaiter<T>(loadRequest); // REPAIRED (port/REPAIRS.md #025)
		}'''))

# ---------------------------------------------------------------- PackedFile
edit('PackedFile.cs', lambda s: replace_method(s, r'public static bool TryGetFileEntries\(string archiveFile, out PackedFileEntry\[\] entries\)', '''		// REPAIRED (port/REPAIRS.md #025): magic check is all of "HDOG" + version 0 (decompiled as `==` joined by `||`);
		// try/catch-rethrow + manual Dispose -> using. Manifest offsets are u32: one container < 4 GiB.
		public static bool TryGetFileEntries(string archiveFile, out PackedFileEntry[] entries)
		{
			using FileStream fileStream = new FileStream(archiveFile, FileMode.Open, FileAccess.Read, FileShare.Read);
			using BinaryReader binaryReader = new BinaryReader(fileStream);
			byte[] header = binaryReader.ReadBytes(5);
			if (header.Length < 5 || header[0] != 72 || header[1] != 68 || header[2] != 79 || header[3] != 71 || header[4] != 0)
			{
				entries = null;
				return false;
			}
			fileStream.Seek(-8L, SeekOrigin.End);
			entries = new PackedFileEntry[binaryReader.ReadUInt32()];
			uint manifestOffset = binaryReader.ReadUInt32();
			fileStream.Seek(manifestOffset, SeekOrigin.Begin);
			for (long i = 0; i < entries.Length; i++)
			{
				uint offset = binaryReader.ReadUInt32();
				uint length = binaryReader.ReadUInt32();
				string fileName = binaryReader.ReadString();
				FourCC fourCC = new FourCC(binaryReader.ReadBytes(4));
				entries[i] = new PackedFileEntry(archiveFile, fileName, fourCC, offset, length);
			}
			return true;
		}'''))

# ---------------------------------------------------------------- BoundedFileStream.DisposeAsync
def disposeasync(s):
    s = remove_type(s, 'private struct CG_DisposeAsync_d__15 : IAsyncStateMachine')
    s = replace_method(s, r'public override ValueTask DisposeAsync\(\)', '''			// REPAIRED (port/REPAIRS.md #025): async state machine re-sugared
			public override async ValueTask DisposeAsync()
			{
				await _fs.DisposeAsync();
				await base.DisposeAsync();
			}''')
    return s
edit('PackedFileEntry.cs', disposeasync)

# ---------------------------------------------------------------- Utils.DereferenceArray
edit('Utils.cs', lambda s: replace_method(s, r'public unsafe static T\[\] DereferenceArray<T>\(this ExternalReference<T>\[\] src\)', '''		public static T[] DereferenceArray<T>(this ExternalReference<T>[] src) where T : class, IReferencableAsset
		{
			// REPAIRED (port/REPAIRS.md #025): raw ref walk with a 32-byte stride -> indexed loop
			T[] array = new T[src.Length];
			for (long i = 0; i < src.Length; i++)
			{
				array[i] = src[i].GetAsset();
			}
			return array;
		}'''))

# ---------------------------------------------------------------- ExternalReference<T>.TryCreate
edit('ExternalReference_1.cs', lambda s: replace_method(s, r'public static bool TryCreate\(string refId, out ExternalReference<T> extRef\)', '''		public static bool TryCreate(string refId, out ExternalReference<T> extRef)
		{
			// REPAIRED (port/REPAIRS.md #025): shared-generic ctor over object + field copy -> ExternalReference<T>
			string objectPath = null;
			string moduleName = null;
			bool flag = ReferenceUtils.TryParseRef(refId, out moduleName, out objectPath);
			extRef = flag ? new ExternalReference<T>(refId, moduleName, objectPath, null) : default;
			return flag;
		}'''))

# ---------------------------------------------------------------- ContentLoadManager
def clm(s):
    old = _anchor('A1:935:4:0:146:92fbf11c763179fd:f42ece6945c00dd287bce30b:f42ece6945c00dd287bce30b')  # anchor: 4 line(s) of ContentLoadManager.cs, CG_UninitializeAsync_d__21.DereferenceExternalAsset
    assert s.count(_resolve(s, old)) == 1, 'DereferenceExternalAsset anchor'
    s = s.replace(_resolve(s, old), '''					if (value is T asset) // REPAIRED (port/REPAIRS.md #025): (T)null on an unconstrained T
					{
						return asset;
					}''')
    s = replace_method(s, r'internal static IContentLoadRequest<T> GetInternalAssetAsync<T>\(InternalReference reference, CallerInformation callerInformation\)', '''		// REPAIRED (port/REPAIRS.md #025): GetUninitializedObject + `..ctor` + field-wise CallerInformation copy
		// -> plain constructors (the caller information is passed through unchanged)
		internal static IContentLoadRequest<T> GetInternalAssetAsync<T>(InternalReference reference, CallerInformation callerInformation) where T : UnityEngine.Object
		{
			AssetLoadData value = null;
			if (reference == null || string.IsNullOrEmpty(reference.AssetGuid))
			{
				return new DummyContentLoadRequest<T>(new ObjectHandle<T>(reference, null, callerInformation));
			}
			if (ContentTracing)
			{
				TraceLog("[Content] GetInternalAssetAsync " + reference.AssetGuid);
			}
			ThrowIfNotInitialized();
			if (!AssetsByGuid.TryGetValue(reference.AssetGuid, out value))
			{
				Debug.LogError("[Content] The requested asset '" + reference.AssetGuid + "' was not found.");
				return new DummyContentLoadRequest<T>(null);
			}
			if (!(value.LoadedObject != null))
			{
				return new PackedContentLoadRequest<T>(value, reference, callerInformation);
			}
			T val = CheckAndReferenceInternalAsset<T>(value);
			return new DummyContentLoadRequest<T>(new ObjectHandle<T>(reference, val, callerInformation));
		}''')
    return s
edit('ContentLoadManager.cs', clm)
print(f'025: {done} files repaired')
