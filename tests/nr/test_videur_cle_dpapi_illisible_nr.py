"""NR CRYPTO-HMAC-GEN-001 : un déchiffrement raté n'est jamais une clé."""
import base64
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent))

from app import forge_videur as fv  # noqa: E402

CLE = b"K" * 32


def _fake(monkeypatch, unprotect):
    m = types.ModuleType("win32crypt")
    m.CryptUnprotectData = unprotect
    m.CryptProtectData = lambda k, *a: b"ENC" + k
    monkeypatch.setitem(sys.modules, "win32crypt", m)


@pytest.fixture()
def kf(tmp_path, monkeypatch):
    p = tmp_path / "k.key"
    monkeypatch.setattr(fv, "_HMAC_KEY_FILE", p)
    monkeypatch.setattr(fv, "_hmac_key_cache", None)
    return p


def _boom(*a):
    raise OSError("autre compte")


def test_blob_indechiffrable_leve(kf, monkeypatch):
    kf.write_bytes(b"DPAPI:" + base64.b64encode(b"secret"))
    _fake(monkeypatch, _boom)
    with pytest.raises(fv.CleVideurIllisible):
        fv._hmac_key()
    assert fv._hmac_key_cache is None


def test_course_et_echec_leve(kf, monkeypatch):
    _fake(monkeypatch, _boom)
    real_exists = Path.exists

    def exists(self):
        return False if self == kf else real_exists(self)

    monkeypatch.setattr(Path, "exists", exists)
    kf.write_bytes(b"DPAPI:" + base64.b64encode(b"x"))
    with pytest.raises(fv.CleVideurIllisible):
        fv._hmac_key()
    assert fv._hmac_key_cache is None


def test_cle_courte_en_clair_refusee(kf):
    kf.write_bytes(b"court")
    with pytest.raises(fv.CleVideurIllisible):
        fv._hmac_key()


def test_nominal_dpapi(kf, monkeypatch):
    kf.write_bytes(b"DPAPI:" + base64.b64encode(b"enc"))
    _fake(monkeypatch, lambda *a: ("d", CLE))
    assert fv._hmac_key() == CLE
