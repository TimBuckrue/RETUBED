"""Sign in again when the brainCloud session has expired, and repeat the request."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from _lib import path, read, write


N = 892
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
HELPER = 'Footlong/Footlong/RetubedOnlineServices.cs'

if not os.path.exists(path(HELPER)):
    print(f'{N}: #890 output missing - nothing to do')
    raise SystemExit(0)


def once(source, old, new, label):
    if source.count(old) != 1:
        raise SystemExit(f'{N}: {label} x{source.count(old)} (expected 1)')
    return source.replace(old, new)


h = read(HELPER)
if TAG not in h:
    # A renewal that failed (no network) is tried again with the next request.
    h = once(h, '''\t\t\t\tif (AuthTask != null)
\t\t\t\t{
\t\t\t\t\treturn;
\t\t\t\t}
\t\t\t\tUnityContext = SynchronizationContext.Current;
''', '''\t\t\t\tbool renewalFailed = AuthTask != null && AuthTask.IsCompleted && string.IsNullOrEmpty(SessionId)
\t\t\t\t\t&& OnlineServices.State == OnlineServices.AuthState.Authenticated;
\t\t\t\tif (AuthTask != null && !renewalFailed)
\t\t\t\t{
\t\t\t\t\treturn;
\t\t\t\t}
\t\t\t\tUnityContext = SynchronizationContext.Current ?? UnityContext;
''', 'Start')

    # The server counts a session's packets from the sign-in, which is 0.
    h = once(h, '''\t\t\t\tJObject auth = await BrainCloud("authenticationV2", "AUTHENTICATE", new JObject
''', '''\t\t\t\tlock (Gate) { PacketId = 0; }
\t\t\t\tJObject auth = await BrainCloudOnce("authenticationV2", "AUTHENTICATE", new JObject
''', 'AUTHENTICATE')

    # A renewal is not a new sign-in to the game: its login event has been sent already.
    h = once(h, '''\t\t\t\t// This completion changes the game auth state directly;''', '''\t\t\t\tif (OnlineServices.State == OnlineServices.AuthState.Authenticated)
\t\t\t\t{
\t\t\t\t\tDebug.Log("[OnlineServices] RETUBED session renewed.");
\t\t\t\t\treturn;
\t\t\t\t}
\t\t\t\t// This completion changes the game auth state directly;''', 'renewed')
    h = once(h, '''\t\t\t\t\tOnlineServices.RetubedAuthFailed();
''', '''\t\t\t\t\tif (OnlineServices.State != OnlineServices.AuthState.Authenticated) OnlineServices.RetubedAuthFailed();
''', 'failed')

    h = once(h, '''\t\tprivate static async Task<JObject> BrainCloud(string service, string operation, JObject data)
\t\t{
\t\t\tint packet = Interlocked.Increment(ref PacketId) - 1;
''', f'''\t\t{TAG}
\t\t// The server ends a session after a while without requests. It refuses a request of an ended session without
\t\t// doing anything, so the request is sent again, once, after a new sign-in.
\t\tprivate sealed class SessionEndedException : Exception
\t\t{{
\t\t\tpublic readonly string Session;
\t\t\tpublic SessionEndedException(string session, string message) : base(message) {{ Session = session; }}
\t\t}}

\t\tprivate static async Task<JObject> BrainCloud(string service, string operation, JObject data)
\t\t{{
\t\t\tstring ended;
\t\t\ttry {{ return await BrainCloudOnce(service, operation, data); }}
\t\t\tcatch (SessionEndedException error) {{ ended = error.Session; }}
\t\t\tawait RenewSession(ended);
\t\t\treturn await BrainCloudOnce(service, operation, data);
\t\t}}

\t\t// Requests whose session ended together share one sign-in.
\t\tprivate static async Task RenewSession(string ended)
\t\t{{
\t\t\tlock (Gate)
\t\t\t{{
\t\t\t\tif (IsEnabled && SessionId == ended)
\t\t\t\t{{
\t\t\t\t\tDebug.Log("[OnlineServices] RETUBED session expired: signing in again.");
\t\t\t\t\tSessionId = null;
\t\t\t\t\tAuthTask = AuthenticateAsync();
\t\t\t\t}}
\t\t\t}}
\t\t\tawait EnsureAuthenticated();
\t\t}}

\t\tprivate static async Task<JObject> BrainCloudOnce(string service, string operation, JObject data)
\t\t{{
\t\t\tint packet;
\t\t\tstring session;
\t\t\tlock (Gate)
\t\t\t{{
\t\t\t\tpacket = PacketId++;
\t\t\t\tsession = SessionId ?? "";
\t\t\t}}
''', 'BrainCloud')
    h = once(h, '''\t\t\t\t["sessionId"] = SessionId ?? "",
''', '''\t\t\t\t["sessionId"] = session,
''', 'sessionId')
    h = once(h, '''\t\t\t\t\tif (result == null || (int?)result["status"] != 200)
\t\t\t\t\t{
''', '''\t\t\t\t\tif (result == null || (int?)result["status"] != 200)
\t\t\t\t\t{
\t\t\t\t\t\tint? reason = (int?)result?["reason_code"];
\t\t\t\t\t\tif (session != "" && (reason == ReasonCodes.USER_SESSION_EXPIRED || reason == ReasonCodes.NO_SESSION))
\t\t\t\t\t\t{
\t\t\t\t\t\t\tthrow new SessionEndedException(session, "The brainCloud session has ended.");
\t\t\t\t\t\t}
''', 'reason')
    h = once(h, '''\t\t\tStart();
\t\t\tawait AuthTask;
''', '''\t\t\tStart();
\t\t\tTask signIn = AuthTask;
\t\t\tif (signIn != null) await signIn;
''', 'EnsureAuthenticated')
    write(HELPER, h)
    print(f'{N}: {HELPER}')
