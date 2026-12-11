"""NR 08/12 -- un controleur xdist fige SANS worker mort est tue au plafond de silence, et NOMME.

Run 48102930618 (sha 7b35bc3d5) : pytest-pur a 99 % a 16:53:49, puis 44 min sans une ligne jusqu'a
l'annulation au plafond GitHub de 60 min. Le veilleur de `_run` ne coupait que si un diagnostic nommait
un worker mort ; ici aucun ne l'etait. Owner : « inadmissible, les CI ne peuvent pas durer des jours ».
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import ci_local  # noqa: E402

DORMEUR = "import time\nprint('tests/nr/test_dernier_nr.py::test_x PASSED [99%]', flush=True)\ntime.sleep(3600)\n"


def _cmd(tmp_path):
    f = tmp_path / "dormeur.py"
    f.write_text(DORMEUR, encoding="utf-8")
    return [sys.executable, str(f)]


def test_silence_au_dela_du_plafond_tue_et_nomme(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("LAFORGE_CI_SILENCE_MAX_S", "2")
    t0 = time.time()
    nom, ok = ci_local._run("pytest (suite pure) NR-silence", _cmd(tmp_path), blocking=True,  # pylint: disable=protected-access
                            veilleur=(1, lambda: None), veille_periode_s=0.2, timeout_s=60)
    sortie = capsys.readouterr().out
    assert time.time() - t0 < 20
    assert ok is False
    assert "SUITE FIGEE SANS WORKER MORT" in sortie and ci_local._CAUSE_SILENCE in sortie  # pylint: disable=protected-access
    assert "test_dernier_nr.py" in sortie  # la derniere sortie est NOMMEE
    assert ci_local._CAUSE_SILENCE in ci_local._run.__dict__["dernier"]["suite_figee"]  # pylint: disable=protected-access


def test_plafond_desarme_laisse_la_borne_existante(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("LAFORGE_CI_SILENCE_MAX_S", "0")
    _nom, ok = ci_local._run("pytest (suite pure) NR-silence0", _cmd(tmp_path), blocking=True,  # pylint: disable=protected-access
                             veilleur=(1, lambda: None), veille_periode_s=0.2, timeout_s=3)
    sortie = capsys.readouterr().out
    assert ok is True and "SUITE FIGEE" not in sortie and "UNKNOWN" in sortie


def test_plafond_illisible_vaut_defaut():
    assert ci_local._plafond_silence_s({"LAFORGE_CI_SILENCE_MAX_S": "abc"}) == 900.0  # pylint: disable=protected-access
    assert ci_local._plafond_silence_s({}) == 900.0  # pylint: disable=protected-access
    assert ci_local._plafond_silence_s({"LAFORGE_CI_SILENCE_MAX_S": "120"}) == 120.0  # pylint: disable=protected-access


def test_pas_de_reprise_sur_un_silence_sans_coupable():
    """La derniere ligne porte un chemin de test : ce n'est PAS un coupable prouve, aucune reprise."""
    appels = []

    def lancer(cmd):
        appels.append(list(cmd))
        return "suite", False

    fige = "%s : 900 s ... (derniere sortie : tests/nr/test_dernier_nr.py::test_x PASSED)" % ci_local._CAUSE_SILENCE  # pylint: disable=protected-access
    nom, ok, coupables = ci_local._suite_avec_reprise(  # pylint: disable=protected-access
        lancer, ["pytest"], lambda: {"suite_figee": fige, "rc": None})
    assert ok is False and coupables == [] and len(appels) == 1


def test_silence_attribue_par_les_journaux_de_vol_reprend_sans_le_coupable(capsys):
    """09/12 (CI 48259154760) : 904 s de silence apres la mort de gw1, que les journaux de vol NOMMAIENT
    (os._exit pendant test_crawl_profondeur_nr). L'attribution remplace le silence : reprise sans ce fichier,
    et le verdict reste rouge (un coupable n'est jamais rachete)."""
    appels = []
    derniers = [
        {"suite_figee": "%s : 904 s ... (derniere sortie : ....s.FF [ 99%%])" % ci_local._CAUSE_SILENCE, "rc": None},  # pylint: disable=protected-access
        {"suite_figee": None, "rc": 1},
    ]

    def lancer(cmd):
        appels.append(list(cmd))
        return "suite", True

    vol = "gw1 : os._exit pendant tests/nr/test_crawl_profondeur_nr.py::test_429 (os._exit)"
    nom, ok, coupables = ci_local._suite_avec_reprise(  # pylint: disable=protected-access
        lancer, ["pytest"], lambda: derniers[len(appels) - 1], diag_mort=lambda: vol)
    assert coupables == ["tests/nr/test_crawl_profondeur_nr.py"] and ok is False
    assert len(appels) == 2 and appels[1][-2:] == ["--deselect", "tests/nr/test_crawl_profondeur_nr.py"]
    assert "ATTRIBUE par les journaux de vol" in capsys.readouterr().out


def test_silence_et_vol_muet_pas_de_reprise():
    """Journaux de vol sans attribution : le silence reste sans coupable prouve, aucune reprise."""
    appels = []

    def lancer(cmd):
        appels.append(list(cmd))
        return "suite", False

    fige = "%s : 900 s ... (derniere sortie : tests/nr/test_dernier_nr.py::test_x PASSED)" % ci_local._CAUSE_SILENCE  # pylint: disable=protected-access
    _nom, ok, coupables = ci_local._suite_avec_reprise(  # pylint: disable=protected-access
        lancer, ["pytest"], lambda: {"suite_figee": fige, "rc": None}, diag_mort=lambda: None)
    assert ok is False and coupables == [] and len(appels) == 1
