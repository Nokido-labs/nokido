# -*- coding: utf-8 -*-
"""NR : Nokido.env ne sert plus de SECRET, seulement des reglages (decision owner du 2026-11-13).

Mesure prealable sur le compte owner : 25 cles au coffre machine, aucun vrai secret servi par
Nokido.env seul. Tests ecrits par AGY (tache 8f798b8d), repris a la relecture : chemin reel
`get_secret`, sources simulees, faux fichier sous tmp_path, jamais de vraie valeur. Les lignes
du faux fichier sont assemblees par `_ligne` (aucune forme nom=valeur litterale dans le depot).
"""
from __future__ import annotations

import importlib
import json

import pytest

FS = "nokido_agent.app.forge_secrets"
NOM = "GROQ_API_KEY"


def _ligne(nom: str, valeur: str) -> str:
    return "%s=%s\n" % (nom, valeur)


@pytest.fixture
def fs(tmp_path, monkeypatch):
    s = importlib.import_module(FS)
    faux_env = tmp_path / "Nokido.env"
    faux_env.write_text("", encoding="utf-8")
    monkeypatch.setattr(s, "ENV_PATH", faux_env)
    monkeypatch.setattr(s, "_JOURNAL_OBSERVATIONS", tmp_path / "journal_obs.jsonl")
    monkeypatch.setattr(s, "_JOURNAL_RESERVES", tmp_path / "journal_res.jsonl")
    s._vider_observations()
    s.invalidate_cache()
    sources = {"coffre_reserve": {}, "coffre": {}, "wcm": {}}
    monkeypatch.setattr(s, "_coffre_reserve", lambda k: sources["coffre_reserve"].get(k))
    monkeypatch.setattr(s, "_machine_vault", lambda k: sources["coffre"].get(k))
    monkeypatch.setattr(s, "_wcm", lambda k: sources["wcm"].get(k))
    for k in (NOM, "LAFORGE_UN_REGLAGE", "LAFORGE_DOTENV_MODE"):
        monkeypatch.delenv(k, raising=False)
    yield s, faux_env, sources
    s._vider_observations()
    s.invalidate_cache()


def test_1_secret_dans_env_seul_non_servi_et_message(fs):
    """Nom SECRET present seulement dans le faux fichier : non servi, meme issue qu'un secret
    absent, et le message dit « présent dans Nokido.env, non servi »."""
    s, faux_env, _sources = fs
    faux_env.write_text(_ligne(NOM, "valeur_factice_12345"), encoding="utf-8")
    assert s.get_secret(NOM) is None
    assert s.observees()[NOM]["issue"] == "ABSENT"
    with pytest.raises(ValueError) as excinfo:
        s.get_secret(NOM, required=True)
    msg = str(excinfo.value)
    assert "présent dans Nokido.env, non servi : le migrer au coffre" in msg
    assert "valeur_factice_12345" not in msg


def test_2_secret_au_coffre_servi_par_le_coffre(fs):
    s, faux_env, sources = fs
    faux_env.write_text(_ligne(NOM, "valeur_du_fichier"), encoding="utf-8")
    sources["coffre"][NOM] = "valeur_coffre_ok"
    assert s.get_secret(NOM) == "valeur_coffre_ok"
    assert s.observees()[NOM]["source"] == "coffre"


def test_3_reglage_toujours_servi_par_le_fichier(fs):
    s, faux_env, _sources = fs
    faux_env.write_text(_ligne("LAFORGE_UN_REGLAGE", "1"), encoding="utf-8")
    assert not s.est_un_secret("LAFORGE_UN_REGLAGE")
    assert s.get_secret("LAFORGE_UN_REGLAGE") == "1"
    assert s.observees()["LAFORGE_UN_REGLAGE"]["source"] == "dotenv"


def test_4_mode_observe_et_interrupteur_relu_a_chaque_appel(fs, monkeypatch):
    s, faux_env, _sources = fs
    faux_env.write_text(_ligne(NOM, "valeur_observee"), encoding="utf-8")
    assert s.get_secret(NOM) is None  # defaut = ferme
    s.invalidate_cache()
    monkeypatch.setenv("LAFORGE_DOTENV_MODE", "observe")
    assert s.get_secret(NOM) == "valeur_observee"
    journal = s._JOURNAL_OBSERVATIONS
    assert journal.exists()
    lignes = [json.loads(x) for x in journal.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert any(NOM in json.dumps(rec) and "dotenv_observe" in json.dumps(rec) for rec in lignes)
    for rec in lignes:
        assert "valeur_observee" not in json.dumps(rec)
    s.invalidate_cache()
    monkeypatch.setenv("LAFORGE_DOTENV_MODE", "ferme")
    assert s.get_secret(NOM) is None
    # toute valeur inconnue de l'interrupteur vaut ferme (fail-closed)
    s.invalidate_cache()
    monkeypatch.setenv("LAFORGE_DOTENV_MODE", "observee")
    assert s.get_secret(NOM) is None


def test_5_aucune_valeur_dans_message_ni_sortie(fs, capsys):
    s, faux_env, _sources = fs
    factice = "VALEUR_FACTICE_XYZ_999"
    faux_env.write_text(_ligne(NOM, factice), encoding="utf-8")
    with pytest.raises(ValueError) as excinfo:
        s.get_secret(NOM, required=True)
    assert factice not in str(excinfo.value)
    out, err = capsys.readouterr()
    assert factice not in out and factice not in err


def test_6_diagnostic_secret_en_env_devient_non_servi(fs):
    s, faux_env, _sources = fs
    faux_env.write_text(_ligne(NOM, "valeur_env_seule"), encoding="utf-8")
    diag = s.diagnostic()
    assert NOM in diag["in_env_only"]
    fiche = diag["cles"][NOM]
    assert fiche["etat"] == "NON_SERVI"
    assert fiche["source"] == "dotenv"
