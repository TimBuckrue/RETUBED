"""RETUBED's small, Venture-compatible Meta account client.

This deliberately contains only the launcher-side account work.  The game is
not made to report Android and no process-wide platform identity is changed.
The saved Meta profile token is protected with Windows DPAPI and is never
passed in argv, environment variables, or launcher output.
"""

import ctypes
import hashlib
import json
import os
import re
import time
import urllib.parse
import urllib.request


META_APP_ID = '26291709480509388'       # H3VR2 Quest application
META_PROFILE_APP_ID = '1582076955407037'
META_PUBLIC_TOKEN = 'FRL|512466987071624|01d4a1f7fd0682aea7ee8ae987704d63'
META_SSO_APP_ID = '512466987071624'
META_ENTITLEMENT_DOC = '6549406941839522'
META_ENTITLEMENT_ITEM = META_APP_ID
META_ENTITLEMENT_HMD = 'EUREKA'
META_GRAPH = 'https://graph.oculus.com'
META_NATIVE_GRAPH = 'https://meta.graph.meta.com'
DPAPI_ENTROPY = b'RETUBED.MetaSession.v1'


class MetaError(RuntimeError):
    pass


def _paths(data):
    root = os.path.join(os.path.abspath(data), 'meta')
    return root, os.path.join(root, 'session.dpapi'), os.path.join(root, 'sign-in.json')


def _online_path(data):
    return os.path.join(_paths(data)[0], 'online.json')


def online_enabled(data):
    """Whether the game may contact Meta/brainCloud. Missing means enabled."""
    try:
        with open(_online_path(data), encoding='utf-8') as stream:
            value = json.load(stream)
        return value.get('enabled', True) is not False
    except (FileNotFoundError, OSError, ValueError, AttributeError):
        return True


def set_online(data, enabled):
    root = _paths(data)[0]
    os.makedirs(root, exist_ok=True)
    path = _online_path(data)
    temporary = path + '.tmp'
    with open(temporary, 'w', encoding='utf-8') as stream:
        json.dump({'version': 1, 'enabled': bool(enabled), 'updatedAt': int(time.time())}, stream)
    os.replace(temporary, path)
    return bool(enabled)


def _request(url, fields, method='POST'):
    encoded = urllib.parse.urlencode(fields).encode('utf-8')
    if method == 'GET' and fields:
        url += '?' + encoded.decode('ascii')
    request = urllib.request.Request(url, data=encoded if method == 'POST' else None,
                                     method=method, headers={'User-Agent': 'RETUBED Meta sign-in'})
    try:
        with urllib.request.urlopen(request, timeout=30) as reply:
            raw = reply.read(4 * 1024 * 1024)
    except Exception as exc:  # noqa: BLE001
        raise MetaError('Meta could not be reached. Check the connection and try again.') from exc
    try:
        value = json.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MetaError('Meta returned an unreadable reply. Try again later.') from exc
    if isinstance(value, dict) and value.get('error'):
        error = value['error'] if isinstance(value['error'], dict) else {}
        kind = error.get('type') or 'request_failed'
        raise MetaError('Meta request failed: ' + re.sub(r'[^A-Za-z0-9_.-]', '_', str(kind)))
    return value


class _Blob(ctypes.Structure):
    _fields_ = [('cbData', ctypes.c_uint32), ('pbData', ctypes.POINTER(ctypes.c_ubyte))]


_crypt32 = ctypes.WinDLL('crypt32.dll') if os.name == 'nt' else None
_kernel32 = ctypes.WinDLL('kernel32.dll') if os.name == 'nt' else None


def _dpapi(value, protect):
    if _crypt32 is None:
        raise MetaError('Meta sign-in storage is only supported on Windows.')
    source = ctypes.create_string_buffer(value)
    entropy = ctypes.create_string_buffer(DPAPI_ENTROPY)
    incoming = _Blob(len(value), ctypes.cast(source, ctypes.POINTER(ctypes.c_ubyte)))
    extra = _Blob(len(DPAPI_ENTROPY), ctypes.cast(entropy, ctypes.POINTER(ctypes.c_ubyte)))
    outgoing = _Blob()
    if protect:
        ok = _crypt32.CryptProtectData(ctypes.byref(incoming), None, ctypes.byref(extra), None,
                                       None, 0x1, ctypes.byref(outgoing))
    else:
        ok = _crypt32.CryptUnprotectData(ctypes.byref(incoming), None, ctypes.byref(extra), None,
                                         None, 0x1, ctypes.byref(outgoing))
    if not ok:
        raise MetaError('Windows could not unlock the Meta session. Sign in again.')
    try:
        return ctypes.string_at(outgoing.pbData, outgoing.cbData)
    finally:
        _kernel32.LocalFree(outgoing.pbData)


