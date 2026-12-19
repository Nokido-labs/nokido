"""NR AEAD membrane : liaison par mission/AAD, nonces uniques et compatibilite DPAPI."""
from __future__ import annotations

import base64
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_machine_vault as V  # noqa: E402
from nokido_agent.app.forge_sovereign_membrane import (  # noqa: E402
    CoffreIndisponible,
    SovereignMembrane,
)


@pytest.fixture(autouse=True)
def _faux_dpapi(monkeypatch):
    def _protect(plain: bytes, portee_machine: bool = True, **_kwargs):
        return b"CIPHER:" + plain

    def _unprotect(blob: bytes):
        if not blob.startswith(b"CIPHER:"):
            raise OSError("blob invalide")
        return blob[len(b"CIPHER:"):]

    monkeypatch.setattr(V, "_protect", _protect)
    monkeypatch.setattr(V, "_unprotect", _unprotect)


def _membrane(tmp_path, mission="mission-A"):
    return SovereignMembrane(
        mission_id=mission,
        db_path=str(tmp_path / "membrane.db"),
        hmac_secret=b"k" * 32,
    )


@pytest.mark.nr
def test_instance_round_trip(tmp_path):
    m = _membrane(tmp_path)
    x = "donnee-sensitive-nr"
    assert m._dec_original(m._enc_original(x)) == x


@pytest.mark.nr
def test_aad_mission_b_refusee(tmp_path):
    m = _membrane(tmp_path, "mission-A")
    blob = m._enc_original("x")
    with pytest.raises(CoffreIndisponible):
        m._enc_original("x", aad="mission-B")
    with pytest.raises(CoffreIndisponible):
        m._dec_original(blob, aad="mission-B")


@pytest.mark.nr
def test_mille_nonces_distinctes(tmp_path):
    m = _membrane(tmp_path)
    blobs = [m._enc_original(f"temoin-{i}") for i in range(1000)]
    nonces = [base64.b64decode(blob.split(":")[2]) for blob in blobs]
    assert len(set(nonces)) == 1000


@pytest.mark.nr
def test_blob_ancien_dpapi_relu(tmp_path):
    ancien = V._protect(b"ancien-temoin", portee_machine=True)
    blob = "ENC:" + base64.b64encode(ancien).decode("ascii")
    assert _membrane(tmp_path)._dec_original(blob) == "ancien-temoin"
