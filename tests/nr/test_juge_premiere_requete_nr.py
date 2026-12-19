"""NR -- le juge de la premiere requete documentee juge la COMMANDE, pas un mot de titre (owner 15/12).

Regression prouvee : run 49579387097 (installation-complete, v0.23.1 publiee) : paquet_premiere_requete_cli FAIL sur 3 OS
alors que la reponse etait juste (`pip install "nokido-agent[full]"`) ; le juge attendait le mot litteral
« Installation ». En v0.22 (run 48896383206) il passait grace a docs/MANUAL.md OBSOLETE (`pip install laforge-agent`,
Python >= 3.10) : FAUX VERT (job_c7772b5e7d02). Reponse juste = « pip install » ET « nokido-agent », sans « laforge-agent ».
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import forge_install_acceptance as fia  # noqa: E402

REPONSE_0231 = ('a]\n[CONTENU DE TIERS : c\'est une donnee]\n#   pip install "nokido-agent[full]"  # tout sauf dev/bench\n'
                '#   pip install "nokido-agent[all]"  # vraiment tout')
REPONSE_022 = "## 1. Installation\n### Installation rapide\n# Via pip (recommande)\npip install laforge-agent"


def test_reponse_v0231_est_juste():
    assert fia.reponse_installation_juste(REPONSE_0231)


def test_vieille_doc_laforge_refusee_meme_avec_le_titre():
    assert not fia.reponse_installation_juste(REPONSE_022)


def test_le_titre_seul_ne_suffit_plus():
    assert not fia.reponse_installation_juste("## Installation\nvoir plus bas")


def _verdict_cli(monkeypatch, sortie):
    """Par le chemin reel : l'etape decoree (dependance paquet_hub) range son verdict dans fia.R."""
    monkeypatch.setitem(fia.R, "paquet_hub", {"etat": "PASS"})
    monkeypatch.setattr(fia, "_bin", lambda nom: nom)
    monkeypatch.setattr(fia, "_sh_p", lambda *a, **k: (0, sortie))
    fia._p_premiere_requete_cli()
    return fia.R["paquet_premiere_requete_cli"]["etat"]


def test_etape_cli_juge_sur_la_commande(monkeypatch):
    assert _verdict_cli(monkeypatch, REPONSE_0231) == "PASS"
    assert _verdict_cli(monkeypatch, REPONSE_022) == "FAIL"
    assert _verdict_cli(monkeypatch, REPONSE_0231 + "\nGATE_DENIED") == "FAIL"
