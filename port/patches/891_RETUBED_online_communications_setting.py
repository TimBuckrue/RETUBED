"""Add the shared online-communications switch to the in-game settings menu."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from _lib import path, read, write


N = 891
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
ONLINE_KEY = 'retubedOnlineCommunications'
SETTINGS = 'Footlong/Footlong/Settings.cs'
TOGGLE = 'MenuToggleInput.cs'
SERVICES = 'Footlong/Footlong/OnlineServices.cs'
HELPER = 'Footlong/Footlong/RetubedOnlineServices.cs'

if not os.path.exists(path(HELPER)) or not os.path.exists(path(SETTINGS)):
    print(f'{N}: #890 output or Settings.cs missing - nothing to do')
    raise SystemExit(0)


def once(source, old, new, label):
    old = old.replace('\n+', '\n')
    new = new.replace('\n+', '\n')
    if source.count(old) != 1:
        raise SystemExit(f'{N}: {label} x{source.count(old)} (expected 1)')
    return source.replace(old, new)


# Add one ordinary Bool setting category after the game's own categories. This
# makes it visible through the existing SettingsMenuController/toggle prefab,
# and Settings.SaveSettings persists it with the active game profile.
s = read(SETTINGS)
if ONLINE_KEY not in s:
    anchor = '''\t\t\t\tsettingsCatogories.Add(settingsCategory);\n\t\t\t}\n\t\t\tOnSettingsChanged?.Invoke();'''
    addition = '''\t\t\t\tsettingsCatogories.Add(settingsCategory);\n\t\t\t}\n+\t\t\tSettingsSO.SettingsCategory retubedCategory = new SettingsSO.SettingsCategory();\n+\t\t\tretubedCategory.name = "RETUBED";\n+\t\t\tretubedCategory.key = "retubed";\n+\t\t\tretubedCategory.description = "RETUBED online services";\n+\t\t\tretubedCategory.settings = new List<SettingsSO.Setting>();\n+\t\t\tSettingsSO.Setting retubedOnline = new SettingsSO.Setting();\n+\t\t\tretubedOnline.key = "retubedOnlineCommunications";\n+\t\t\tretubedOnline.name = "Enable online communications";\n+\t\t\tretubedOnline.description = "Allow daily runs, leaderboard scores, and online services to contact their servers.";\n+\t\t\tretubedOnline.categoryKey = retubedCategory.key;\n+\t\t\tretubedOnline.settingType = SettingsSO.Setting.SettingType.Bool;\n+\t\t\tretubedOnline.boolValue = RetubedOnlineServices.IsEnabled;\n+\t\t\tretubedCategory.settings.Add(retubedOnline);\n+\t\t\tsettingsCatogories.Add(retubedCategory);\n+\t\t\tOnSettingsChanged?.Invoke();'''
    addition = addition.replace('retubedCategory.description = "RETUBED online services";',
                                'retubedCategory.description = "RETUBED online services";\n+\t\t\tretubedCategory.isDeveloperOnly = false;')
    s = once(s, anchor, addition, 'Settings.ResetSettings anchor')
    s = s.replace(TAG, TAG) if TAG in s else s.replace('\t\t\tOnSettingsChanged?.Invoke();', '\t\t\tOnSettingsChanged?.Invoke();\n\t\t\t' + TAG, 1)
    load_anchor = '''\t\t\tOnSettingsChanged?.Invoke();\n\t\t}\n\n\t\t// REPAIRED (port/REPAIRS.md #015): int/long unbox paths were merged by the recovery.'''
    load_addition = load_anchor.replace(
        '\t\t\tOnSettingsChanged?.Invoke();',
        '\t\t\tif (settings.ContainsKey(RetubedOnlineServices.SettingKey))\n+\t\t\t{\n+\t\t\t\t// The launcher and the game use one shared switch. A saved game\n+\t\t\t\t// profile must not resurrect an older value on startup.\n+\t\t\t\tbool retubedEnabled = RetubedOnlineServices.IsEnabled;\n+\t\t\t\tsettings[RetubedOnlineServices.SettingKey].boolValue = retubedEnabled;\n+\t\t\t\tRetubedOnlineServices.ApplyEnabled(retubedEnabled);\n+\t\t\t}\n+\t\t\tOnSettingsChanged?.Invoke();')
    s = once(s, load_anchor, load_addition, 'Settings.LoadSettings shared online value')
    write(SETTINGS, s.replace('\n+', '\n'))

# Keep Settings.LoadSettings from reapplying the online state every frame while
# SettingsMenuController refreshes its tabs.
s = s.replace(
    '''\t\t\t\tbool retubedEnabled = RetubedOnlineServices.IsEnabled;
\t\t\t\tsettings[RetubedOnlineServices.SettingKey].boolValue = retubedEnabled;
\t\t\t\tRetubedOnlineServices.ApplyEnabled(retubedEnabled);''',
    '''\t\t\t\tbool retubedEnabled = RetubedOnlineServices.IsEnabled;
\t\t\t\tbool changed = settings[RetubedOnlineServices.SettingKey].boolValue != retubedEnabled;
\t\t\t\tsettings[RetubedOnlineServices.SettingKey].boolValue = retubedEnabled;
\t\t\t\tif (changed) RetubedOnlineServices.ApplyEnabled(retubedEnabled);''')
write(SETTINGS, s.replace('\n+', '\n'))

# The runtime UI must reflect the persisted value before the user touches it.
tpath = path(os.path.join('Footlong', TOGGLE))
t = read(os.path.join('Footlong', TOGGLE))
if TAG not in t:
    t = once(t, '''\t\tthis.settingsKey = settingsKey;\n\t}''', '''\t\tthis.settingsKey = settingsKey;\n\t\tif (Singleton<Settings>.I.settings.ContainsKey(settingsKey) && toggle != null)\n+\t\t{\n+\t\t\tbool value = Singleton<Settings>.I.settings[settingsKey].boolValue;\n+\t\t\tif (settingsKey == RetubedOnlineServices.SettingKey) value = RetubedOnlineServices.IsEnabled;\n+\t\t\ttoggle.isOn = value;\n+\t\t}\n+\t}''', 'MenuToggleInput.Setup')
    t = once(t, '''\t\t\tSingleton<Settings>.I.settings[settingsKey].boolValue = arg0;\n\t\t\treturn;''', '''\t\t\tSingleton<Settings>.I.settings[settingsKey].boolValue = arg0;\n+\t\t\tif (settingsKey == RetubedOnlineServices.SettingKey) RetubedOnlineServices.SetEnabled(arg0);\n+\t\t\treturn;''', 'MenuToggleInput.OnValueChanged')
    t = t.replace('public class MenuToggleInput : MonoBehaviour\n{', 'public class MenuToggleInput : MonoBehaviour\n{\n\t' + TAG, 1)
    t = t.replace('\t\t\ttoggle.isOn = value;', '\t\t\ttoggle.SetIsOnWithoutNotify(value);')
    t = t.replace('\t\t\tSingleton<Settings>.I.settings[settingsKey].boolValue = arg0;\n\t\t\tif (settingsKey == RetubedOnlineServices.SettingKey)',
                  '\t\t\tSingleton<Settings>.I.settings[settingsKey].boolValue = arg0;\n\t\t\tSingleton<Settings>.I.SaveSettings();\n\t\t\tif (settingsKey == RetubedOnlineServices.SettingKey)')
    t = t.replace('\t\tthis.settingsKey = settingsKey;\n\t\tif (Singleton<Settings>.I.settings.ContainsKey(settingsKey) && toggle != null)',
                  '\t\tthis.settingsKey = settingsKey;\n\t\tif (toggle != null)\n\t\t{\n\t\t\ttoggle.onValueChanged.RemoveListener(OnValueChanged);\n\t\t\ttoggle.onValueChanged.AddListener(OnValueChanged);\n\t\t}\n\t\tif (Singleton<Settings>.I.settings.ContainsKey(settingsKey) && toggle != null)')
    t = t.replace('\t\t\tif (settingsKey == RetubedOnlineServices.SettingKey) RetubedOnlineServices.SetEnabled(arg0);\n\t\t\treturn;',
                  '\t\t\tif (settingsKey == RetubedOnlineServices.SettingKey) RetubedOnlineServices.SetEnabled(arg0);\n\t\t\tSingleton<Settings>.I.SaveSettings();\n\t\t\treturn;')
    t = t.replace('\t\t\tSingleton<Settings>.I.settings[settingsKey].boolValue = arg0;\n\t\t\tSingleton<Settings>.I.SaveSettings();\n\t\t\tif (settingsKey == RetubedOnlineServices.SettingKey) RetubedOnlineServices.SetEnabled(arg0);\n\t\t\tSingleton<Settings>.I.SaveSettings();',
                  '\t\t\tSingleton<Settings>.I.settings[settingsKey].boolValue = arg0;\n\t\t\tif (settingsKey == RetubedOnlineServices.SettingKey) RetubedOnlineServices.SetEnabled(arg0);\n\t\t\tSingleton<Settings>.I.SaveSettings();')
    write(os.path.join('Footlong', TOGGLE), t.replace('\n+', '\n'))

# Let the OnlineServices class enter a real Offline state when the setting is
# switched off; this avoids the game's AuthenticationFailed side effects.
o = read(SERVICES)
if 'RetubedAuthDisabled' not in o:
    anchor = '''\t\tinternal static void RetubedAuthFailed()\n+\t\t{\n+\t\t\t_state = AuthState.AuthenticationFailed;\n+\t\t}\n+'''
    addition = anchor + '''\n\t\tinternal static void RetubedAuthDisabled()\n+\t\t{\n+\t\t\tUserId = Guid.Empty;\n+\t\t\tUserDisplayName = "";\n+\t\t\tUserProfileData = null;\n+\t\t\t_state = AuthState.Offline;\n+\t\t}\n+'''
    addition = addition.replace('\\t\\tinternal static void RetubedAuthDisabled()', '\\t\\tinternal static void RetubedAuthEnabled()\\n+\\t\\t{\\n+\\t\\t\\t_state = AuthState.NotInitialized;\\n+\\t\\t\\tBeginAuth();\\n+\\t\\t}\\n+\\n+\\t\\tinternal static void RetubedAuthDisabled()')
    o = once(o, anchor, addition, 'OnlineServices auth callbacks')
    o = o.replace(TAG, TAG) if TAG in o else o.replace('\t\tinternal static void RetubedAuthDisabled()', '\t\t' + TAG + '\n\t\tinternal static void RetubedAuthDisabled()', 1)
    write(SERVICES, o.replace('\n+', '\n'))

# The adapter reads the launcher file before Settings exists, then follows the
# live setting once the in-game menu has initialized.
h = read(HELPER)
if 'SettingKey' not in h:
    h = once(h, '\t\tprivate const string MetaGraph = "https://graph.oculus.com";',
             '\t\tprivate const string MetaGraph = "https://graph.oculus.com";\n\t\tinternal const string SettingKey = "retubedOnlineCommunications";',
             'RetubedOnlineServices constants')
    h = once(h, '''\t\tprivate static string DataDirectory()\n\t\t{\n\t\t\tstring value = Environment.GetEnvironmentVariable("RETUBED_DATA");\n\t\t\tif (string.IsNullOrEmpty(value))\n\t\t\t{\n\t\t\t\tthrow new InvalidOperationException("RETUBED_DATA was not provided.");\n\t\t\t}\n\t\t\treturn value;\n\t\t}\n''', '''\t\tprivate static string DataDirectory()\n\t\t{\n\t\t\tstring value = Environment.GetEnvironmentVariable("RETUBED_DATA");\n\t\t\tif (string.IsNullOrEmpty(value))\n\t\t\t{\n\t\t\t\tthrow new InvalidOperationException("RETUBED_DATA was not provided.");\n\t\t\t}\n\t\t\treturn value;\n\t\t}\n\n\t\tprivate static bool FileEnabled()\n\t\t{\n\t\t\ttry\n\t\t\t{\n\t\t\t\tstring file = Path.Combine(DataDirectory(), "meta", "online.json");\n\t\t\t\tif (!File.Exists(file)) return true;\n\t\t\t\tJObject value = JObject.Parse(File.ReadAllText(file));\n\t\t\t\treturn (bool?)value["enabled"] != false;\n\t\t\t}\n\t\t\tcatch (Exception) { return true; }\n\t\t}\n\n\t\tpublic static bool IsEnabled\n\t\t{\n\t\t\tget\n\t\t\t{\n\t\t\t\ttry\n\t\t\t\t{\n\t\t\t\t\tif (Settings.I != null && Settings.I.settings != null && Settings.I.settings.ContainsKey(SettingKey))\n\t\t\t\t\t\treturn Settings.I.settings[SettingKey].boolValue;\n\t\t\t\t}\n\t\t\t\tcatch (Exception) { }\n\t\t\t\treturn FileEnabled();\n\t\t\t}\n\t\t}\n\n\t\tpublic static void SetEnabled(bool enabled)\n\t\t{\n\t\t\ttry\n\t\t\t{\n\t\t\t\tstring root = Path.Combine(DataDirectory(), "meta");\n\t\t\t\tDirectory.CreateDirectory(root);\n\t\t\t\tstring file = Path.Combine(root, "online.json");\n\t\t\t\tstring temporary = file + ".tmp";\n\t\t\t\tFile.WriteAllText(temporary, new JObject { ["version"] = 1, ["enabled"] = enabled }.ToString(Formatting.None));\n\t\t\t\tFile.Replace(temporary, file, null);\n\t\t\t}\n\t\t\tcatch (Exception error) { Debug.LogWarning("[OnlineServices] Could not save online setting: " + error.Message); }\n\t\t\tlock (Gate)\n\t\t\t{\n\t\t\t\tAuthTask = null;\n\t\t\t\tSessionId = null;\n\t\t\t}\n\t\t\tif (enabled) Start();\n\t\t\telse OnlineServices.RetubedAuthDisabled();\n\t\t}\n''', 'DataDirectory block')
    h = once(h, '''\t\tpublic static void Start()\n''', '''\t\t[RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]\n+\t\tprivate static void Bootstrap()\n+\t\t{\n+\t\t\t// PCVR has no Android OnlineServices component to kick this off.\n+\t\t\t// Start the RETUBED adapter explicitly after the first scene loads.\n+\t\t\tif (Application.platform != RuntimePlatform.Android && IsEnabled)\n+\t\t\t{\n+\t\t\t\tDebug.Log(\"[OnlineServices] RETUBED PC bootstrap starting.\");\n+\t\t\t\tStart();\n+\t\t\t}\n+\t\t}\n+\n+\t\tpublic static void Start()\n''', 'PCVR bootstrap')
    h = once(h, '''\t\tpublic static void Start()\n\t\t{\n\t\t\tlock (Gate)''', '''\t\tpublic static void Start()\n\t\t{\n\t\t\tDebug.Log(\"[OnlineServices] RETUBED authentication start requested (enabled=\" + IsEnabled + \").\");\n\t\t\tif (!IsEnabled)\n\t\t\t{\n\t\t\t\tOnlineServices.RetubedAuthDisabled();\n\t\t\t\treturn;\n\t\t\t}\n\t\t\tlock (Gate)''', 'Start guard')
    h = once(h, '''\t\tprivate static async Task AuthenticateAsync()\n\t\t{\n\t\t\ttry\n\t\t\t{\n''', '''\t\tprivate static async Task AuthenticateAsync()\n\t\t{\n\t\t\ttry\n\t\t\t{\n+\t\t\t\tDebug.Log(\"[OnlineServices] RETUBED Meta/brainCloud authentication in progress.\");\n''', 'authentication start log')
    h = once(h, '''\t\t\t\tRunOnUnity(() => OnlineServices.RetubedAuthSucceeded(profileId,\n''', '''\t\t\t\tif (!IsEnabled)\n\t\t\t\t{\n\t\t\t\t\tOnlineServices.RetubedAuthDisabled();\n\t\t\t\t\treturn;\n\t\t\t\t}\n+\t\t\t\tRunOnUnity(() => OnlineServices.RetubedAuthSucceeded(profileId,\n''', 'authentication completion guard')
    if 'private static async Task EnsureAuthenticated()' in h:
        h = once(h, '''\t\tprivate static async Task EnsureAuthenticated()\n\t\t{\n\t\t\tStart();''', '''\t\tprivate static async Task EnsureAuthenticated()\n\t\t{\n\t\t\tif (!IsEnabled) throw new InvalidOperationException("Online communications are disabled.");\n\t\t\tStart();''', 'EnsureAuthenticated guard')
    elif 'private static Task EnsureAuthenticated()' in h:
        h = once(h, '''\t\tprivate static Task EnsureAuthenticated()\n\t\t{\n\t\t\tStart();''', '''\t\tprivate static Task EnsureAuthenticated()\n\t\t{\n\t\t\tif (!IsEnabled) throw new InvalidOperationException("Online communications are disabled.");\n\t\t\tStart();''', 'EnsureAuthenticated guard')
    else:
        raise SystemExit(f'{N}: EnsureAuthenticated method missing')
    h = once(h, '''\t\tprivate static async Task SendScoreAsync(string leaderboardId, long score, JObject config, Action onComplete)\n\t\t{\n\t\t\ttry''', '''\t\tprivate static async Task SendScoreAsync(string leaderboardId, long score, JObject config, Action onComplete)\n\t\t{\n\t\t\tif (!IsEnabled) return;\n\t\t\ttry''', 'score guard')
    h = once(h, '''\t\tprivate static async Task GetScoresAsync(AwaitableCompletionSource<LeaderboardScores> source, string leaderboardId,\n\t\t\tBrainCloudSocialLeaderboard.SortOrder sortOrder, int count)\n\t\t{\n\t\t\ttry''', '''\t\tprivate static async Task GetScoresAsync(AwaitableCompletionSource<LeaderboardScores> source, string leaderboardId,\n\t\t\tBrainCloudSocialLeaderboard.SortOrder sortOrder, int count)\n\t\t{\n\t\t\tif (!IsEnabled)\n\t\t\t{\n\t\t\t\tsource.SetResult(new LeaderboardScores());\n\t\t\t\treturn;\n\t\t\t}\n\t\t\ttry''', 'leaderboard guard')
    h = once(h, '''\t\tprivate static async Task RunScriptAsync(AwaitableCompletionSource<OnlineServices.CloudScriptResult> source,\n\t\t\tstring scriptName, string scriptArgs)\n\t\t{\n\t\t\ttry''', '''\t\tprivate static async Task RunScriptAsync(AwaitableCompletionSource<OnlineServices.CloudScriptResult> source,\n\t\t\tstring scriptName, string scriptArgs)\n\t\t{\n\t\t\tif (!IsEnabled)\n\t\t\t{\n\t\t\t\tsource.SetResult(new OnlineServices.CloudScriptResult { success = false, error = "Online communications are disabled." });\n\t\t\t\treturn;\n\t\t\t}\n\t\t\ttry''', 'cloud-script guard')
    h = h.replace(TAG, TAG) if TAG in h else h.replace('\tinternal static class RetubedOnlineServices', '\tinternal static class RetubedOnlineServices\n\t{\n\t\t' + TAG, 1).replace('\n\t{\n\t\t' + TAG + '\n\t{', '\n\t{\n\t\t' + TAG, 1)
    h = h.replace('if (enabled) Start();', 'if (enabled) ApplyEnabled(enabled);')
    h = h.replace('\t\t\tif (enabled) ApplyEnabled(enabled);\n\t\t\telse OnlineServices.RetubedAuthDisabled();',
                  '\t\t\tApplyEnabled(enabled);')
    apply_anchor = '''\t\tprivate static JObject ReadSession()'''
    apply_method = '''\t\tinternal static void ApplyEnabled(bool enabled)
\t\t{
\t\t\tDebug.Log("[OnlineServices] RETUBED online communications now " + (enabled ? "ENABLED" : "DISABLED") + ".");
\t\t\tlock (Gate)
\t\t\t{
\t\t\t\tif (!enabled)
\t\t\t\t{
\t\t\t\t\tAuthTask = null;
\t\t\t\t\tSessionId = null;
\t\t\t\t}
\t\t\t}
\t\t\tif (!enabled)
\t\t\t{
\t\t\t\tOnlineServices.RetubedAuthDisabled();
\t\t\t\treturn;
\t\t\t}
\t\t\tif (OnlineServices.State == OnlineServices.AuthState.Offline || OnlineServices.State == OnlineServices.AuthState.AuthenticationFailed)
\t\t\t\tOnlineServices.RetubedAuthEnabled();
\t\t\telse
\t\t\t\tStart();
\t\t}

'''
    if 'internal static void ApplyEnabled(bool enabled)' not in h:
        h = once(h, apply_anchor, apply_method + apply_anchor, 'live online setting application')
    h = h.replace('File.Replace(temporary, file, null);', 'if (File.Exists(file)) File.Replace(temporary, file, null);\n\t\t\t\telse File.Move(temporary, file);')
    # Unity's synchronization context can leave HttpClient continuations
    # pending while the game is loading scenes. Keep transport continuations
    # on the worker pool; only the final OnlineServices state update returns
    # through RunOnUnity.
    h = h.replace('await Http.PostAsync(MetaGraph + endpoint, content)',
                  'await Http.PostAsync(MetaGraph + endpoint, content).ConfigureAwait(false)')
    h = h.replace('await Http.GetAsync(MetaGraph + endpoint + "?" + string.Join("&", query.ToArray()))',
                  'await Http.GetAsync(MetaGraph + endpoint + "?" + string.Join("&", query.ToArray())).ConfigureAwait(false)')
    h = h.replace('await Http.SendAsync(request)',
                  'await Http.SendAsync(request).ConfigureAwait(false)')
    h = h.replace('await response.Content.ReadAsStringAsync()',
                  'await response.Content.ReadAsStringAsync().ConfigureAwait(false)')
    h = h.replace('JObject session = ReadSession();',
                  'JObject session = ReadSession();\n\t\t\t\tDebug.Log("[OnlineServices] RETUBED session loaded.");')
    h = h.replace('string appToken = Required(app, "access_token");',
                  'string appToken = Required(app, "access_token");\n\t\t\t\tDebug.Log("[OnlineServices] RETUBED Meta application authorized.");')
    h = h.replace('string oculusUserId = Required(me, "id");',
                  'string oculusUserId = Required(me, "id");\n\t\t\t\tDebug.Log("[OnlineServices] RETUBED Meta identity loaded.");')
    h = h.replace('string userNonce = Required(nonce, "nonce");',
                  'string userNonce = Required(nonce, "nonce");\n\t\t\t\tDebug.Log("[OnlineServices] RETUBED Meta nonce loaded.");')
    h = h.replace('if (string.IsNullOrEmpty(SessionId) || string.IsNullOrEmpty(profileId) || !Guid.TryParse(profileId, out _))',
                  'Debug.Log("[OnlineServices] RETUBED brainCloud response received.");\n\t\t\t\tif (string.IsNullOrEmpty(SessionId) || string.IsNullOrEmpty(profileId) || !Guid.TryParse(profileId, out _))')
    h = h.replace('RunOnUnity(() => OnlineServices.RetubedAuthSucceeded(profileId,\n\t\t\t\t\t(string)me["alias"] ?? (string)me["display_name"] ?? "Player"));',
                  '// This completion changes the game auth state directly; PCVR startup may not have a Unity synchronization context.\n\t\t\t\tOnlineServices.RetubedAuthSucceeded(profileId,\n\t\t\t\t\t(string)me["alias"] ?? (string)me["display_name"] ?? "Player");\n\t\t\t\tDebug.Log("[OnlineServices] RETUBED authentication completed; online services are ready.");')
    write(HELPER, h.replace('\n+', '\n'))

print(f'{N}: added the RETUBED online-communications setting to the in-game menu and adapter')

# ConfiguR uses InputData callbacks, not MenuToggleInput.
configur_path = 'Footlong/Footlong/VendOS/ConfiguR/ConfiguR.cs'
c = read(configur_path)
if 'RetubedOnlineServices.SetEnabled(flag)' not in c:
    c = once(c, 'setting2.boolValue = flag;',
             'setting2.boolValue = flag;\n\t\t\t\t\t\t\t\t\t\tif (setting.Key == RetubedOnlineServices.SettingKey) RetubedOnlineServices.SetEnabled(flag);',
             'ConfiguR online toggle callback')
    write(configur_path, c)

# The PC adapter has no Android BrainCloudWrapper. Restart its own auth path.
o = read(SERVICES)
o = o.replace('_state = AuthState.NotInitialized;\n\t\t\tBeginAuth();',
              '_state = AuthState.NotInitialized;\n\t\t\tif (Application.platform != RuntimePlatform.Android) RetubedOnlineServices.Start();\n\t\t\telse BeginAuth();')
write(SERVICES, o)

# The launcher and the in-game toggle share this file. Do not let a stale
# profile copy in Settings.I override a value changed by the launcher.
if 'public static bool IsEnabled' in h:
    h = h.replace(
        '\t\tpublic static void SetEnabled(bool enabled)\n\t\t{\n\t\t\ttry',
        '\t\tpublic static void SetEnabled(bool enabled)\n\t\t{\n\t\t\tbool persisted = false;\n\t\t\ttry',
        1)
    h = h.replace(
        '\t\t\t\tif (File.Exists(file)) File.Replace(temporary, file, null);\n\t\t\t\telse File.Move(temporary, file);',
        '\t\t\t\tFile.WriteAllText(file, new JObject { ["version"] = 1, ["enabled"] = enabled }.ToString(Formatting.None));\n\t\t\t\tpersisted = true;',
        1)
    h = h.replace(
        '\t\t\tlock (Gate)\n\t\t\t{\n\t\t\t\tAuthTask = null;',
        '\t\t\tlock (Gate)\n\t\t\t{\n\t\t\t\tRuntimeEnabled = enabled;\n\t\t\t\tAuthTask = null;',
        1)
    h = h.replace(
        '\t\t\t\tSessionId = null;\n\t\t\t}\n\t\t\tApplyEnabled(enabled);',
        '\t\t\t\tSessionId = null;\n\t\t\t}\n\t\t\tDebug.Log("[OnlineServices] RETUBED online setting changed in-game: " + (enabled ? "ON" : "OFF") + ", persisted=" + persisted + ".");\n\t\t\tApplyEnabled(enabled);',
        1)
    h = h.replace('\t\t\t\tstring temporary = file + ".tmp";\n', '')
    h = h.replace('\t\t\t\tFile.WriteAllText(temporary, new JObject { ["version"] = 1, ["enabled"] = enabled }.ToString(Formatting.None));\n', '')
    old_enabled = '''\t\tpublic static bool IsEnabled
\t\t{
\t\t\tget
\t\t\t{
\t\t\t\ttry
\t\t\t\t{
\t\t\t\t\tif (Settings.I != null && Settings.I.settings != null && Settings.I.settings.ContainsKey(SettingKey))
\t\t\t\t\t\treturn Settings.I.settings[SettingKey].boolValue;
\t\t\t\t}
\t\t\t\tcatch (Exception) { }
\t\t\t\treturn FileEnabled();
\t\t\t}
\t\t}
'''
    new_enabled = '''\t\tpublic static bool IsEnabled
\t\t{
\t\t\tget
\t\t\t{
\t\t\t\tlock (Gate)
\t\t\t\t{
\t\t\t\t\tif (RuntimeEnabled.HasValue) return RuntimeEnabled.Value;
\t\t\t\t\tRuntimeEnabled = FileEnabled();
\t\t\t\t\treturn RuntimeEnabled.Value;
\t\t\t\t}
\t\t\t}
\t\t}
'''
    if old_enabled in h:
        h = h.replace(old_enabled, new_enabled)
        write(HELPER, h.replace('\n+', '\n'))
