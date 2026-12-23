"""NR CLM-001..007 (docs/gouvernance/SPEC_CLE_MISSION_DESTRUCTIBLE_2026-12-19.md) : cle de mission destructible.

Drapeau LAFORGE_MEMBRANE_CLE_MISSION=1 : AEAD2 sous sous-cle HKDF `enc` de K_m ; cloture = destruction de K_m puis
purge (secure_delete, WAL TRUNCATE, VACUUM, miroir vault_wal.jsonl). OFF : AEAD1 historique inchange."""
# pylint: disable=wrong-import-position,import-error,protected-access,redefined-outer-name
from __future__ import annotations

import base64
import json
import sqlite3
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_machine_vault as V  # noqa: E402
from nokido_agent.app import forge_sovereign_membrane as M  # noqa: E402

pytestmark = pytest.mark.timeout(60)


@pytest.fixture(autouse=True)
def _env(monkeypatch, tmp_path):
    monkeypatch.setattr(V, "_protect", lambda plain, portee_machine=True, **_k: b"CIPHER:" + plain)
    monkeypatch.setattr(V, "_unprotect", lambda blob: blob[len(b"CIPHER:"):] if blob.startswith(b"CIPHER:")
                        else (_ for _ in ()).throw(OSError("blob invalide")))
    monkeypatch.setenv("LAFORGE_MEMBRANE_CLE_MISSION", "1")
    monkeypatch.setenv("LAFORGE_PERSIST_DIR", str(tmp_path / "persist"))


def _m(tmp_path, mission="mission-A"):
    return M.SovereignMembrane(mission_id=mission, db_path=str(tmp_path / "membrane.db"), hmac_secret=b"k" * 32)


def _cle_scellee(tmp_path, mission):
    with sqlite3.connect(tmp_path / "membrane.db") as c:
        row = c.execute("SELECT k_scellee FROM mission_keys WHERE mission_id=?", (mission,)).fetchone()
    return None if row is None else bytes(row[0])


def test_hkdf_vecteur_rfc5869_cas1():
    okm = M._hkdf(b"\x0b" * 22, bytes.fromhex("f0f1f2f3f4f5f6f7f8f9"), salt=bytes(range(13)), length=42)
    assert okm.hex() == ("3cb25f25faacd57a90434f64d0362f2a2d2d0a90cf1a5a4c5db02d56ecc4c5bf"
                         "34007208d5b887185865")


def test_deux_missions_deux_cles_et_sous_cles_distinctes(tmp_path):
    a, b = _m(tmp_path, "mission-A"), _m(tmp_path, "mission-B")
    sa, sb = a.sous_cles(creer=True), b.sous_cles(creer=True)
    assert _cle_scellee(tmp_path, "mission-A") != _cle_scellee(tmp_path, "mission-B")
    assert len({sa["idx"], sa["enc"], sa["audit"]}) == 3 and sa["enc"] != sb["enc"]


def test_aead2_aller_retour_aad_alteree_et_mission_tierce(tmp_path):
    a = _m(tmp_path)
    blob = a._enc_original("sk-secret-12345", token_id="SECRET_x", category="SECRET")
    assert blob.startswith("ENC:AEAD2:") and a._dec_original(blob) == "sk-secret-12345"
    aad, nonce, ct = blob[len("ENC:AEAD2:"):].split(":")
    meta = json.loads(base64.b64decode(aad))
    meta["category"] = "IP"
    falsifie = "ENC:AEAD2:" + ":".join((base64.b64encode(json.dumps(meta).encode()).decode(), nonce, ct))
    with pytest.raises(M.DechiffrementImpossible):
        a._dec_original(falsifie)
    with pytest.raises(M.DechiffrementImpossible):
        _m(tmp_path, "mission-B")._dec_original(blob)


def test_nonces_distincts(tmp_path):
    a = _m(tmp_path)
    nonces = {a._enc_original("x").split(":")[3] for _ in range(300)}
    assert len(nonces) == 300


def test_drapeau_off_aead1_inchange(tmp_path, monkeypatch):
    monkeypatch.setenv("LAFORGE_MEMBRANE_CLE_MISSION", "0")
    a = _m(tmp_path)
    assert a._enc_original("y").startswith("ENC:AEAD1:")
    assert a.cloturer_mission()["statut"] == "INCOMPLETE"


