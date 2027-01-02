"""Use RETUBED's Meta account for the game's online services on Windows.

The launcher owns the Meta sign-in and the one-time entitlement check.  This
patch keeps the game a normal Windows/PC build: it only replaces the
``OnlineServices`` backend on the PC branch.  The adapter reads the launcher's
DPAPI-protected profile token, obtains a fresh Meta app token and nonce, and
speaks the brainCloud dispatcher protocol used by the Quest build.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from _lib import _block_end, path, read, write


N = 890
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/OnlineServices.cs'
HELPER = 'Footlong/Footlong/RetubedOnlineServices.cs'

if not os.path.exists(path(P)):
    print(f'{N}: OnlineServices not in this tree - nothing to do')
    raise SystemExit(0)
s = read(P)
if TAG in s or 'RetubedOnlineServices.Start();' in s:
    print(f'{N}: already applied')
    raise SystemExit(0)


def method_block(source, signature):
    """Return the start/end of one C# method body, including its signature."""
    start = source.find(signature)
    if start < 0 and 'public static' in signature:
        start = source.find(signature.replace('public static', 'public unsafe static'))
    if start < 0:
        raise SystemExit(f'{N}: missing method: {signature}')
    brace = source.find('{', start)
    if brace < 0:
        raise SystemExit(f'{N}: missing method body: {signature}')
    return start, _block_end(source, brace)


def replace_method(source, signature, replacement):
    start, end = method_block(source, signature)
    return source[:start] + replacement + source[end:]


old_pc = '''\t\tprotected override void OnAwake()
\t\t{
\t\t\tif (!Application.isMobilePlatform)
\t\t\t{
\t\t\t\t// PORT (port/REPAIRS.md #077): no brainCloud client / account provider on PC yet
\t\t\t\t_state = AuthState.Offline;
\t\t\t\tDebug.Log("[OnlineServices] PC: offline (no brainCloud client).");
\t\t\t\treturn;
\t\t\t}
'''
new_pc = '''\t\tprotected override void OnAwake()
\t\t{
\t\t\tif (!Application.isMobilePlatform)
\t\t\t{
\t\t\t\t// PORT (port/REPAIRS.md #890): the PC online-services adapter reads
\t\t\t\t// RETUBED_DATA only. It does not change Unity's platform identity.
\t\t\t\t_state = AuthState.Authenticating;
\t\t\t\tRetubedOnlineServices.Start();
\t\t\t\treturn;
\t\t\t}
'''
if s.count(old_pc) != 1:
    raise SystemExit(f'{N}: PC OnAwake block x{s.count(old_pc)} (expected 1)')
s = s.replace(old_pc, new_pc)

start_signature = '\t\tprivate void Start()'
start, end = method_block(s, start_signature)
s = s[:start] + '''\t\tprivate void Start()
\t\t{
\t\t\tif (Application.isMobilePlatform)
\t\t\t{
\t\t\t\tBeginAuth();
\t\t\t}
\t\t}
''' + s[end:]

event_anchor = '''\t\tprivate void OnApplicationQuit()
\t\t{
\t\t\t_bcw?.LogoutOnApplicationQuit(forgetUser: false); // PORT (#077): null when offline
\t\t}
'''
event_insert = event_anchor + '''
\t\tinternal static void RetubedAuthSucceeded(string profileId, string displayName)
\t\t{
\t\t\tif (!RetubedOnlineServices.IsEnabled)
\t\t\t{
\t\t\t\tRetubedAuthDisabled();
\t\t\t\treturn;
\t\t\t}
\t\t\tif (Guid.TryParse(profileId, out Guid userId))
\t\t\t{
\t\t\t\tUserId = userId;
\t\t\t}
\t\t\tUserDisplayName = string.IsNullOrEmpty(displayName) ? "Player" : displayName;
\t\t\tUserProfileData = new UserProfileData { Platform = OnlinePlatform.Meta };
\t\t\t_state = AuthState.Authenticated;
\t\t\t_loggedInEvents?.Invoke();
\t\t}

\t\tinternal static void RetubedAuthFailed()
\t\t{
\t\t\t_state = AuthState.AuthenticationFailed;
\t\t}
'''
if s.count(event_anchor) != 1:
    raise SystemExit(f'{N}: quit anchor x{s.count(event_anchor)} (expected 1)')
