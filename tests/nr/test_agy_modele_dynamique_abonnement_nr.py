"""NR -- modele AGY DYNAMIQUE sur l'executeur ABONNEMENT (owner 01/12 ~22 h 50).

Regression prouvee (job_382f97f7eb2e) : depuis le 24/11 (7b4e48e75, b674b8b93, efa463ffa) services.toml forcait un modele
(LAFORGE_AGY_MODEL) sur l'executeur abonnement ; hors quota -> repli forge 3.8-flash -> RIEN PRODUIT en masse (27-28/11).
Owner : « retirer le forcage, et il faut que ce soit dynamique selon ce dont Nokido aura besoin ».
Defaut = LA table (taille S/M/L) ; une consigne peut demander `modele_agy: <id>` de la liste de l'ABONNEMENT (/model
d'agy : Neon, Carbon, Hydrogen, Orchestrator, Claude Opus/Sonnet 5.5) ; indisponible/hors quota -> la table.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))
import forge_task_executor as te  # noqa: E402


def _env(monkeypatch, indispo=None, quota="ok"):
    monkeypatch.delenv("LAFORGE_AGY_MODEL", raising=False)
    monkeypatch.delenv("LAFORGE_AGY_REPLI_FORCE", raising=False)
    monkeypatch.delenv("LAFORGE_AGY_SLOT", raising=False)
    monkeypatch.setattr(te, "surface_est_indisponible", lambda s, *a, **k: (indispo or {}).get(s))
    monkeypatch.setattr(te, "_etat_quota_modele_agy", lambda m: quota)
    monkeypatch.setattr(te, "_modele_hors_quota", lambda *a, **k: None)


def test_sans_forcage_la_table_decide(monkeypatch):
    _env(monkeypatch)
    assert te._modele_agy("taille: M") == "gemini-4-hydrogen-low"


def test_consigne_choisit_un_modele_de_l_abonnement(monkeypatch):
    _env(monkeypatch)
    assert te._modele_agy("taille: M\nmodele_agy: gemini-4-neon-high\n") == "gemini-4-neon-high"
    assert te._modele_agy("taille: L\nmodele_agy: claude-opus-5-5-medium\n") == "claude-opus-5-5-medium"
    assert te._modele_agy("taille: L\nmodele_agy: gemini-pro-orchestrator-neon\n") == "gemini-pro-orchestrator-neon"
    # 15/12 (owner, sortie `agy models` collee : Orchestrator (Carbon) = gemini-pro-orchestrator) : mode orchestrateur
    assert te._modele_agy("taille: L\nmodele_agy: gemini-pro-orchestrator\n") == "gemini-pro-orchestrator"


def test_consigne_indisponible_retombe_sur_la_table(monkeypatch):
    _env(monkeypatch, indispo={"gemini-4-neon-high": "quota owner"})
    assert te._modele_agy("taille: M\nmodele_agy: gemini-4-neon-high\n") == "gemini-4-hydrogen-low"


def test_consigne_hors_liste_abonnement_ignoree(monkeypatch):
    _env(monkeypatch)
    # 3.8-flash-medium : inconnu de l'abonnement (agy_job_fa6b5412) ; argon : jamais par defaut ni par consigne ici
    assert te._modele_agy("taille: M\nmodele_agy: gemini-3.8-flash-medium\n") == "gemini-4-hydrogen-low"
    assert te._modele_agy("taille: M\nmodele_agy: gemini-4-argon-high\n") == "gemini-4-hydrogen-low"
    # 15/12 : l'Orchestrator ARGON reste exclu (Argon vide les tokens), meme liste par `agy models`
    assert te._modele_agy("taille: L\nmodele_agy: gemini-pro-orchestrator-argon\n") != "gemini-pro-orchestrator-argon"


def test_services_toml_ne_force_plus_l_executeur_abonnement():
    toml = (ROOT / "proxy_deno" / "core" / "services.toml").read_text(encoding="utf-8").splitlines()
    i = next(k for k, l in enumerate(toml) if l.strip() == 'name = "NokidoTaskExecutorAntigravity"')
    bloc = []
    for l in toml[i + 1:]:
        if l.strip().startswith("[[") or l.strip().startswith("name = "):
            break
        bloc.append(l)
    assert not any("LAFORGE_AGY_MODEL" in l and not l.lstrip().startswith("#") for l in bloc)
