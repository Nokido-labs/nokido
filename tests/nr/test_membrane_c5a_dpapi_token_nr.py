"""NR lot C5a — MEM-DPAPI-001 et MEM-TOKEN-001 (matrice MATRICE_CONFORMITE_MEMBRANE_2026-12-13).

MEM-DPAPI-001 : les NOUVEAUX originaux de la membrane sont scelles en portee UTILISATEUR (sans
CRYPTPROTECT_LOCAL_MACHINE) avec une entropie supplementaire. La LECTURE reste compatible
avec les blobs anciens (portee machine, sans entropie) : sinon le coffre vivant deviendrait illisible.

MEM-TOKEN-001 : les NOUVEAUX alias sont des jetons opaques aleatoires de 128 bits ; les alias existants
(HMAC 12 hex) restent resolus.

Hygiene : aucune ecriture dans la vraie membrane.db (tmp_path), ni dans le vrai coffre (aucun vault_set),
ni dans le vrai nokido_persist (LAFORGE_PERSIST_DIR -> tmp_path). Les valeurs scellees sont des temoins
factices ; aucun secret n'est lu ni affiche.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_machine_vault as V  # noqa: E402
from nokido_agent.app import forge_sovereign_membrane as M  # noqa: E402

pytestmark = pytest.mark.timeout(60)

_WIN = pytest.mark.skipif(sys.platform != "win32", reason="DPAPI reel : Windows seulement")
_TEMOIN = b"temoin-nr-c5a-non-secret"
# En-tete d'un blob DPAPI : dwVersion(4) guidProvider(16) dwMasterKeyVersion(4) guidMasterKey(16) dwFlags(4).
_OFFSET_FLAGS = 40


def _flags_du_blob(blob: bytes) -> int:
    return int.from_bytes(blob[_OFFSET_FLAGS:_OFFSET_FLAGS + 4], "little")


@pytest.fixture(autouse=True)
def _isoler(monkeypatch, tmp_path):
    """Sujets prives neutres + persistance WAL isolee sous tmp_path."""
    monkeypatch.setattr(
        M, "_lire_sujets",
        lambda: {"chemins": [], "mots": [], "caviarder": [], "retirer": [], "erreurs": []},
    )
    monkeypatch.setattr(M, "_cle_sujets", lambda: object())
    M._CACHE_SUJETS.update(cle=None, valeur=None)
    persist = tmp_path / "persist"
    persist.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("LAFORGE_PERSIST_DIR", str(persist))
    yield
    M._CACHE_SUJETS.update(cle=None, valeur=None)


@pytest.fixture
def faux_coffre(monkeypatch):
    """Faux DPAPI (alias seulement) : les NR de jetons ne dependent pas du coffre."""
    monkeypatch.setattr(V, "_protect", lambda b, portee_machine=True, **_k: b"CIPHER:" + b)

    def _unprotect(blob: bytes) -> bytes:
        if not blob.startswith(b"CIPHER:"):
            raise OSError("blob invalide")
        return blob[len(b"CIPHER:"):]

    monkeypatch.setattr(V, "_unprotect", _unprotect)


def _membrane(dossier: Path, mission: str = "nr_c5a") -> M.SovereignMembrane:
    dossier.mkdir(parents=True, exist_ok=True)
    return M.SovereignMembrane(mission_id=mission, db_path=str(dossier / "membrane.db"), hmac_secret=b"k" * 32)


# ── MEM-DPAPI-001 ─────────────────────────────────────────────────────────────


def test_dpapi_drapeaux_portee_utilisateur_sans_local_machine():
    """Drapeaux : portee utilisateur => pas de 0x04 ; portee machine => 0x04."""
    assert V._drapeaux_protection(False) & V.CRYPTPROTECT_LOCAL_MACHINE == 0
    assert V._drapeaux_protection(True) & V.CRYPTPROTECT_LOCAL_MACHINE


def test_dpapi_entropie_constante_non_vide():
    assert isinstance(V.ENTROPIE_DPAPI, bytes) and len(V.ENTROPIE_DPAPI) >= 16


@_WIN
def test_dpapi_nouvelle_ecriture_porte_l_entropie():
    """Positif : un blob scelle AVEC l'entropie se relit par _unprotect ; NEGATIF : sans entropie (ou
    mauvaise), DPAPI refuse."""
    blob = V._protect(_TEMOIN, portee_machine=True, entropie=V.ENTROPIE_DPAPI)
    assert V._unprotect(blob) == _TEMOIN
    with pytest.raises(OSError):
        V._dpapi_dechiffrer(blob, None)
    with pytest.raises(OSError):
        V._dpapi_dechiffrer(blob, b"mauvaise-entropie-nr-c5a")
    assert V._dpapi_dechiffrer(blob, V.ENTROPIE_DPAPI) == _TEMOIN


@_WIN
def test_dpapi_compatibilite_blob_ancien_machine_sans_entropie():
    """Compat ascendante : un blob scelle a l'ANCIENNE (machine, sans entropie) reste lisible."""
    ancien = V._protect(_TEMOIN, portee_machine=True, entropie=None)
    assert _flags_du_blob(ancien) & V.CRYPTPROTECT_LOCAL_MACHINE  # c'est bien un blob portee machine
    assert V._unprotect(ancien) == _TEMOIN
    # Meme chemin que la membrane vivante relisant un original historique.
    enc = "ENC:" + base64.b64encode(ancien).decode("ascii")
    assert M.SovereignMembrane._dec_original(enc) == _TEMOIN.decode("utf-8")


