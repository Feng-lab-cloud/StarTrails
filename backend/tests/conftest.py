"""Do not write test credentials into the user's vault or initialize their database."""
import os
import sys
import tempfile
from pathlib import Path
import pytest

_data = tempfile.TemporaryDirectory(prefix='startrail-pytest-')
os.environ['STARTRAIL_DATA_DIR'] = _data.name
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture(autouse=True)
def isolated_vault(monkeypatch):
    from app import credentials
    from fake_vault import FakeVault
    monkeypatch.setattr(credentials, 'win32cred', FakeVault())
