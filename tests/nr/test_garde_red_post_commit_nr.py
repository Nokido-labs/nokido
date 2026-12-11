"""NR : garde RED du post-commit, NON bloquant (choix owner 14/11, revision des seuils de methode).

Les seuils du 16/10 ne sont pas atteints (9 % des correctifs citent leur RED, seuil 90 %). Le garde signale a
chaque commit un fix/feat qui ne cite pas son RED vu, et journalise CHAQUE correctif (cite ou non) : le bruit du
garde se mesure avant tout passage en bloquant (regle : gate neuf non bloquant le temps de mesurer son bruit).
La regle est la MEME que celle de l'instrument KPI (`forge_kpi_methode.red_cite`) : une seule definition.
"""
import json
import os
import sys

import pytest

_RACINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _d in (os.path.join(_RACINE, "tools"), _RACINE):
    if _d not in sys.path:
        sys.path.insert(0, _d)

kpi = pytest.importorskip("forge_kpi_methode", reason="instrument non importable")
pc = pytest.importorskip("forge_post_commit", reason="post-commit non importable")


def test_regle_unique_partagee_avec_l_instrument():
    assert kpi.red_cite("fix(x): y", "NR vu rouge") == {"correctif": True, "red_cite": True}
    assert kpi.red_cite("fix(x): y", "relance") == {"correctif": True, "red_cite": False}
    assert kpi.red_cite("docs: z", "") == {"correctif": False, "red_cite": False}


def test_correctif_sans_red_signale_et_journalise(tmp_path):
    j = tmp_path / "garde.jsonl"
    r = pc._garde_red("abc1234", "fix(x): y", "aligne un libelle", journal=j)
    assert r == {"sha": "abc1234", "correctif": True, "red_cite": False, "signale": True}
    lignes = [json.loads(l) for l in j.read_text(encoding="utf-8").splitlines()]
    assert lignes[-1]["sha"] == "abc1234" and lignes[-1]["signale"] is True and lignes[-1]["ts"]


def test_correctif_qui_cite_journalise_sans_signal(tmp_path):
    j = tmp_path / "garde.jsonl"
    r = pc._garde_red("def5678", "feat(x): y", "NR test_x_nr vu rouge", journal=j)
    assert r["signale"] is False and r["red_cite"] is True
    assert len(j.read_text(encoding="utf-8").splitlines()) == 1


def test_hors_correctif_rien_n_est_ecrit(tmp_path):
    j = tmp_path / "garde.jsonl"
    assert pc._garde_red("aaa0000", "docs: z", "", journal=j) is None
    assert not j.exists()
