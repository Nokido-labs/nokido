from __future__ import annotations

import json
import logging
import os
import sys

import pytest

from app import forge_coffre_cloisonne as CC
from app import forge_secrets as FS


@pytest.fixture(autouse=True)
def _isoler_sources_coffre(monkeypatch):
    """Isole totalement les sources reelles de secrets pendant ce module NR."""
    monkeypatch.setattr(FS, "_machine_vault", lambda _k: None)
    monkeypatch.setattr(FS, "_wcm", lambda _k: None)
    monkeypatch.setattr(FS, "_dotenv", lambda _k: None)
    monkeypatch.setattr(FS, "_coffre_reserve", lambda _k: None)
    monkeypatch.setattr(FS, "_coffre_test", lambda _k: None)
    monkeypatch.setattr(FS, "_cache", {})
    monkeypatch.setattr(FS, "_cache_miss", set())
    monkeypatch.setattr(FS, "_CACHE_TS", {})
    monkeypatch.setattr(FS, "_MISS_TS", {})
    monkeypatch.setattr(FS, "_SOURCE_DU_CACHE", {})
    monkeypatch.setattr(FS, "_ETAT_COFFRE_RESERVE", {})
    monkeypatch.setattr(FS, "_DEJA_JOURNALISE", set())
    monkeypatch.setattr(FS, "_OBSERVE", {})
    monkeypatch.setattr(FS, "OBSERVES_CLOISONNEMENT", [])

    for mod_name in ("app.forge_machine_vault", "nokido_agent.app.forge_machine_vault"):
        mod = sys.modules.get(mod_name)
        if mod is not None:
            monkeypatch.setattr(mod, "vault_get", lambda _k: None, raising=False)
            monkeypatch.setattr(mod, "reserve_lire", lambda _k: (None, "ABSENT"), raising=False)

    cles_env = (
        "FORGE_MCP_TOKEN",
        "LAFORGE_ADMIN_TOKEN",
        "LAFORGE_SUPERVISOR_TOKEN",
        "GITHUB_TOKEN",
        "GROQ_API_KEY",
        "LAFORGE_DOTENV_MODE",
    )
    for k in list(os.environ):
        if k.startswith(("VAULT_", "COFFRE_", "FORGE_TOKEN_", "NOKIDO_COFFRE_TEST")) or k in cles_env:
            monkeypatch.delenv(k, raising=False)

    try:
        yield
    finally:
        monkeypatch.undo()


def _setup_bac(monkeypatch, tmp_path, compte: str = "LaForgeSbxOffline", principal=None):
    journal = tmp_path / "obs.jsonl"
    bloquant = tmp_path / "coffre_bloquant.json"
    monkeypatch.setattr(FS, "_JOURNAL_OBSERVATIONS", journal)
    monkeypatch.setattr(FS, "_COFFRE_BLOQUANT", bloquant)
    monkeypatch.setattr(FS, "_compte_du_jeton", lambda: compte)
    monkeypatch.setattr(FS, "_principal_exempte", lambda: principal)
    monkeypatch.setenv("NOKIDO_COMPTES_BAC", "LaForgeSbxOffline,LaForgeSbxOnline")
    return journal, bloquant


def _verifier_factice(cle: str, attendu: str) -> None:
    if FS.get_secret(cle) != attendu:
        source = FS.observees().get(cle, {}).get("source")
        pytest.fail("valeur non factice pour %s, source=%s" % (cle, source))


