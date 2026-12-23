"""NR P0 membrane (MEM-CRYPTO-001, MEM-EGRESS-001, MEM-EGRESS-002, MEM-RESTORE-001).

Chaque exigence est couverte en positif ET en négatif, sans toucher à la vraie base
`membrane.db`, ni au vrai coffre DPAPI, ni à `RAGEngine`.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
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
from nokido_agent.app import forge_mcp_registry as REG  # noqa: E402
from nokido_agent.app import forge_semantic_firewall as FW  # noqa: E402
from nokido_agent.app import forge_sovereign_membrane as M  # noqa: E402

pytestmark = pytest.mark.timeout(60)


def _faux_jeton_github() -> str:
    return "gh" + "p_" + "".join(chr(97 + (i % 26)) for i in range(36))


def _faux_jeton_openai() -> str:
    return "s" + "k-" + "".join(chr(65 + (i % 26)) for i in range(36))


def _faux_webhook() -> str:
    return "https://" + "webhook.site/nr-p0-temoin"


@pytest.fixture(autouse=True)
def _isoler_sujets_prives(monkeypatch):
    """Évite toute lecture de config/sujets_prives.txt réelle pendant le NR."""
    monkeypatch.setattr(
        M,
        "_lire_sujets",
        lambda: {"chemins": [], "mots": [], "caviarder": [], "retirer": [], "erreurs": []},
    )
    monkeypatch.setattr(M, "_cle_sujets", lambda: object())
    M._CACHE_SUJETS.update(cle=None, valeur=None)
    yield
    M._CACHE_SUJETS.update(cle=None, valeur=None)


@pytest.fixture
def faux_coffre_ok(monkeypatch, tmp_path):
    """Faux DPAPI déterministe et répertoire de persistance isolé sous tmp_path."""
    persist = tmp_path / "persist"
    persist.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("LAFORGE_PERSIST_DIR", str(persist))
    monkeypatch.setattr(V, "_protect", lambda b, portee_machine=True, **_k: b"CIPHER:" + b)

    def _unprotect(blob: bytes) -> bytes:
        if not blob.startswith(b"CIPHER:"):
            raise OSError("blob invalide")
        return blob[len(b"CIPHER:"):]

    monkeypatch.setattr(V, "_unprotect", _unprotect)
    return persist


@pytest.fixture
def faux_coffre_hs(monkeypatch, tmp_path):
    """Coffre DPAPI en panne totale + persistance isolée sous tmp_path."""
    persist = tmp_path / "persist"
    persist.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("LAFORGE_PERSIST_DIR", str(persist))

    def _panne_enc(*_a, **_k):
        raise OSError("DPAPI indisponible")

    def _panne_dec(*_a, **_k):
        raise OSError("DPAPI dechiffrement indisponible")

    monkeypatch.setattr(V, "_protect", _panne_enc)
    monkeypatch.setattr(V, "_unprotect", _panne_dec)
    return persist


def _membrane(tmp_path, mission: str = "nr_p0") -> M.SovereignMembrane:
    return M.SovereignMembrane(
        mission_id=mission,
        db_path=str(tmp_path / "membrane.db"),
        hmac_secret=b"k" * 32,
    )


def _dispatch_registry(tmp_path, monkeypatch, handler):
    """Instancie ToolRegistry sans toucher à embeddings.db ni aux gardes externes."""
    from nokido_agent.app import forge_access_switches as SW
    from nokido_agent.app import forge_corrigibility as CG
    from nokido_agent.app import forge_intention_gate as IG
    from nokido_agent.app import forge_mcp_rbac as RBAC
    from nokido_agent.app import forge_promcp_profiler as PROF

    monkeypatch.setattr(REG, "evaluate_intent", lambda *_a, **_k: {"status": "safe"})
    monkeypatch.setattr(RBAC, "check_tool_capability", lambda *a, **k: (True, "ok"))
    monkeypatch.setattr(CG, "corrigibility_gate", lambda *a, **k: (True, "ok"))
    monkeypatch.setattr(IG, "gate_tool_call", lambda *a, **k: (True, "ok"))
    monkeypatch.setattr(SW, "check_access", lambda *a, **k: (True, "ok"))
    monkeypatch.setattr(PROF, "record", lambda *a, **k: None)

    class _Bus:
        def publish(self, *a, **k):
            return "evt_nr_p0"

    reg = object.__new__(REG.ToolRegistry)
    reg.root = tmp_path
    reg._unicode_meta_clean = {"whoami"}
    reg._event_bus = _Bus()
    reg._archive_long_args = lambda args, agent, name: args
    reg.handle_whoami = handler
    return reg


# ── 1. MEM-CRYPTO-001 — jamais d'original en clair ────────────────────────────


def test_crypto_coffre_ok_chiffre_en_base_et_wal_et_restitue(tmp_path, faux_coffre_ok):
    """Positif : coffre sain -> blob chiffré != original en SQLite et JSONL, restitution OK."""
    m = _membrane(tmp_path, "crypto_ok")
    ip = "localhost"
    wrapped = m.wrap(f"cible {ip}", reversible=True)
    assert ip not in wrapped.content

    with closing(sqlite3.connect(tmp_path / "membrane.db")) as conn:
        rows = conn.execute("SELECT original, alias FROM alias_map").fetchall()
    assert len(rows) == 1
    orig_db, alias = rows[0]
    assert orig_db.startswith("ENC:")
    assert orig_db != ip
    assert ip not in orig_db

    wal = faux_coffre_ok / "vault_wal.jsonl"
    assert wal.exists()
    lignes = [json.loads(line) for line in wal.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lignes) == 1
    assert lignes[0]["real"].startswith("ENC:")
    assert ip not in lignes[0]["real"]
    assert lignes[0]["alias"] == alias

    # Rechargement depuis disque -> déchiffrement et restitution intacts.
    m2 = _membrane(tmp_path, "crypto_ok")
    assert m2.unwrap(wrapped.content) == f"cible {ip}"


def test_crypto_coffre_en_echec_leve_et_zero_ecriture(tmp_path, faux_coffre_hs, monkeypatch):
    """Négatif : coffre HS -> CoffreIndisponible, zéro écriture SQLite/JSONL, cloud fermé."""
    m = _membrane(tmp_path, "crypto_ko")
    ip = "localhost"

    with pytest.raises(M.CoffreIndisponible):
        m.wrap(f"cible {ip}", reversible=True)

    # reversible=False : l'IP passe par NoiseGuardian, qui ne persiste aucun original (_apply_guardian) ;
    # MEM-CRYPTO-001 porte sur la persistance : pas de coffre requis, mais jamais l'IP en clair dans la sortie.
    res_nr = m.wrap(f"cible {ip}", reversible=False)
    assert ip not in res_nr.content

    with pytest.raises(M.CoffreIndisponible):
        m.wrap_objet({"host": ip})

    assert m._alias_cache == {}
    assert m._reverse_cache == {}

    with closing(sqlite3.connect(tmp_path / "membrane.db")) as conn:
        count = conn.execute("SELECT COUNT(*) FROM alias_map").fetchone()[0]
    assert count == 0

    wal = faux_coffre_hs / "vault_wal.jsonl"
    assert not wal.exists() or wal.read_text(encoding="utf-8").strip() == ""

    # L'envoi cloud par preparer_pour_cloud échoue fermé (retourne None).
    monkeypatch.setattr(
        M.SovereignMembrane,
        "for_mission",
        classmethod(lambda cls, mid, **k: _membrane(tmp_path, mid)),
    )
    docs = [{"domain": "ext_repo", "content": f"serveur {ip}"}]
    assert M.preparer_pour_cloud(f"ping {ip}", docs, [f"serveur {ip}"]) is None


def test_crypto_dechiffrement_en_echec_refuse_sans_rendre_le_blob(tmp_path, faux_coffre_hs):
    """Négatif : échec de déchiffrement -> DechiffrementImpossible, jamais le blob ENC:."""
    blob = "ENC:" + base64.b64encode(b"donnees_chiffrees_corrompues").decode("ascii")
    with pytest.raises(M.DechiffrementImpossible):
        M.SovereignMembrane._dec_original(blob)

    # Aussi si une ligne ENC: est déjà en base quand le coffre est HS.
    with closing(sqlite3.connect(tmp_path / "membrane.db")) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS alias_map "
            "(mission_id TEXT NOT NULL, original TEXT NOT NULL, alias TEXT NOT NULL, "
            "category TEXT NOT NULL, created_ts TEXT DEFAULT CURRENT_TIMESTAMP, "
            "PRIMARY KEY (mission_id, original))"
        )
        conn.execute(
            "INSERT INTO alias_map (mission_id, original, alias, category) VALUES (?,?,?,?)",
            ("crypto_dec_ko", blob, "SRV_IP_INTERNAL_112233445566", "IP_INTERNAL"),
        )
        conn.commit()

    with pytest.raises(M.CoffreIndisponible):
        _membrane(tmp_path, "crypto_dec_ko")


def test_crypto_historique_en_clair_detecte_sans_migration_ni_fuite_log(tmp_path, faux_coffre_hs, caplog):
    """Historique déjà en clair : non migré (coffre même HS), détecté + compteur + log INFO sans valeur."""
    db_file = tmp_path / "membrane.db"
    valeur_historique = "localhost"
    with closing(sqlite3.connect(db_file)) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS alias_map "
            "(mission_id TEXT NOT NULL, original TEXT NOT NULL, alias TEXT NOT NULL, "
            "category TEXT NOT NULL, created_ts TEXT DEFAULT CURRENT_TIMESTAMP, "
            "PRIMARY KEY (mission_id, original))"
        )
        conn.execute(
            "INSERT INTO alias_map (mission_id, original, alias, category) VALUES (?,?,?,?)",
            ("hist_clair", valeur_historique, "SRV_IP_INTERNAL_AABBCCDDEEFF", "IP_INTERNAL"),
        )
        conn.commit()

    with caplog.at_level(logging.INFO, logger=M.logger.name):
        m = _membrane(tmp_path, "hist_clair")

    # Aucune migration : la colonne reste inchangée en base.
    with closing(sqlite3.connect(db_file)) as conn:
        orig_apres = conn.execute(
            "SELECT original FROM alias_map WHERE mission_id=?", ("hist_clair",)
        ).fetchone()[0]
    assert orig_apres == valeur_historique
    assert m._plaintext_detected_count == 1
    assert any(
        r.levelno == logging.INFO and "en clair" in r.getMessage() and "1" in r.getMessage()
        for r in caplog.records
    )
    assert valeur_historique not in caplog.text


# ── 2. MEM-EGRESS-001 — sorties structurées filtrées ──────────────────────────


def test_egress_sortie_structuree_filtree_recursivement(tmp_path, monkeypatch):
    """Positif : dict/list/tuple imbriqués (valeurs ET clés str) rédigés, scalaires préservés."""
    jeton = _faux_jeton_github()
    cle_api = _faux_jeton_openai()

    async def _handler(_args, _agent, _ring):
        return {
            "meta": {"ok": True, "flag": False, "count": 42, "ratio": 1.25, "vide": None},
            "items": [
                {"token": f"AUTH={jeton}", "ip": "localhost"},
                (f"api={cle_api}", 7, True),
            ],
            f"cle_{jeton}": "donnee_associee",
        }

    reg = _dispatch_registry(tmp_path, monkeypatch, _handler)
    res = asyncio.run(reg.dispatch("whoami", {}, agent="CLAUDE", ring=0))

    assert isinstance(res, dict)
    assert isinstance(res["items"], list)
    assert isinstance(res["items"][1], tuple)

    serial = json.dumps(res, ensure_ascii=False)
    assert jeton not in serial
    assert cle_api not in serial
    assert "localhost" not in serial
    assert "donnee_associee" in res.values()

    assert res["meta"]["ok"] is True and type(res["meta"]["ok"]) is bool
    assert res["meta"]["flag"] is False and type(res["meta"]["flag"]) is bool
    assert res["meta"]["count"] == 42 and type(res["meta"]["count"]) is int
    assert res["meta"]["ratio"] == 1.25 and type(res["meta"]["ratio"]) is float
    assert res["meta"]["vide"] is None
    assert res["items"][1][1] == 7 and type(res["items"][1][1]) is int
    assert res["items"][1][2] is True and type(res["items"][1][2]) is bool


def test_egress_sortie_structuree_saine_preservee(tmp_path, monkeypatch):
    """Négatif faux-positif : structure saine sans secret restituée à l'identique."""
    attendu = {"liste": [{"nom": "alpha", "n": 3, "actif": True}], "paire": ("ok", False)}

    async def _handler(_args, _agent, _ring):
        return {"liste": [{"nom": "alpha", "n": 3, "actif": True}], "paire": ("ok", False)}

    reg = _dispatch_registry(tmp_path, monkeypatch, _handler)
    res = asyncio.run(reg.dispatch("whoami", {}, agent="CLAUDE", ring=0))
    assert res == attendu
    assert isinstance(res["paire"], tuple)