s = s.replace(event_anchor, event_insert)

s = replace_method(s, '\t\tpublic static void SendLeaderboardScore(string leaderboardId, long score, Action onComplete)', '''\t\tpublic static void SendLeaderboardScore(string leaderboardId, long score, Action onComplete)
\t\t{
\t\t\tif (!Application.isMobilePlatform)
\t\t\t{
\t\t\t\tRetubedOnlineServices.SendLeaderboardScore(leaderboardId, score, onComplete);
\t\t\t\treturn;
\t\t\t}
\t\t\tif (_bcw == null)
\t\t\t{
\t\t\t\tDebug.Log("[OnlineServices] Offline: score for leaderboard " + leaderboardId + " not sent.");
\t\t\t\treturn;
\t\t\t}
\t\t\tBrainCloudSocialLeaderboard leaderboardService = _bcw.LeaderboardService;
\t\t\tSuccessCallback success = (string _, object _) =>
\t\t\t{
\t\t\t\tDebug.Log("[OnlineServices] Posted score to leaderboard!");
\t\t\t\tonComplete?.Invoke();
\t\t\t};
\t\t\tFailureCallback failure = (int status, int code, string error, object _) =>
\t\t\t{
\t\t\t\tobject arg = status;
\t\t\t\tDebug.LogError($"[OnlineServices] Failed to send leaderboard score: PostScoreToLeaderboard returned an error (Status={arg}, Code={code}, Error={error})");
\t\t\t};
\t\t\tleaderboardService.PostScoreToLeaderboard(leaderboardId, score, null, success, failure);
\t\t}
''')

s = replace_method(s, '\t\tpublic static void SendDynamicLeaderboardScore(BraincloudLeaderboardConfig config, string leaderboardId, long score, Action onComplete)', '''\t\tpublic static void SendDynamicLeaderboardScore(BraincloudLeaderboardConfig config, string leaderboardId, long score, Action onComplete)
\t\t{
\t\t\tif (!Application.isMobilePlatform)
\t\t\t{
\t\t\t\tRetubedOnlineServices.SendDynamicLeaderboardScore(config, leaderboardId, score, onComplete);
\t\t\t\treturn;
\t\t\t}
\t\t\tif (_bcw == null)
\t\t\t{
\t\t\t\tDebug.Log("[OnlineServices] Offline: score (dynamic) for leaderboard " + leaderboardId + " not sent.");
\t\t\t\treturn;
\t\t\t}
\t\t\tBrainCloudSocialLeaderboard leaderboardService = _bcw.LeaderboardService;
\t\t\tstring configJson = config.ToString();
\t\t\tSuccessCallback success = (string _, object _) =>
\t\t\t{
\t\t\t\tDebug.Log("[OnlineServices] Posted score to dynamic leaderboard!");
\t\t\t\tonComplete?.Invoke();
\t\t\t};
\t\t\tFailureCallback failure = (int status, int code, string error, object _) =>
\t\t\t{
\t\t\t\tobject arg = status;
\t\t\t\tDebug.LogError($"[OnlineServices] Failed to send leaderboard score: PostScoreToDynamicLeaderboardUsingConfig returned an error (Status={arg}, Code={code}, Error={error})");
\t\t\t};
\t\t\tleaderboardService.PostScoreToDynamicLeaderboardUsingConfig(leaderboardId, score, null, configJson, success, failure);
\t\t}
''')