def test_genres_sains_et_classification(caplog):
    assert CC.GENRES_SAIN == frozenset({"identite", "signature_push", "fournisseur", "autre"})

    assert CC.genre_secret("FORGE_TOKEN_CLAUDE") == "identite"
    assert CC.genre_secret("FORGE_MCP_TOKEN") == "identite"
    assert CC.genre_secret("LAFORGE_ADMIN_TOKEN") == "identite"
    assert CC.genre_secret("LAFORGE_SUPERVISOR_TOKEN") == "identite"

    assert CC.genre_secret("GITHUB_TOKEN") == "signature_push"
    assert CC.genre_secret("CODEBERG_TOKEN") == "signature_push"
    assert CC.genre_secret("GITLAB_TOKEN") == "signature_push"
    assert CC.genre_secret("NOKIDO_AGENT_APP_PRIVATE_KEY") == "signature_push"

    assert CC.genre_secret("GROQ_API_KEY") == "fournisseur"
    assert CC.genre_secret("GEMINI_API_KEY_2") == "fournisseur"
    assert CC.genre_secret("OPENROUTER_API_KEY_5") == "fournisseur"
    assert CC.genre_secret("HF_TOKEN") == "fournisseur"
    assert CC.genre_secret("GITHUB_MODELS_TOKEN") == "fournisseur"
    assert CC.genre_secret("TAVILY_API_KEY") == "fournisseur"

    assert CC.genre_secret("MCP_DEV_SECRET") == "autre"
    assert CC.genre_secret("LAFORGE_JWT_SECRET") == "autre"

    with caplog.at_level(logging.WARNING, logger="forge.coffre_cloisonne"):
        norm = CC.normaliser_genre("genre_inconnu_xyz")
    assert norm == "autre"
    assert any("genre_inconnu_xyz" in rec.message for rec in caplog.records)


def test_interrupteur_absent_aucun_refus(monkeypatch, tmp_path):
    journal, _bloquant = _setup_bac(monkeypatch, tmp_path)
    monkeypatch.setenv("FORGE_TOKEN_CLAUDE", "factice-id")  # gitleaks:allow
    monkeypatch.setenv("GITHUB_TOKEN", "factice-gh")  # gitleaks:allow
    monkeypatch.setenv("GROQ_API_KEY", "factice-llm")  # gitleaks:allow

    _verifier_factice("FORGE_TOKEN_CLAUDE", "factice-id")
    _verifier_factice("GITHUB_TOKEN", "factice-gh")
    _verifier_factice("GROQ_API_KEY", "factice-llm")

    lignes = [json.loads(l) for l in journal.read_text(encoding="utf-8").splitlines() if l.strip()]
    par_cle = {r["cle"]: r for r in lignes}
    assert par_cle["FORGE_TOKEN_CLAUDE"]["genre"] == "identite"
    assert par_cle["FORGE_TOKEN_CLAUDE"]["raison"] == "aurait_refuse:bac_ring_le_3"
    assert par_cle["FORGE_TOKEN_CLAUDE"]["interrupteur"] == "absent"
    assert par_cle["GITHUB_TOKEN"]["genre"] == "signature_push"
    assert par_cle["GITHUB_TOKEN"]["raison"] == "aurait_refuse:bac_ring_le_3"


def test_interrupteur_absent_dit_une_seule_fois(monkeypatch, tmp_path, caplog):
    """02/12 : l'interrupteur est absent partout tant que l'owner ne l'a pas pose ; « interrupteur absent » partait
    a CHAQUE get_secret. Il se dit une fois par process et par etat."""
    _setup_bac(monkeypatch, tmp_path)
    monkeypatch.setattr(FS, "_lire_interrupteur_bloquant", lambda: (None, "absent"))
    monkeypatch.setattr(FS, "_INTERRUPTEUR_DIT", {})
    with caplog.at_level(logging.INFO, logger="forge.secrets"):
        for _ in range(3):
            FS.observer_lecture_cloisonnee("FORGE_TOKEN_CLAUDE")
    assert sum("interrupteur absent" in r.getMessage() for r in caplog.records) == 1


