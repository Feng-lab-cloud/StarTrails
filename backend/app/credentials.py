"""Per-database Windows Credential Manager references and credential-bearing HTTP policy."""
import re
import uuid
import urllib.request
from urllib.parse import urlsplit
from .core import AppError

try:
    import win32cred
except ImportError:
    win32cred = None


def validate_url(url):
    try:
        p = urlsplit(url)
        local = p.hostname in ('localhost', '127.0.0.1', '::1')
        if (p.hostname and p.username is None and not p.query and not p.fragment
                and not any(c.isspace() or c == '\\' for c in url)
                and (p.port is None or p.port > 0)
                and (p.scheme == 'https' or (local and p.scheme == 'http'))):
            return url
    except ValueError:
        pass
    raise AppError('请输入不带凭据、参数或片段的 HTTPS 地址。仅本机回环允许 HTTP。')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def open_request(req, timeout):
    validate_url(req.full_url)
    return urllib.request.build_opener(NoRedirect()).open(req, timeout=timeout)


def is_ref(ref):
    return bool(re.fullmatch(r'Startrail/[a-f0-9]{32}', ref or ''))


def secret(ref):
    if not is_ref(ref) or win32cred is None:
        return ''
    try:
        blob = win32cred.CredRead(ref, win32cred.CRED_TYPE_GENERIC, 0)['CredentialBlob']
        return blob if isinstance(blob, str) else blob.decode('utf-16-le')
    except Exception:
        # Missing/unavailable vault never falls back to a database secret.
        return ''


def replace(ref, value):
    if not value and not is_ref(ref):
        return ''
    target = ref if is_ref(ref) else 'Startrail/' + uuid.uuid4().hex
    try:
        if not value:
            try:
                win32cred.CredDelete(target, win32cred.CRED_TYPE_GENERIC, 0)
            except Exception as exc:
                if getattr(exc, 'winerror', None) != 1168:
                    raise
            return ''
        # pywin32's CredWrite requires a Unicode str here (it encodes UTF-16 itself);
        # raw bytes raise TypeError. CredRead still returns a UTF-16LE byte string.
        win32cred.CredWrite(dict(Type=win32cred.CRED_TYPE_GENERIC, TargetName=target,
            UserName='Startrail', CredentialBlob=value,
            Persist=win32cred.CRED_PERSIST_LOCAL_MACHINE), 0)
        if secret(target) == value:
            return target
    except Exception:
        pass
    raise AppError('Windows 凭据管理器不可用，未保存配置。可继续使用本地功能。', 503, 'vault_unavailable')


def migrate(conn):
    row = conn.execute('SELECT ai_key,vault_password FROM integration_config WHERE id=1').fetchone()
    if row and any(v and not is_ref(v) for v in row):
        conn.execute('PRAGMA secure_delete=ON')
        # Never send legacy credentials to an unconfirmed destination.
        refs = [v if is_ref(v) else '' for v in row]
        conn.execute("UPDATE integration_config SET ai_key=?,vault_password=?,ai_confirmed_url='',ai_confirmed_at='' WHERE id=1",refs)
        conn.execute("DELETE FROM ai_previews WHERE status='pending'")
        conn.commit()
        conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