def test_cloture_detruit_la_cle_et_rend_l_original_irrecuperable(tmp_path):
    a = _m(tmp_path)
    assert a._persist_alias("mot-de-passe-unique", "SECRET_" + "a" * 32, "SECRET")
    blob = a._enc_original("mot-de-passe-unique")
    scellee = _cle_scellee(tmp_path, "mission-A")
    rapport = a.cloturer_mission()
    assert _cle_scellee(tmp_path, "mission-A") is None
    with pytest.raises(M.DechiffrementImpossible):
        _m(tmp_path)._dec_original(blob)
    for f in tmp_path.glob("membrane.db*"):
        donnees = f.read_bytes()
        assert scellee not in donnees and b"SECRET_" + b"a" * 32 not in donnees, f.name
    wal = tmp_path / "persist" / "vault_wal.jsonl"
    assert not wal.exists() or "mission-A" not in wal.read_text(encoding="utf-8")
    assert rapport["statut"] in ("OK", "INCOMPLETE") and isinstance(rapport["reste"], list)


def test_cloture_purge_le_checkpoint_par_mission(tmp_path):
    persist = tmp_path / "persist"
    persist.mkdir()
    ck = persist / "vault_checkpoint.json"
    ck.write_text(json.dumps([{"alias": "a1", "real": "ENC:x", "mission": "mission-A"},
                              {"alias": "b1", "real": "ENC:y", "mission": "mission-B"}]), encoding="utf-8")
    rapport = _m(tmp_path).cloturer_mission()
    assert [r["mission"] for r in json.loads(ck.read_text(encoding="utf-8"))] == ["mission-B"]
    assert not any("vault_checkpoint" in r for r in rapport["reste"])


def test_checkpoint_illisible_dit_dans_le_reste(tmp_path):
    persist = tmp_path / "persist"
    persist.mkdir()
    (persist / "vault_checkpoint.json").write_text("{pas une liste", encoding="utf-8")
    rapport = _m(tmp_path).cloturer_mission()
    assert rapport["statut"] == "INCOMPLETE" and any("vault_checkpoint" in r for r in rapport["reste"])


def test_cloture_purge_la_mission_dans_les_sauvegardes_sans_les_supprimer(tmp_path):
    a, b = _m(tmp_path, "mission-A"), _m(tmp_path, "mission-B")
    a._persist_alias("orig-a", "SECRET_" + "c" * 32, "SECRET")
    b._persist_alias("orig-b", "SECRET_" + "d" * 32, "SECRET")
    bak = M._sauvegarder_fichier(tmp_path / "membrane.db", "20261219", "sqlite")
    wal = tmp_path / "persist" / "vault_wal.jsonl"
    bak_wal = M._sauvegarder_fichier(wal, "20261219", "wal_jsonl")
    rapport = a.cloturer_mission()
    with sqlite3.connect(bak) as c:
        missions = [r[0] for r in c.execute("SELECT mission_id FROM alias_map")]
    assert missions == ["mission-B"] and bak.exists()
    assert b"SECRET_" + b"c" * 32 not in bak.read_bytes()
    texte = bak_wal.read_text(encoding="utf-8")
    assert "mission-A" not in texte and "mission-B" in texte
    assert rapport["statut"] == "OK", rapport["reste"]


def test_leurres_tires_par_alea_cryptographique(tmp_path, monkeypatch):
    """OpenSSF crypto_random (19/12) : les leurres de la membrane ne viennent plus du Mersenne Twister (`random`)."""
    import random as _random

    def _interdit(*_a, **_k):
        raise AssertionError("random.sample (PRNG previsible) utilise pour les leurres")

    monkeypatch.setattr(_random, "sample", _interdit)
    res = _m(tmp_path).wrap("Bonjour, rien de sensible ici.")
    assert len(res.decoy_meta) == 2 and len(set(res.decoy_meta)) == 2


def test_cloture_ne_touche_pas_une_autre_mission(tmp_path):
    a, b = _m(tmp_path, "mission-A"), _m(tmp_path, "mission-B")
    blob_b = b._enc_original("garde-moi")
    b._persist_alias("garde-moi", "SECRET_" + "b" * 32, "SECRET")
    a._enc_original("efface-moi")
    a.cloturer_mission()
    assert _m(tmp_path, "mission-B")._dec_original(blob_b) == "garde-moi"
    assert "mission-B" in (tmp_path / "persist" / "vault_wal.jsonl").read_text(encoding="utf-8")
