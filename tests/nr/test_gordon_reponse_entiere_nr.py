"""NR 16/11 : forge_gordon.analyser rend la réponse ENTIÈRE de Gordon, pas son dernier paragraphe.

Payé le 16/11 (job_6c977b7e37af, question owner sur les erreurs des journaux Docker) : `reponse` valait
« N'hésitez pas à me poser d'autres questions ! » (dernier bloc) et `brut` (1 500 derniers caractères) avait
perdu les points 1 et 2 du diagnostic. Le conseil existait, Nokido ne le rendait pas.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_gordon  # noqa: E402

_SORTIE = """1. **EOF toutes les 31 s : bénin.** Le gestionnaire se reconnecte quand le moteur dort.

2. **CacheEnable os error 183 : à corriger.** Monter le dossier plutôt que le fichier seul.

3. **DialTCP os error 111 : bénin au démarrage.** Le port n'écoute pas encore.

Sources:
- https://docs.docker.com/desktop/features/vmm/

N'hésitez pas à me poser d'autres questions !
"""


def test_reponse_garde_tout_le_corps():
    r = forge_gordon.analyser(_SORTIE)
    assert "CacheEnable os error 183" in r["reponse"]
    assert "EOF toutes les 31 s" in r["reponse"]
    assert "docs.docker.com/desktop/features/vmm" in r["reponse"]


_AVEC_MONOLOGUE = """I need to remember not to use code fences unless someone explicitly asks for code or output. I should differentiate the products without showing exact images.

Je n'ai pas identifie d'image DHI dediee a SearXNG ou Crawl4AI ; les tags DHI pertinents sont des bases Python.

### Base de reconstruction

Partez du tag Python reellement utilise par l'image amont.
"""


def test_monologue_de_tete_n_est_pas_la_reponse():
    """Mesure reelle 16/11 (job_b4832ad102a2) : apres 550147fc8 (tous les blocs), la reponse commencait par le
    raisonnement interne de Gordon (« I need to remember... »). Seuls les blocs de TETE de raisonnement sont retires."""
    r = forge_gordon.analyser(_AVEC_MONOLOGUE)
    assert "I need to remember" not in r["reponse"]
    assert r["reponse"].startswith("Je n'ai pas identifie")
    assert "Base de reconstruction" in r["reponse"]


def test_mesure_par_outils_sort_en_succes(monkeypatch, capsys):
    """16/11 (job_b4832ad102a2) : verdict MESURE_PAR_OUTILS -- le PLUS solide (outils reellement executes) -- et
    pourtant rc=1, lu « ECHEC » par le veilleur. Le code de sortie doit suivre le verdict."""
    monkeypatch.setattr(forge_gordon, "demander", lambda q, timeout=150: {"verdict": "MESURE_PAR_OUTILS"})
    monkeypatch.setattr(sys, "argv", ["forge_gordon.py", "question publique"])
    assert forge_gordon.main() == 0


def test_reponse_vide_reste_sans_reponse():
    assert forge_gordon.analyser("")["verdict"] == "SANS_REPONSE"