s = replace_method(s, '\t\tpublic static Awaitable<LeaderboardScores> GetLeaderboardScores(string leaderboardId, BrainCloudSocialLeaderboard.SortOrder sortOrder, int count)', '''\t\tpublic static Awaitable<LeaderboardScores> GetLeaderboardScores(string leaderboardId, BrainCloudSocialLeaderboard.SortOrder sortOrder, int count)
\t\t{
\t\t\tif (!Application.isMobilePlatform)
\t\t\t{
\t\t\t\treturn RetubedOnlineServices.GetLeaderboardScores(leaderboardId, sortOrder, count);
\t\t\t}
\t\t\tCG_GetLeaderboardScores_d__32 stateMachine = default;
\t\t\tstateMachine.CG__t__builder = Awaitable.AwaitableAsyncMethodBuilder<LeaderboardScores>.Create();
\t\t\tstateMachine.leaderboardId = leaderboardId;
\t\t\tstateMachine.sortOrder = sortOrder;
\t\t\tstateMachine.count = count;
\t\t\tstateMachine.CG__1__state = -1;
\t\t\tstateMachine.CG__t__builder.Start(ref stateMachine);
\t\t\treturn stateMachine.CG__t__builder.Task;
\t\t}
''')

s = replace_method(s, '\t\tpublic static Awaitable<CloudScriptResult> RunCloudScript(string scriptName, string scriptArgs)', '''\t\tpublic static Awaitable<CloudScriptResult> RunCloudScript(string scriptName, string scriptArgs)
\t\t{
\t\t\tif (!Application.isMobilePlatform)
\t\t\t{
\t\t\t\treturn RetubedOnlineServices.RunCloudScript(scriptName, scriptArgs);
\t\t\t}
\t\t\tCG_RunCloudScript_d__36 stateMachine = default;
\t\t\tstateMachine.CG__t__builder = Awaitable.AwaitableAsyncMethodBuilder<CloudScriptResult>.Create();
\t\t\tstateMachine.scriptName = scriptName;
\t\t\tstateMachine.scriptArgs = scriptArgs;
\t\t\tstateMachine.CG__1__state = -1;
\t\t\tstateMachine.CG__t__builder.Start(ref stateMachine);
\t\t\treturn stateMachine.CG__t__builder.Task;
\t\t}
''')

# Use the actual player platform for routing this one service. This does not
# alter Unity's platform identity or any other game systems.
s = s.replace('if (!Application.isMobilePlatform)', 'if (Application.platform != RuntimePlatform.Android)')
s = s.replace('if (Application.isMobilePlatform)', 'if (Application.platform == RuntimePlatform.Android)')

# Use the game's own BrainCloudWrapper on PC too. Venture/the Quest build uses
# AuthenticateOculus; the wrapper owns the exact dispatcher packet, signature,
# and session state required by the score/script services.
s = replace_method(s, '\t\tprotected override void OnAwake()', '''\t\tprotected override void OnAwake()
\t\t{
\t\t\tif (Application.platform != RuntimePlatform.Android)
\t\t\t{
\t\t\t\tif (RetubedOnlineServices.IsEnabled)
\t\t\t\t{
\t\t\t\t\tif (_state != AuthState.Authenticated) _state = AuthState.Authenticating;
\t\t\t\t\tRetubedOnlineServices.Start();
\t\t\t\t}
\t\t\t\telse RetubedAuthDisabled();
\t\t\t\treturn;
\t\t\t}
\t\t\tif (_bcw == null)
\t\t\t{
\t\t\t\tGameObject gameObject = new GameObject("BrainCloudWrapper");
\t\t\t\tUnityEngine.Object.DontDestroyOnLoad(gameObject);
\t\t\t\t_state = AuthState.NotInitialized;
\t\t\t\t_bcw = gameObject.AddComponent<BrainCloudWrapper>();
\t\t\t\tDebug.Log("[OnlineServices] Initializing in environment: Production.");
\t\t\t\t_bcw.Init("https://api.braincloudservers.com/dispatcherv2", "958684d4-a03e-405a-84ab-518e8c774dc7", "15821", Application.version);
\t\t\t}
\t\t}
''')
s = replace_method(s, '\t\tprivate void Start()', '''\t\tprivate void Start()
\t\t{
\t\t\tif (Application.platform != RuntimePlatform.Android)
\t\t\t{
\t\t\t\tif (RetubedOnlineServices.IsEnabled) RetubedOnlineServices.Start();
\t\t\t\telse RetubedAuthDisabled();
\t\t\t\treturn;
\t\t\t}
\t\t\tBeginAuth();
\t\t}
''')
if 'internal static void RetubedAuthDisabled()' not in s:
    _auth_anchor = '''\t\tinternal static void RetubedAuthFailed()
\t\t{
\t\t\t_state = AuthState.AuthenticationFailed;
\t\t}
'''
    _auth_addition = _auth_anchor + '''
\t\tinternal static void RetubedAuthEnabled()
\t\t{
\t\t\tif (!RetubedOnlineServices.IsEnabled)
\t\t\t{
\t\t\t\tRetubedAuthDisabled();
\t\t\t\treturn;
\t\t\t}
\t\t\t_state = AuthState.NotInitialized;
\t\t\tBeginAuth();
\t\t}

\t\tinternal static void RetubedAuthDisabled()
\t\t{
\t\t\tUserId = Guid.Empty;
\t\t\tUserDisplayName = "";
\t\t\tUserProfileData = null;
\t\t\t_state = AuthState.Offline;
\t\t}
'''
    if s.count(_auth_anchor) != 1:
        raise SystemExit(f'{N}: auth callback anchor x{s.count(_auth_anchor)} (expected 1)')
    s = s.replace(_auth_anchor, _auth_addition)

