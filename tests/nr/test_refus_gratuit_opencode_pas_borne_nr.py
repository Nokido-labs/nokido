"""NR 27/11 (choix owner, apport OmniRoute opencodeFreeTierSkip + cooldownCap) : un « Free usage limit reached »
OpenCode sans echeance lisible marquait le MODELE 6 h (DeepSeek 13:55 -> 19:55). OmniRoute : refus de portee
requete, pause ~3 min modele seul, et tout backoff borne. Ici : 3 min, double a chaque refus repete du meme modele,
plafond INDISPO_DEFAUT_S ; une echeance LUE dans le texte reste prioritaire."""
import importlib.util
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]


@pytest.fixture()
def ex(monkeypatch):
    for d in (RACINE, RACINE / "app", RACINE / "tools"):
        if str(d) not in sys.path:
            sys.path.insert(0, str(d))
    spec = importlib.util.spec_from_file_location("executor_nr_pas_borne", RACINE / "tools" / "forge_task_executor.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    marques = []
    monkeypatch.setattr(m, "marquer_surface_indisponible", lambda cible, ligne, jusqu_a=None, echeance_lue=False:
                        marques.append((cible, jusqu_a)))
    m._marques_nr = marques
    return m


MOTIF = "erreur ACP OpenCode : session/prompt -> {'code': -32603, 'message': 'Internal error: Free usage limit reached'}"


def test_premier_refus_pause_courte_puis_doublee_et_bornee(ex, monkeypatch):
    t = {"v": 1_000_000.0}
    monkeypatch.setattr(ex.time, "time", lambda: t["v"])
    mod = "opencode/deepseek-v4.1-flash-free"
    assert ex._noter_indisponibilite("OPENCODE_DEFAUT2", MOTIF, MOTIF, modele=mod)
    d1 = ex._marques_nr[-1][1] - t["v"]
    assert 150 <= d1 <= 210, d1
    assert ex._noter_indisponibilite("OPENCODE_DEFAUT2", MOTIF, MOTIF, modele=mod)
    d2 = ex._marques_nr[-1][1] - t["v"]
    assert 300 <= d2 <= 420, d2
    for _ in range(12):
        ex._noter_indisponibilite("OPENCODE_DEFAUT2", MOTIF, MOTIF, modele=mod)
    assert ex._marques_nr[-1][1] - t["v"] <= ex.INDISPO_DEFAUT_S


def test_autre_modele_garde_son_propre_pas(ex, monkeypatch):
    t = {"v": 2_000_000.0}
    monkeypatch.setattr(ex.time, "time", lambda: t["v"])
    for _ in range(3):
        ex._noter_indisponibilite("OPENCODE_DEFAUT2", MOTIF, MOTIF, modele="opencode/deepseek-v4.1-flash-free")
    ex._noter_indisponibilite("OPENCODE_DEFAUT3", MOTIF, MOTIF, modele="opencode/mimo-v2.6-flash-free")
    assert 150 <= ex._marques_nr[-1][1] - t["v"] <= 210