def test_interrupteur_illisible_observation_dite(monkeypatch, tmp_path, caplog):
    journal, bloquant = _setup_bac(monkeypatch, tmp_path)
    bloquant.write_text("{json-corrompu", encoding="utf-8")
    monkeypatch.setenv("GROQ_API_KEY", "factice-llm")

    with caplog.at_level(logging.WARNING, logger="forge.secrets"):
        _verifier_factice("GROQ_API_KEY", "factice-llm")
    assert any("illisible" in rec.message for rec in caplog.records)

    lignes = [json.loads(l) for l in journal.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert any(r["cle"] == "GROQ_API_KEY" and r.get("interrupteur") == "illisible" for r in lignes)


def test_interrupteur_identite_bloque_bac_et_sert_hote_et_exempte(monkeypatch, tmp_path):
    journal, bloquant = _setup_bac(monkeypatch, tmp_path, compte="LaForgeSbxOffline", principal=None)
    bloquant.write_text(json.dumps({"genres": ["identite"]}), encoding="utf-8")
    monkeypatch.setenv("FORGE_TOKEN_CLAUDE", "factice-id")
    monkeypatch.setenv("LAFORGE_ADMIN_TOKEN", "factice-adm")
    monkeypatch.setenv("GROQ_API_KEY", "factice-llm")

    with pytest.raises(PermissionError, match="BLOQUE"):
        FS.get_secret("FORGE_TOKEN_CLAUDE")
    with pytest.raises(PermissionError, match="BLOQUE"):
        FS.get_secret("LAFORGE_ADMIN_TOKEN")

    obs = FS.observees()
    assert obs["FORGE_TOKEN_CLAUDE"]["issue"] == "BLOQUE"
    assert obs["LAFORGE_ADMIN_TOKEN"]["issue"] == "BLOQUE"

    # Un genre non liste reste servi depuis le bac
    _verifier_factice("GROQ_API_KEY", "factice-llm")

    # Hote (hors bac) reste servi
    monkeypatch.setattr(FS, "_compte_du_jeton", lambda: "user")
    _verifier_factice("FORGE_TOKEN_CLAUDE", "factice-id")

    # Principal exempte (ex: NokidoMCP) reste servi meme sous compte bac
    monkeypatch.setattr(FS, "_compte_du_jeton", lambda: "LaForgeSbxOffline")
    monkeypatch.setattr(FS, "_principal_exempte", lambda: "NokidoMCP")
    _verifier_factice("FORGE_TOKEN_CLAUDE", "factice-id")

    lignes = [json.loads(l) for l in journal.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert any(r["cle"] == "FORGE_TOKEN_CLAUDE" and r["genre"] == "identite" and r["raison"].startswith("bloque:") for r in lignes)


def test_decompte_dit_les_lignes_illisibles(monkeypatch, tmp_path, caplog):
    """02/12 (gate recidive) : une ligne corrompue du journal etait sautee sans trace ; le decompte doit le dire."""
    journal = tmp_path / "obs.jsonl"
    journal.write_text('{"cle": "GITHUB_TOKEN", "module": "m", "compte": "c"}\npas du json\n', encoding="utf-8")
    monkeypatch.setattr(FS, "_JOURNAL_OBSERVATIONS", journal)
    with caplog.at_level(logging.WARNING, logger="forge.secrets"):
        comptes = FS._compter_observations_cloisonnement()
    assert comptes["signature_push"]["m"]["c"] == 1
    assert any("1 ligne(s) illisible(s)" in r.getMessage() for r in caplog.records)


def test_etat_journal_reserves_compte_genre_module_compte(monkeypatch, tmp_path):
    journal, _bloquant = _setup_bac(monkeypatch, tmp_path, compte="LaForgeSbxOnline")
    monkeypatch.setenv("FORGE_TOKEN_SERVICES", "factice-srv")
    monkeypatch.setenv("GITHUB_TOKEN", "factice-gh")
    FS.get_secret("FORGE_TOKEN_SERVICES")
    FS.get_secret("GITHUB_TOKEN")

    etat = FS.etat_journal_reserves()
    assert etat["observations_chemin"] == str(journal)
    par_gmc = etat["par_genre_module_compte"]
    assert "identite" in par_gmc
    assert "signature_push" in par_gmc
    mod_id = next(iter(par_gmc["identite"]))
    assert par_gmc["identite"][mod_id]["LaForgeSbxOnline"] >= 1
    mod_sig = next(iter(par_gmc["signature_push"]))
    assert par_gmc["signature_push"][mod_sig]["LaForgeSbxOnline"] >= 1


def test_echec_secret_different_n_imprime_pas_valeur(monkeypatch, tmp_path, capsys):
    _setup_bac(monkeypatch, tmp_path)
    monkeypatch.setenv("GROQ_API_KEY", "factice-secret-marqueur-42")  # gitleaks:allow

    with pytest.raises(pytest.fail.Exception) as exc_info:
        _verifier_factice("GROQ_API_KEY", "attendu-different")

    captured = capsys.readouterr()
    msg = str(exc_info.value)
    assert "valeur non factice" in msg
    assert "factice-secret" not in msg
    assert "factice-secret" not in captured.out
    assert "factice-secret" not in captured.err