# ── 3. MEM-EGRESS-002 — filtre en panne = rien ne sort ────────────────────────


def test_egress_filtre_en_panne_fail_closed_str_et_dict(tmp_path, monkeypatch, caplog):
    """Négatif : redact_tool_output qui lève -> ERR_FILTRE_SORTIE, jamais le brut, log ERROR."""
    def _casse(*_a, **_k):
        raise RuntimeError("panne simulee du redacteur")

    monkeypatch.setattr(FW, "redact_tool_output", _casse)

    brut_str = "donnee_brute_confidentielle_str"

    async def _handler_str(_args, _agent, _ring):
        return brut_str

    reg = _dispatch_registry(tmp_path, monkeypatch, _handler_str)
    with caplog.at_level(logging.ERROR):
        res_str = asyncio.run(reg.dispatch("whoami", {}, agent="CLAUDE", ring=0))

    assert isinstance(res_str, str)
    assert res_str.startswith("ERR_FILTRE_SORTIE:")
    assert "whoami" in res_str
    assert brut_str not in res_str
    assert any(r.levelno == logging.ERROR and "whoami" in r.getMessage() for r in caplog.records)

    brut_dict = {"secret_brut": "valeur_interne_non_filtree"}

    async def _handler_dict(_args, _agent, _ring):
        return brut_dict

    reg2 = _dispatch_registry(tmp_path, monkeypatch, _handler_dict)
    res_dict = asyncio.run(reg2.dispatch("whoami", {}, agent="CLAUDE", ring=0))
    assert isinstance(res_dict, str)
    assert res_dict.startswith("ERR_FILTRE_SORTIE:")
    assert "valeur_interne_non_filtree" not in res_dict