# PCVRPlatform is still the normal PC platform; only its online provider is
# redirected to the Meta-token bridge.
pc_path = 'Footlong/Footlong/Platforms/PCVRPlatform.cs'
pc = read(pc_path)
if 'using Footlong;' not in pc:
    pc = pc.replace('using BrainCloud;', 'using BrainCloud;\nusing Footlong;')
pc_old = 'return false;   // offline: no account backend on PC (yet)'
if pc.count(pc_old) == 1:
    pc = pc.replace(pc_old, 'return RetubedOnlineServices.TryBeginAuthenticate(wrapper, successCallback, failureCallback);')
    write(pc_path, pc)
write(P, s)

helper = r'''// RETUBED online-services adapter (port/REPAIRS.md #890).
// It is deliberately separate from the game's platform layer. The only
// process input it consumes is RETUBED_DATA and the only game APIs it exposes
// are the existing OnlineServices calls.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Net.Http;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using BrainCloud;
using BrainCloud.Plugin;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using UnityEngine;

namespace Footlong
{
	internal static class RetubedOnlineServices
	{
		private const string MetaGraph = "https://graph.oculus.com";
		private const string MetaAppId = "26291709480509388";
		private const string BrainCloudAppId = "15821";
		private const string BrainCloudSecret = "958684d4-a03e-405a-84ab-518e8c774dc7";
		private const string BrainCloudUrl = "https://api.braincloudservers.com/dispatcherv2";
		private static readonly byte[] Entropy = Encoding.UTF8.GetBytes("RETUBED.MetaSession.v1");
		private static readonly HttpClient Http = new HttpClient { Timeout = TimeSpan.FromSeconds(30) };
		private static readonly object Gate = new object();
		private static SynchronizationContext UnityContext;
		private static Task AuthTask;
		private static string SessionId;
		private static int PacketId;
		private static bool? RuntimeEnabled;

		internal static bool TryBeginAuthenticate(BrainCloudWrapper wrapper, SuccessCallback successCallback, FailureCallback failureCallback)
		{
			if (!IsEnabled) return false;
			_ = AuthenticateWithMetaAsync(wrapper, successCallback, failureCallback);
			return true;
		}

		private static async Task AuthenticateWithMetaAsync(BrainCloudWrapper wrapper, SuccessCallback successCallback, FailureCallback failureCallback)
		{
			try
			{
				JObject session = ReadSession();
				string profileToken = Required(session, "profileToken");
				string accountId = Required(session, "accountId");
				JObject app = await MetaPost("/authenticate_application", new Dictionary<string, string>
				{
					{ "app_id", MetaAppId }, { "access_token", profileToken },
				});
				string appToken = Required(app, "access_token");
				JObject me = await MetaGet("/me", new Dictionary<string, string>
				{
					{ "access_token", profileToken }, { "fields", "id,alias,display_name" },
				});
				if (Required(me, "id") != accountId) throw new InvalidOperationException("Meta returned a different account.");
				JObject nonce = await MetaPost("/user_nonce_generate", new Dictionary<string, string>
				{
					{ "access_token", appToken }, { "user_id", accountId },
				});
				string userNonce = Required(nonce, "nonce");
				RunOnUnity(() => wrapper.AuthenticateOculus(accountId, userNonce, true, successCallback, failureCallback));
			}
			catch (Exception error)
			{
				RunOnUnity(() =>
				{
					failureCallback?.Invoke(0, 0, error.Message, null);
					Debug.LogError("[OnlineServices] RETUBED Meta authentication failed: " + error.Message);
				});
			}
		}

		[StructLayout(LayoutKind.Sequential)]
		private struct DataBlob
		{
			public int Size;
			public IntPtr Data;
		}

		[DllImport("crypt32.dll", SetLastError = true)]
		private static extern bool CryptUnprotectData(ref DataBlob input, IntPtr description, ref DataBlob entropy,
			IntPtr reserved, IntPtr prompt, uint flags, ref DataBlob output);

		[DllImport("kernel32.dll")]
		private static extern IntPtr LocalFree(IntPtr memory);

		public static void Start()
		{
			lock (Gate)
			{
				if (AuthTask != null)
				{
					return;
				}
				UnityContext = SynchronizationContext.Current;
				AuthTask = AuthenticateAsync();
			}
		}

		private static async Task AuthenticateAsync()
		{
			try
			{
				JObject session = ReadSession();
				string profileToken = Required(session, "profileToken");
				string accountId = Required(session, "accountId");
				JObject app = await MetaPost("/authenticate_application", new Dictionary<string, string>
				{
					{ "app_id", MetaAppId }, { "access_token", profileToken },
				});
				string appToken = Required(app, "access_token");
				JObject me = await MetaGet("/me", new Dictionary<string, string>
				{
					{ "access_token", appToken }, { "fields", "id,alias,display_name" },
				});
				// The profile token's id is scoped to RETUBED's sign-in helper app.
				// brainCloud/Oculus needs the id scoped to the H3VR2 application
				// represented by appToken.
				string oculusUserId = Required(me, "id");
				JObject nonce = await MetaPost("/user_nonce_generate", new Dictionary<string, string>
				{
					{ "access_token", appToken }, { "user_id", oculusUserId },
				});
				string userNonce = Required(nonce, "nonce");

				JObject auth = await BrainCloud("authenticationV2", "AUTHENTICATE", new JObject
				{
					["externalId"] = oculusUserId,
					["authenticationToken"] = userNonce,
					["authenticationType"] = "Oculus",
					["forceCreate"] = true,
					["compressResponses"] = false,
					["profileId"] = "",
					["anonymousId"] = "",
					["gameId"] = BrainCloudAppId,
					["releasePlatform"] = "OCULUS",
					["gameVersion"] = Application.version,
					["clientLibVersion"] = "6.1.0",
					["clientLib"] = "csharp",
					["countryCode"] = CurrentCountry(),
					["languageCode"] = CultureInfo.CurrentUICulture.TwoLetterISOLanguageName,
					["timeZoneOffset"] = TimeZoneInfo.Local.GetUtcOffset(DateTime.Now).TotalHours,
				});
				SessionId = (string)auth["sessionId"] ?? (string)auth["response"]?["sessionId"];
				string profileId = (string)auth["profileId"] ?? (string)auth["response"]?["profileId"];
				if (string.IsNullOrEmpty(SessionId) || string.IsNullOrEmpty(profileId) || !Guid.TryParse(profileId, out _))
				{
					throw new InvalidOperationException("brainCloud did not return a valid session.");
				}
				RunOnUnity(() => OnlineServices.RetubedAuthSucceeded(profileId,
					(string)me["alias"] ?? (string)me["display_name"] ?? "Player"));
			}
			catch (Exception error)
			{
				RunOnUnity(() =>
				{
					OnlineServices.RetubedAuthFailed();
					Debug.LogError("[OnlineServices] RETUBED Meta authentication failed: " + error.Message);
				});
			}
		}

		private static string DataDirectory()
		{
			string value = Environment.GetEnvironmentVariable("RETUBED_DATA");
			if (string.IsNullOrEmpty(value))
			{
				throw new InvalidOperationException("RETUBED_DATA was not provided.");
			}
			return value;
		}

		private static JObject ReadSession()
		{
			string file = Path.Combine(DataDirectory(), "meta", "session.dpapi");
			byte[] encrypted = File.ReadAllBytes(file);
			byte[] plain = Unprotect(encrypted);
			return JObject.Parse(Encoding.UTF8.GetString(plain));
		}

		private static byte[] Unprotect(byte[] encrypted)
		{
			IntPtr inputMemory = Marshal.AllocHGlobal(encrypted.Length);
			IntPtr entropyMemory = Marshal.AllocHGlobal(Entropy.Length);
			try
			{
				Marshal.Copy(encrypted, 0, inputMemory, encrypted.Length);
				Marshal.Copy(Entropy, 0, entropyMemory, Entropy.Length);
				DataBlob input = new DataBlob { Size = encrypted.Length, Data = inputMemory };
				DataBlob entropy = new DataBlob { Size = Entropy.Length, Data = entropyMemory };
				DataBlob output = new DataBlob();
				if (!CryptUnprotectData(ref input, IntPtr.Zero, ref entropy, IntPtr.Zero, IntPtr.Zero, 1, ref output))
				{
					throw new InvalidOperationException("Windows could not unlock the Meta session.");
				}
				try
				{
					byte[] plain = new byte[output.Size];
					Marshal.Copy(output.Data, plain, 0, plain.Length);
					return plain;
				}
				finally
				{
					LocalFree(output.Data);
				}
			}
			finally
			{
				Marshal.FreeHGlobal(inputMemory);
				Marshal.FreeHGlobal(entropyMemory);
			}
		}

		private static string Required(JObject value, string name)
		{
			string text = (string)value[name];
			if (string.IsNullOrEmpty(text))
			{
				throw new InvalidOperationException("Meta returned an incomplete account response.");
			}
			return text;
		}

		private static string CurrentCountry()
		{
			try { return RegionInfo.CurrentRegion.TwoLetterISORegionName; }
			catch (Exception) { return "US"; }
		}

		private static async Task<JObject> MetaPost(string endpoint, IDictionary<string, string> fields)
		{
			using (var content = new FormUrlEncodedContent(fields))
			using (HttpResponseMessage response = await Http.PostAsync(MetaGraph + endpoint, content))
			{
				return await ReadObject(response);
			}
		}

		private static async Task<JObject> MetaGet(string endpoint, IDictionary<string, string> fields)
		{
			List<string> query = new List<string>();
			foreach (KeyValuePair<string, string> field in fields)
			{
				query.Add(Uri.EscapeDataString(field.Key) + "=" + Uri.EscapeDataString(field.Value));
			}
			using (HttpResponseMessage response = await Http.GetAsync(MetaGraph + endpoint + "?" + string.Join("&", query.ToArray())))
			{
				return await ReadObject(response);
			}
		}

		private static async Task<JObject> ReadObject(HttpResponseMessage response)
		{
			string text = await response.Content.ReadAsStringAsync();
			if (!response.IsSuccessStatusCode)
			{
				throw new InvalidOperationException("Meta request failed (HTTP " + (int)response.StatusCode + ").");
			}
			JObject value = JObject.Parse(text);
			if (value["error"] != null)
			{
				throw new InvalidOperationException("Meta rejected the request.");
			}
			return value;
		}

		private static async Task<JObject> BrainCloud(string service, string operation, JObject data)
		{
			int packet = Interlocked.Increment(ref PacketId) - 1;
			JObject message = new JObject { ["service"] = service, ["operation"] = operation, ["data"] = data };
			JObject packetObject = new JObject
			{
				["packetId"] = packet,
				["sessionId"] = SessionId ?? "",
				["gameId"] = BrainCloudAppId,
				["messages"] = new JArray(message),
			};
			string body = packetObject.ToString(Formatting.None);
			using (var request = new HttpRequestMessage(HttpMethod.Post, BrainCloudUrl))
			{
				request.Content = new StringContent(body, Encoding.UTF8, "application/json");
				request.Headers.Add("X-SIG", Sign(body));
				request.Headers.Add("X-APPID", BrainCloudAppId);
				using (HttpResponseMessage response = await Http.SendAsync(request))
				{
					string text = await response.Content.ReadAsStringAsync();
					if (!response.IsSuccessStatusCode)
					{
						throw new InvalidOperationException("brainCloud request failed (HTTP " + (int)response.StatusCode + ").");
					}
					JObject root = JObject.Parse(text);
					JObject result = root["responses"]?[0] as JObject;
					if (result == null || (int?)result["status"] != 200)
					{
						throw new InvalidOperationException("brainCloud rejected the request: " + text);
					}
					return result["data"] as JObject ?? new JObject();
				}
			}
		}

		private static string Sign(string body)
		{
			using (MD5 md5 = MD5.Create())
			{
				byte[] bytes = Encoding.UTF8.GetBytes(body + BrainCloudSecret);
				byte[] hash = md5.ComputeHash(bytes);
				StringBuilder result = new StringBuilder(hash.Length * 2);
				foreach (byte value in hash) result.Append(value.ToString("X2"));
				return result.ToString();
			}
		}

		private static async Task EnsureAuthenticated()
		{
			Start();
			await AuthTask;
			if (string.IsNullOrEmpty(SessionId))
			{
				throw new InvalidOperationException("Meta authentication is not available.");
			}
		}

		public static void SendLeaderboardScore(string leaderboardId, long score, Action onComplete)
		{
			_ = SendScoreAsync(leaderboardId, score, null, onComplete);
		}

		public static void SendDynamicLeaderboardScore(BraincloudLeaderboardConfig config, string leaderboardId, long score, Action onComplete)
		{
			_ = SendScoreAsync(leaderboardId, score, config == null ? null : JObject.Parse(config.ToString()), onComplete);
		}

		private static async Task SendScoreAsync(string leaderboardId, long score, JObject config, Action onComplete)
		{
			try
			{
				await EnsureAuthenticated();
				JObject data = new JObject { ["leaderboardId"] = leaderboardId, ["score"] = score };
				if (config == null)
				{
					await BrainCloud("leaderboard", "POST_SCORE", data);
				}
				else
				{
					data["configJson"] = config;
					await BrainCloud("leaderboard", "POST_SCORE_DYNAMIC_USING_CONFIG", data);
				}
				RunOnUnity(() => onComplete?.Invoke());
			}
			catch (Exception error)
			{
				RunOnUnity(() => Debug.LogError("[OnlineServices] RETUBED score submission failed: " + error.Message));
			}
		}

		public static Awaitable<LeaderboardScores> GetLeaderboardScores(string leaderboardId,
			BrainCloudSocialLeaderboard.SortOrder sortOrder, int count)
		{
			AwaitableCompletionSource<LeaderboardScores> source = new AwaitableCompletionSource<LeaderboardScores>();
			_ = GetScoresAsync(source, leaderboardId, sortOrder, count);
			return source.Awaitable;
		}

		private static async Task GetScoresAsync(AwaitableCompletionSource<LeaderboardScores> source, string leaderboardId,
			BrainCloudSocialLeaderboard.SortOrder sortOrder, int count)
		{
			try
			{
				await EnsureAuthenticated();
				JObject scriptData = new JObject
				{
					["leaderboardId"] = leaderboardId,
					["sortOrder"] = sortOrder.ToString(),
					["count"] = count,
				};
				JObject payload = await BrainCloud("script", "RUN", new JObject
				{
					["scriptName"] = "GetLeaderboardScores", ["scriptData"] = scriptData,
				});
				JObject result = payload["response"] as JObject;
				if (result == null) throw new InvalidOperationException("brainCloud returned no leaderboard data.");
				source.SetResult(new LeaderboardScores
				{
					GlobalTopScores = ParseEntries(result["scoresGlobalTop"] as JArray, false, count),
					GlobalRelativeScores = ParseEntries(result["scoresGlobalRelative"] as JArray, false, count),
					FriendsScores = ParseEntries(result["scoresFriends"] as JArray, true, count),
				});
			}
			catch (Exception error)
			{
				RunOnUnity(() => Debug.LogError("[OnlineServices] RETUBED leaderboard request failed: " + error.Message));
				source.SetResult(new LeaderboardScores());
			}
		}

		private static LeaderboardEntry[] ParseEntries(JArray array, bool social, int count)
		{
			if (array == null) return Array.Empty<LeaderboardEntry>();
			List<LeaderboardEntry> entries = new List<LeaderboardEntry>();
			for (int i = 0; i < array.Count && entries.Count < count; i++)
			{
				JObject row = array[i] as JObject;
				if (row == null || row["score"] == null) continue;
				if (!Guid.TryParse((string)row["playerId"], out Guid userId)) continue;
				long updated = (long?)row["updatedAt"] ?? 0;
				entries.Add(new LeaderboardEntry
				{
					UserId = userId,
					UserName = (string)row[social ? "playerName" : "name"] ?? "Player",
					UserAvatarUrl = (string)row["pictureUrl"] ?? "",
					UserProfileData = row["summaryFriendData"]?.ToObject<UserProfileData>() ?? new UserProfileData(),
					Score = (long?)row["score"] ?? 0,
					Rank = (int?)row["rank"] ?? entries.Count + 1,
					SubmissionTime = DateTimeOffset.FromUnixTimeMilliseconds(updated),
				});
			}
			return entries.ToArray();
		}

		public static Awaitable<OnlineServices.CloudScriptResult> RunCloudScript(string scriptName, string scriptArgs)
		{
			AwaitableCompletionSource<OnlineServices.CloudScriptResult> source =
				new AwaitableCompletionSource<OnlineServices.CloudScriptResult>();
			_ = RunScriptAsync(source, scriptName, scriptArgs);
			return source.Awaitable;
		}

		private static async Task RunScriptAsync(AwaitableCompletionSource<OnlineServices.CloudScriptResult> source,
			string scriptName, string scriptArgs)
		{
			try
			{
				await EnsureAuthenticated();
				JToken args = string.IsNullOrWhiteSpace(scriptArgs) ? new JObject() : JToken.Parse(scriptArgs);
				JObject payload = await BrainCloud("script", "RUN", new JObject
				{
					["scriptName"] = scriptName, ["scriptData"] = args,
				});
				source.SetResult(new OnlineServices.CloudScriptResult
				{
					response = new JObject
					{
						["data"] = payload, ["status"] = 200,
					}.ToObject<OnlineServices.CloudScriptResult.Response>(), success = true,
				});
			}
			catch (Exception error)
			{
				RunOnUnity(() => Debug.LogError("[OnlineServices] RETUBED cloud script failed: " + error.Message));
				source.SetResult(new OnlineServices.CloudScriptResult { success = false, error = error.Message });
			}
		}

		private static void RunOnUnity(Action action)
		{
			if (UnityContext == null || SynchronizationContext.Current == UnityContext) action();
			else UnityContext.Post(_ => action(), null);
		}
	}
}
'''
write(HELPER, helper)
print(f'{N}: RETUBED Meta session drives PC online services without changing Unity platform identity')
