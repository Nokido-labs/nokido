"""NR 08/12 (owner « rebrancher les deux ») -- un quota fournisseur OBSERVE devient un etat date, et la chaine OpenCode
ne depend plus d'un seul fournisseur.

Mesure (tasks.db, job_bad520ce / job_e574e5e0) : Ollama Cloud rend `errorName 'provider.quota'` ; aucune regle de quota
ne le lisait, `hub list_providers` disait les slots ollama_cloud available=true et le repli y retournait.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app", ROOT / "tools"):
    sys.path.insert(0, str(_p))

import forge_free_tier_census as C  # noqa: E402
import forge_task_executor as T  # noqa: E402
from nokido_agent.app import forge_llm_router as R  # noqa: E402

ERREUR = "erreur ACP OpenCode (RuntimeError): {'code': -32603, 'data': {'errorName': 'provider.quota'}}"
CFG = {"modele": "openrouter/x/y:free", "repli_ollama_cloud": "gpt-oss:20b", "repli_modele": "openrouter/a/b:free"}


@pytest.fixture
def registres(monkeypatch, tmp_path):
    indispo, census = tmp_path / "indispo.json", tmp_path / "census.json"
    monkeypatch.setenv("LAFORGE_SURFACES_INDISPO_FICHIER", str(indispo))
    monkeypatch.setattr(T, "_FICHIER_INDISPO", indispo)
    monkeypatch.setattr(C, "SORTIE", census)
    monkeypatch.setattr(R, "_CENSUS_QUOTA", census)
    monkeypatch.setattr(R.ProviderSlot, "is_configured", property(lambda self: True))
    monkeypatch.setattr(R, "capacite_epuisee", lambda _n: None)
    T.reinitialiser_surfaces_indisponibles()
    yield census
    T.reinitialiser_surfaces_indisponibles()


def _dispo(nom):
    return R.ProviderSlot(nom, R.PROVIDERS[nom]).status()["available"]


def test_provider_quota_ecarte_le_fournisseur_au_routeur_et_au_repli(registres):
    assert _dispo("ollama_cloud_gptoss") and _dispo("ollama_cloud_ultra")
    assert T._repli_du(CFG) == "ollama_cloud/gpt-oss:20b"

    assert T._RE_QUOTA.search(ERREUR), "le repli de l'executeur ne lit pas provider.quota"
    assert T._noter_indisponibilite("OPENCODE_GLM", ERREUR, ERREUR, modele="ollama_cloud/gpt-oss:20b")

    assert T.surface_est_indisponible("OLLAMA_CLOUD")
    assert T.surface_est_indisponible("OPENCODE_GLM") is None, "seul le fournisseur est ecarte, pas l'instance"
    assert T._repli_du(CFG) == "openrouter/a/b:free"
    assert not _dispo("ollama_cloud_gptoss") and not _dispo("ollama_cloud_ultra")


def test_provider_quota_consigne_au_census_est_lu_par_le_routeur(registres):
    nom = "groq_gpt_oss_120b"
    modeles = R.PROVIDERS[nom]["models"]
    assert _dispo(nom)
    for m in modeles:
        assert T._consigner_quota_principal(m, ERREUR), "quota non consigne pour %s" % m
    assert not _dispo(nom)


def test_provider_quota_hors_ollama_cloud_n_ecarte_pas_ollama_cloud(registres):
    """Comportement EXPLICITE : sans modele marquable plus fin, le constat date l'instance (regle des autres quotas)."""
    assert T._noter_indisponibilite("OPENCODE_GLM", ERREUR, ERREUR, modele="openrouter/a/b:free")
    assert T.surface_est_indisponible("OPENCODE_GLM")
    assert T.surface_est_indisponible("OLLAMA_CLOUD") is None
    assert _dispo("ollama_cloud_gptoss")


def _famille(modele: str) -> str | None:
    """Fournisseur GRATUIT du couple, None si le modele n'est pas un gratuit reconnu."""
    m = str(modele or "").lower()
    if m.startswith("nokido/nvidia/"):
        return "nvidia"
    if m.startswith("openrouter/") and m.endswith(":free"):
        return "openrouter"
    if m.startswith("groq/"):
        return "groq"
    return None


def test_chaque_chaine_opencode_a_deux_familles_gratuites_sans_ollama_cloud():
    data = json.loads((ROOT / "config" / "opencode_instances.json").read_text(encoding="utf-8"))
    instances = {k: v for k, v in data.items() if not k.startswith("_")}
    assert instances
    for nom, v in instances.items():
        familles = {_famille(v.get(c)) for c in ("modele", "repli_modele")} - {None}
        assert len(familles) >= 2, "%s : familles gratuites %s" % (nom, familles)
        assert not v.get("repli_ollama_cloud"), "%s : Ollama Cloud passe AVANT repli_modele" % nom