def _save_session(data, session):
    root, path, _ = _paths(data)
    os.makedirs(root, exist_ok=True)
    plain = json.dumps(session, separators=(',', ':'), ensure_ascii=True).encode('utf-8')
    protected = _dpapi(plain, True)
    temporary = path + '.tmp'
    with open(temporary, 'wb') as stream:
        stream.write(protected)
    os.replace(temporary, path)


def load_session(data):
    _, path, _ = _paths(data)
    try:
        with open(path, 'rb') as stream:
            plain = _dpapi(stream.read(1024 * 1024), False)
        value = json.loads(plain.decode('utf-8'))
    except FileNotFoundError:
        return None
    except (MetaError, OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise MetaError('The saved Meta sign-in could not be read. Sign in again.') from exc
    if not isinstance(value, dict) or not value.get('profileToken') or not value.get('accountId'):
        raise MetaError('The saved Meta sign-in is incomplete. Sign in again.')
    return value


def _save_pending(data, challenge):
    _, _, path = _paths(data)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as stream:
        json.dump({'challenge': challenge, 'expires': time.time() + 600}, stream)


def _load_pending(data):
    _, _, path = _paths(data)
    try:
        with open(path, encoding='utf-8') as stream:
            value = json.load(stream)
    except (FileNotFoundError, OSError, ValueError) as exc:
        raise MetaError('Start Meta sign-in again.') from exc
    try:
        challenge = str(value['challenge'])
        expires = float(value['expires'])
    except (KeyError, TypeError, ValueError) as exc:
        raise MetaError('Start Meta sign-in again.') from exc
    if not challenge or time.time() > expires:
        raise MetaError('The Meta sign-in expired. Start it again.')
    return challenge


def begin(data):
    response = _request(META_NATIVE_GRAPH + '/webview_tokens_query', {'access_token': META_PUBLIC_TOKEN})
    challenge = response.get('native_sso_token') if isinstance(response, dict) else None
    etoken = response.get('native_sso_etoken') if isinstance(response, dict) else None
    if not challenge or not etoken:
        raise MetaError('Meta returned no sign-in challenge.')
    _save_pending(data, challenge)
    query = urllib.parse.urlencode({'native_app_id': META_SSO_APP_ID, 'source_app_id': META_SSO_APP_ID,
                                    'native_sso_etoken': etoken, 'utm_source': 'retubed'})
    return 'https://auth.meta.com/native_sso/confirm?' + query


def _callback_blob(callback, challenge):
    callback = _find_callback(callback)
    parsed = urllib.parse.urlsplit(callback)
    if parsed.scheme.lower() not in ('oculus', 'oculus-client') or not parsed.query:
        raise MetaError('Paste the complete oculus:// address returned by Meta.')
    query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
    token = query.get('token', [])
    blob = query.get('blob', [])
    expected = hashlib.sha256(challenge.encode('utf-8')).hexdigest()[:16]
    if len(token) != 1 or token[0] != expected or len(blob) != 1 or not blob[0] or len(blob[0]) > 2 * 1024 * 1024:
        raise MetaError('That Meta callback belongs to another sign-in. Start again.')
    return blob[0]


def _find_callback(text):
    """Extract the callback URL the way Venture does for browser handoffs.

    Windows/browser protocol dispatch can preserve quotes or wrap the URL in
    a short message.  Accept the complete address in either form, while still
    leaving validation of the scheme and challenge to _callback_blob().
    """
    text = str(text or '').strip()
    # Some browser protocol bridges percent-encode the whole argument. Only
    # decode in that case; decoding an already-normal callback would corrupt
    # percent-escaped blob data before parse_qs() sees it.
    if 'oculus://' not in text.lower() and 'oculus-client://' not in text.lower():
        text = urllib.parse.unquote(text).strip()
    lower = text.lower()
    starts = [p for p in (lower.find('oculus://'), lower.find('oculus-client://')) if p >= 0]
    if not starts:
        return text.strip('"\'')
    start = min(starts)
    end = start
    while end < len(text) and text[end] not in ' \t\r\n\"\'<>`':
        end += 1
    return text[start:end]


def complete(data, callback):
    challenge = _load_pending(data)
    blob = _callback_blob(callback, challenge)
    decrypted = _request(META_NATIVE_GRAPH + '/webview_blobs_decrypt',
                         {'access_token': META_PUBLIC_TOKEN, 'blob': blob, 'request_token': challenge})
    token = decrypted.get('access_token') if isinstance(decrypted, dict) else None
    if not token:
        raise MetaError('Meta did not return a sign-in token.')
    profile = _request(META_NATIVE_GRAPH + '/graphql', {
        'access_token': token, 'doc_id': '24112177345042346',
        'variables': json.dumps({'app_id': META_PROFILE_APP_ID}, separators=(',', ':')),
    })
    try:
        row = profile['data']['xfr_create_profile_token']['profile_tokens'][0]
        profile_token = row['access_token']
        profile_id = str(row.get('profile_id') or '')
    except (KeyError, IndexError, TypeError) as exc:
        raise MetaError('Meta returned no Quest account token.') from exc
    if not profile_token:
        raise MetaError('Meta returned no Quest account token.')
    # Venture uses the profile token directly for /me and the ownership
    # GraphQL.  Converting it through authenticate_application produces a
    # different application-scoped id, which cannot be compared to the
    # ownership query's viewer id.
    account = _me(profile_token)
    _save_session(data, {'version': 1, 'profileToken': profile_token, 'accountId': account['id'],
                         'profileId': profile_id, 'name': account.get('alias') or account.get('display_name') or '',
                         'savedAt': int(time.time())})
    try:
        os.remove(_paths(data)[2])
    except OSError:
        pass
    return {'accountId': account['id'], 'name': account.get('alias') or account.get('display_name') or ''}


def _graph(doc_id, variables, token):
    return _request(META_GRAPH + '/graphql', {
        'access_token': token, 'doc_id': doc_id,
        'variables': json.dumps(variables, separators=(',', ':')),
    })


def _app_token(profile_token):
    response = _request(META_GRAPH + '/authenticate_application', {
        'app_id': META_ENTITLEMENT_ITEM, 'access_token': profile_token,
    })
    token = response.get('access_token') if isinstance(response, dict) else None
    if not token:
        raise MetaError('Meta did not authorize H3VR2 for this account.')
    return token


def _me(token):
    response = _request(META_GRAPH + '/me', {'access_token': token, 'fields': 'id,alias,display_name'}, method='GET')
    if not isinstance(response, dict) or not str(response.get('id', '')).isdigit():
        raise MetaError('Meta did not return a numeric account identity.')
    return response


def ownership(data, force=False):
    session = load_session(data)
    if not session:
        return {'signedIn': False, 'owned': False, 'cached': False}
    _, _, pending = _paths(data)
    cache_path = os.path.join(os.path.dirname(pending), 'ownership.json')
    if not force:
        try:
            with open(cache_path, encoding='utf-8') as stream:
                cache = json.load(stream)
            if cache.get('accountId') == session['accountId'] and cache.get('itemId') == META_ENTITLEMENT_ITEM:
                return {'signedIn': True, 'owned': bool(cache.get('owned')), 'cached': True,
                        'accountId': session['accountId'], 'name': session.get('name', '')}
        except (OSError, ValueError):
            pass
    response = _graph(META_ENTITLEMENT_DOC, {'itemId': META_ENTITLEMENT_ITEM, 'hmdType': META_ENTITLEMENT_HMD},
                      session['profileToken'])
    try:
        item = response['data']['item']
        viewer = response['data']['viewer']['user']
        entitled = item['is_viewer_entitled']
        returned_id = str(viewer['id'])
    except (KeyError, TypeError) as exc:
        raise MetaError('Meta did not say whether this account owns H3VR2.') from exc
    if not returned_id.isdigit() or not isinstance(entitled, bool):
        raise MetaError('Meta returned a different or incomplete account identity.')
    # Repair sessions created by the earlier app-token path. The credential is
    # still valid; only its application-scoped identity was stored incorrectly.
    if returned_id != session['accountId']:
        session['accountId'] = returned_id
        _save_session(data, session)
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    with open(cache_path + '.tmp', 'w', encoding='utf-8') as stream:
        json.dump({'version': 1, 'accountId': returned_id, 'itemId': META_ENTITLEMENT_ITEM,
                   'owned': entitled, 'checkedAt': int(time.time())}, stream)
    os.replace(cache_path + '.tmp', cache_path)
    return {'signedIn': True, 'owned': entitled, 'cached': False, 'accountId': returned_id,
            'name': session.get('name', '')}


def status(data):
    session = load_session(data)
    if not session:
        return {'signedIn': False, 'owned': False, 'cached': False, 'online': online_enabled(data)}
    _, _, pending = _paths(data)
    cache_path = os.path.join(os.path.dirname(pending), 'ownership.json')
    try:
        with open(cache_path, encoding='utf-8') as stream:
            cache = json.load(stream)
        cached = cache.get('accountId') == session['accountId'] and cache.get('itemId') == META_ENTITLEMENT_ITEM
        return {'signedIn': True, 'owned': bool(cache.get('owned')) if cached else False, 'cached': cached,
                'accountId': session['accountId'], 'name': session.get('name', ''),
                'online': online_enabled(data)}
    except (OSError, ValueError):
        return {'signedIn': True, 'owned': False, 'cached': False, 'accountId': session['accountId'],
                'name': session.get('name', ''), 'online': online_enabled(data)}


def signout(data):
    root, session, pending = _paths(data)
    for path in (session, pending, os.path.join(root, 'ownership.json')):
        try:
            os.remove(path)
        except OSError:
            pass