@_WIN
def test_dpapi_original_membrane_scelle_portee_machine_avec_entropie(monkeypatch):
    """Positif au point d'entree reel `_enc_original` : portee MACHINE (relisible par les comptes de bac qui
    servent la meme mission ; la portee utilisateur y echoue en err 2, mesure 17/12) ET entropie (refus sans
    entropie) ; relu par `_dec_original`."""
    appels = []
    vrai = V._protect

    def _espion(plain, portee_machine=True, **kw):
        appels.append(portee_machine)
        return vrai(plain, portee_machine=portee_machine, **kw)

    monkeypatch.setattr(V, "_protect", _espion)
    enc = M.SovereignMembrane._enc_original("localhost")
    assert appels == [True]
    assert enc.startswith("ENC:AEAD1:")
    parts = enc[len("ENC:AEAD1:"):].split(":")
    assert len(parts) == 3
    blob = base64.b64decode(parts[1])
    assert _flags_du_blob(blob) & V.CRYPTPROTECT_LOCAL_MACHINE
    with pytest.raises(OSError):
        V._dpapi_dechiffrer(blob, None)
    assert M.SovereignMembrane._dec_original(enc) == "localhost"


# ── MEM-TOKEN-001 ─────────────────────────────────────────────────────────────

_JETON = re.compile(r"^SRV_([A-Z_]+)_([0-9A-F]{32})$")


def test_token_128_bits_aleatoire_et_unique_en_base(tmp_path, faux_coffre):
    m = _membrane(tmp_path)
    alias = [m._make_alias(f"10.0.{i // 250}.{i % 250}", "IP") for i in range(300)]
    for a in alias:
        assert _JETON.match(a), a
    assert len(set(alias)) == len(alias)
    with closing(sqlite3.connect(tmp_path / "membrane.db")) as conn:
        en_base = [r[0] for r in conn.execute("SELECT alias FROM alias_map")]
        # Contrainte d'unicite en base pour les jetons neufs : un doublon force est refuse.
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO alias_map (mission_id,original,alias,category) VALUES (?,?,?,?)",
                         ("nr_c5a", "ENC:autre", alias[0], "IP"))
    assert len(en_base) == len(set(en_base)) == 300


def test_token_non_deterministe_aucune_derivation_hmac(tmp_path, faux_coffre):
    """Negatif : meme original + meme cle HMAC dans deux bases vierges => deux jetons differents,
    et aucun n'est le HMAC historique."""
    a1 = _membrane(tmp_path / "a")._make_alias("localhost", "IP")
    a2 = _membrane(tmp_path / "b")._make_alias("localhost", "IP")
    assert a1 != a2
    sig = hmac.new(b"k" * 32, b"localhost", hashlib.sha256).hexdigest().upper()
    assert sig[:12] not in a1 and sig[:12] not in a2


def test_token_stable_pour_le_meme_original_dans_la_mission(tmp_path, faux_coffre):
    m = _membrane(tmp_path)
    a = m._make_alias("localhost", "IP")
    assert m._make_alias("localhost", "IP") == a
    # Rechargement depuis la base : le meme jeton est retrouve.
    assert _membrane(tmp_path)._make_alias("localhost", "IP") == a


def test_token_secret_non_restituable_aleatoire_et_stable_en_session(tmp_path, faux_coffre):
    m = _membrane(tmp_path)
    s = "s" + "k-" + "Q" * 40
    a = m._make_alias(s, "SECRET")
    assert _JETON.match(a), a
    assert m._make_alias(s, "SECRET") == a
    assert _membrane(tmp_path / "autre")._make_alias(s, "SECRET") != a


def test_token_alias_ancien_12hex_reste_resolu(tmp_path, faux_coffre):
    """Compat ascendante : une ligne existante avec un alias HMAC 12 hex est restituee par unwrap,
    et `_make_alias` sur ce meme original rend l'ANCIEN alias (pas de nouveau jeton)."""
    _membrane(tmp_path)  # cree le schema
    ancien = "SRV_IP_0123456789AB"
    enc = "ENC:" + base64.b64encode(b"CIPHER:localhost").decode("ascii")
    with closing(sqlite3.connect(tmp_path / "membrane.db")) as conn:
        conn.execute("INSERT INTO alias_map (mission_id,original,alias,category) VALUES (?,?,?,?)",
                     ("nr_c5a", enc, ancien, "IP"))
        conn.commit()
    m = _membrane(tmp_path)
    assert m.unwrap(f"cible {ancien}") == "cible localhost"
    assert m._make_alias("localhost", "IP") == ancien


def test_token_doublons_historiques_n_empechent_pas_l_ouverture(tmp_path, faux_coffre):
    """Une base vivante peut porter le MEME alias 12 hex sur deux lignes (blob DPAPI randomise,
    PK sur l'original chiffre) : l'index d'unicite ne doit jamais faire echouer _init_db."""
    _membrane(tmp_path)
    with closing(sqlite3.connect(tmp_path / "membrane.db")) as conn:
        for blob in (b"CIPHER:localhost", b"CIPHER:localhost "):
            conn.execute("INSERT INTO alias_map (mission_id,original,alias,category) VALUES (?,?,?,?)",
                         ("nr_c5a", "ENC:" + base64.b64encode(blob).decode("ascii"), "SRV_IP_ABCDEF012345", "IP"))
        conn.commit()
    m = _membrane(tmp_path)
    assert "localhost" in m.unwrap("SRV_IP_ABCDEF012345")
