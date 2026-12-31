"""t6 review regression: pywin32 CredWrite requires a Unicode str CredentialBlob.

The real adapter was exercised separately in qa/credential_vault_check.py; this
test pins the pywin32 contract so the fake-only path cannot hide it again.
"""
import secrets

from app import credentials


class _Missing(Exception):
    winerror = 1168


class StrictWin32Cred:
    CRED_TYPE_GENERIC = 1
    CRED_PERSIST_LOCAL_MACHINE = 2

    def __init__(self):
        self.values = {}

    def CredWrite(self, item, flags):
        if not isinstance(item["CredentialBlob"], str):
            raise TypeError("Objects of type 'bytes' can not be converted to Unicode.")
        self.values[item["TargetName"]] = item["CredentialBlob"].encode("utf-16-le")

    def CredRead(self, ref, kind, flags):
        if ref not in self.values:
            raise _Missing(ref)
        return {"CredentialBlob": self.values[ref]}  # pywin32 returns UTF-16LE bytes

    def CredDelete(self, ref, kind, flags):
        if ref not in self.values:
            raise _Missing(ref)
        del self.values[ref]


def test_real_pywin32_credential_blob_is_unicode_str(monkeypatch):
    fake = StrictWin32Cred()
    monkeypatch.setattr(credentials, "win32cred", fake)
    ref = "Startrail/" + secrets.token_hex(16)
    assert credentials.replace(ref, "虚构凭据-一") == ref
    assert credentials.secret(ref) == "虚构凭据-一"
    assert isinstance(fake.values[ref], bytes)  # on disk it is UTF-16LE bytes

    assert credentials.replace(ref, "虚构凭据-二") == ref
    assert credentials.secret(ref) == "虚构凭据-二"

    assert credentials.replace(ref, "") == ""
    assert credentials.secret(ref) == ""
    assert ref not in fake.values
