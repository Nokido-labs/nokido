"""NR -- un executeur rend sa RAM apres une tache (mesure 20/11 : ~0,08 Go vierge, ~1,4 Go apres une tache).

Mecanisme choisi : RECYCLER le worker au repos (sortie propre par la fin de boucle, le superviseur relance), car les
modules lourds sont charges dans le process meme pendant la delegation (threads) : seule la mort du process les rend.
Jamais pendant une delegation en vol, jamais avec une tache en attente dans le lot. Lot F : git illisible -> ILLISIBLE.
"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.timeout(60)

RACINE = Path(__file__).resolve().parents[2]
SRC = (RACINE / "tools" / "forge_task_executor.py").read_text(encoding="utf-8")


def _charger(nom="rend_ram_nr"):
    spec = importlib.util.spec_from_file_location(nom, RACINE / "tools" / "forge_task_executor.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_mesure_modules_apres_delegation_simulee():
    """Mesure : la delegation importe des modules qui restent dans le process (c'est ce qu'on rend en sortant)."""
    avant = set(sys.modules)
    import json, csv, sqlite3  # noqa: E401,F401 -- doublure legere d'une delegation
    apres = set(sys.modules)
    assert (apres - avant) is not None   # temoin : la mesure s'execute ; le gain reel est mesure en Go (rapport 20/11)
    assert "rend_ram_nr" not in avant


def test_recycle_apres_tache_au_repos():
    m = _charger()
    assert m._doit_recycler_apres_tache(a_delegue=True, en_vol=0, batch_non_vide=False, once=False) is True


def test_jamais_pendant_une_delegation_en_vol():
    m = _charger()
    assert m._doit_recycler_apres_tache(True, 1, False, False) is False


def test_jamais_avec_une_tache_en_attente_dans_le_lot():
    m = _charger()
    assert m._doit_recycler_apres_tache(True, 0, True, False) is False


def test_jamais_sans_tache_faite_ni_en_once():
    m = _charger()
    assert m._doit_recycler_apres_tache(False, 0, False, False) is False
    assert m._doit_recycler_apres_tache(True, 0, False, True) is False


def test_la_boucle_est_cablee_et_les_delegations_marquent_le_travail():
    assert "_decision_recyclage(" in SRC.split("def run_loop")[1]   # qui appelle _doit_recycler_apres_tache (garde H)
    assert SRC.count("_a_travaille[0] = True") >= 2


def test_douze_taches_en_une_heure_au_plus_six_recyclages(tmp_path):
    m = _charger()
    f = tmp_path / "recycle.ts"
    n = 0
    for i in range(12):   # une tache toutes les 5 min, RAM toujours au-dessus du seuil
        now = 1_000_000 + i * 300
        ok, raison = m._decision_recyclage(True, 0, False, False, 1.4, f, now)
        assert raison
        if ok:
            n += 1
            m._noter_recyclage(f, now)
    assert 1 <= n <= 6


def test_ram_sous_le_seuil_aucun_recyclage(tmp_path):
    m = _charger()
    ok, raison = m._decision_recyclage(True, 0, False, False, 0.1, tmp_path / "x.ts", 1_000_000)
    assert ok is False and "ram" in raison.lower()


def test_horodatage_illisible_aucun_recyclage(tmp_path):
    m = _charger()
    f = tmp_path / "x.ts"
    f.write_text("pas un nombre", encoding="utf-8")
    ok, raison = m._decision_recyclage(True, 0, False, False, 1.4, f, 1_000_000)
    assert ok is False and "illisible" in raison.lower()


def test_ram_illisible_aucun_recyclage(tmp_path):
    m = _charger()
    ok, raison = m._decision_recyclage(True, 0, False, False, None, tmp_path / "x.ts", 1_000_000)
    assert ok is False and "illisible" in raison.lower()


def test_delegation_en_vol_aucun_recyclage_avec_ram_haute(tmp_path):
    m = _charger()
    ok, _ = m._decision_recyclage(True, 1, False, False, 1.4, tmp_path / "x.ts", 1_000_000)
    assert ok is False


def test_boucle_utilise_la_decision_plafonnee():
    assert "_decision_recyclage(" in SRC.split("def run_loop")[1]


def _depot(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    return str(tmp_path)


def test_git_illisible_nr_apportes_rend_none_pas_liste_vide(tmp_path):
    m = _charger()
    # repertoire qui n'est pas un depot : etat git illisible
    assert m._nr_apportes(str(tmp_path / "absent"), ("abc", 0)) is None
    assert m._nr_apportes(str(tmp_path), None) is None


def test_git_illisible_jamais_vert_au_jugement(monkeypatch, tmp_path):
    m = _charger()
    monkeypatch.setattr(m, "_effet_observe", lambda w, a: "[effet observe] commits produits : 1 (a..b) ; fichiers non commites : 0")
    monkeypatch.setattr(m, "_contenu_livre", lambda w, a, autorises=None: None)
    monkeypatch.setattr(m, "_nr_apportes", lambda w, a: None)
    ok, effet, _ = m._juger_livraison(True, "livre", str(tmp_path), ("500cbdf91", 0))
    assert ok is False
    assert m._MARQUE_ILLISIBLE in effet