def test_egress_filtre_sain_laisse_sortir_contenu_propre(tmp_path, monkeypatch):
    """Positif : quand le filtre est opérationnel, une sortie saine sort normalement."""
    async def _handler(_args, _agent, _ring):
        return "sortie_propre_ok"

    reg = _dispatch_registry(tmp_path, monkeypatch, _handler)
    res = asyncio.run(reg.dispatch("whoami", {}, agent="CLAUDE", ring=0))
    assert res == "sortie_propre_ok"


# ── 4. MEM-RESTORE-001 — un secret ne se restitue jamais ─────────────────────


def test_restore_secret_jamais_restitue_ni_persiste_et_non_secret_restitue(tmp_path, faux_coffre_ok):
    """Négatif secret + Positif non-secret : SECRET/EXFIL_WEBHOOK gardent l'alias ; IP restituée."""
    m = _membrane(tmp_path, "restore_nr")
    jeton = _faux_jeton_github()
    hook = _faux_webhook()
    ip = "localhost"
    texte = f"hote={ip} token={jeton} hook={hook}"

    wrapped = m.wrap(texte, reversible=True)
    assert ip not in wrapped.content
    assert jeton not in wrapped.content
    assert hook not in wrapped.content

    # Les secrets ne sont ni dans alias_map mémoire, ni dans _reverse_cache, ni en SQLite/JSONL.
    assert jeton not in wrapped.alias_map and hook not in wrapped.alias_map
    assert ip in wrapped.alias_map
    assert jeton not in m._reverse_cache.values()
    assert hook not in m._reverse_cache.values()

    with closing(sqlite3.connect(tmp_path / "membrane.db")) as conn:
        cats = [r[0] for r in conn.execute("SELECT category FROM alias_map").fetchall()]
    assert "SECRET" not in cats and "EXFIL_WEBHOOK" not in cats

    wal_txt = (faux_coffre_ok / "vault_wal.jsonl").read_text(encoding="utf-8")
    assert "SRV_SECRET_" not in wal_txt and "SRV_EXFIL_WEBHOOK_" not in wal_txt

    # Restitution : l'IP revient, les alias de secrets restent sous forme d'alias.
    restored = m.unwrap(wrapped.content)
    assert ip in restored
    assert jeton not in restored
    assert hook not in restored
    assert "SRV_SECRET_" in restored
    assert "SRV_EXFIL_WEBHOOK_" in restored

    # Défense en profondeur : même si un alias secret était injecté en _reverse_cache, _restituer_texte refuse.
    m._reverse_cache["SRV_SECRET_AABBCCDDEEFF"] = "secret_injecte_en_cache"
    res_def = m.unwrap("fuite SRV_SECRET_AABBCCDDEEFF et " + wrapped.alias_map[ip])
    assert "secret_injecte_en_cache" not in res_def
    assert "SRV_SECRET_AABBCCDDEEFF" in res_def
    assert ip in res_def


def test_restore_source_unique_never_restore_labels(monkeypatch):
    """Une seule source : _never_restore_labels suit forge_semantic_firewall._NEVER_RESTORE_LABELS."""
    assert M._never_restore_labels() == frozenset(FW._NEVER_RESTORE_LABELS)
    monkeypatch.setattr(FW, "_NEVER_RESTORE_LABELS", {"SECRET", "CUSTOM_TEST_LABEL"})
    assert M._never_restore_labels() == frozenset({"SECRET", "CUSTOM_TEST_LABEL"})
