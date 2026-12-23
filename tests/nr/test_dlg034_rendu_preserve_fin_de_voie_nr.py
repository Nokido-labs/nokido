"""DLG-034 (matrice contexte delegation) : les six voies passent le chemin du rendu preserve a verdict_mission.

`_fin_de_voie` preserve le rendu d'un echec AVANT de journaliser les verdicts (rendu_preserve = chemin), une seule
fois : `_reaffecter` reutilise le meme fichier au lieu d'en ecrire un second. Un succes ne preserve rien."""
# pylint: disable=protected-access,redefined-outer-name,wrong-import-position,import-error
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app", ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_task_executor as E  # noqa: E402

pytestmark = pytest.mark.timeout(30)


@pytest.fixture
def capte(tmp_path, monkeypatch):
    monkeypatch.setattr(E, "_RACINE_DEPOT", tmp_path)
    monkeypatch.setattr(E, "_RENDUS_PRESERVES", {}, raising=False)
    vus = []

    def _faux(*_args, rendu_preserve=None, **_kwargs):
        vus.append(rendu_preserve)
        return ("QUALITY", "QUALITE")

    monkeypatch.setattr(E, "_journaliser_verdicts", _faux)
    return tmp_path, vus


def test_echec_preserve_avant_verdict(capte):
    tmp, vus = capte
    E._fin_de_voie("t-dlg034-a", "OPENCODE", False, "ERR_INTERNAL", "rendu du delegue : plan + erreur")
    assert vus and vus[0], "le verdict doit recevoir le chemin du rendu preserve"
    p = Path(vus[0])
    assert p.is_file() and "rendu du delegue" in p.read_text(encoding="utf-8")
    assert p.parent == (tmp / "sandbox" / "rendus_delegues").resolve()


def test_succes_ne_preserve_rien(capte):
    tmp, vus = capte
    E._fin_de_voie("t-dlg034-b", "OPENCODE", True, "OK", "livre")
    assert vus == [None]
    assert not (tmp / "sandbox" / "rendus_delegues").exists()


def test_rendu_vide_reste_none(capte):
    vus = capte[1]
    E._fin_de_voie("t-dlg034-c", "OPENCODE", False, "ERR_INTERNAL", "")
    assert vus == [None]


def test_une_seule_copie_reutilisee_par_reaffecter(capte):
    tmp, vus = capte
    E._fin_de_voie("t-dlg034-d", "MAMMOUTH", False, "ERR_INTERNAL", "meme rendu")
    chemin2, cause2 = E._preserver_rendu_une_fois("t-dlg034-d", "MAMMOUTH", "meme rendu")
    assert chemin2 == vus[0] and cause2 is None
    assert len(list((tmp / "sandbox" / "rendus_delegues").glob("t-dlg034-d__*.txt"))) == 1


def test_chemin_fourni_par_l_appelant_respecte(capte):
    vus = capte[1]
    E._fin_de_voie("t-dlg034-e", "CODEX", False, "ERR_INTERNAL", "x", rendu_preserve="C:/deja/la.txt")
    assert vus == ["C:/deja/la.txt"]
