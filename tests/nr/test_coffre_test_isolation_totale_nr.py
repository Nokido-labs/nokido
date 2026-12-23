# -*- coding: utf-8 -*-
"""NR SEC-COF-021 -- sous pytest avec coffre de test actif, aucune lecture ni ecriture n'atteint un stockage reel.

Mesure 15/12 : un `run_job` pytest lisait le VRAI coffre machine pour une cle de fixture inexistante. Cause :
`forge_secrets._coffre_test` rend None sur cle absente et `get_secret` descend aux couches reelles (coffre reserve,
coffre machine, WCM) ; `set_secret` ecrit toujours au vrai coffre. Contrat : cle absente du coffre de test = ABSENTE ;
`set_secret` ecrit au coffre de test ; l'ecriture vers le vrai VAULT_PATH est refusee ; hors pytest, inchange.

SURETE DU NR : aucun test n'appelle le vrai `vault_set` ni le vrai `_save` (substitues par des enregistreurs), meme
avant correctif -- la phase rouge ne peut pas toucher au vrai coffre.
"""

import json
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_machine_vault as fmv  # noqa: E402
from nokido_agent.app import forge_secrets as fs  # noqa: E402

CLE = "NOKIDO_SEC_COF_021_CLE_QUI_N_EXISTE_PAS"


@pytest.fixture
def coffre_test(monkeypatch):
    d = Path(tempfile.mkdtemp(prefix="pytest_coffre_c0f021_"))
    (d / "coffre_test.json").write_text(json.dumps({"AUTRE": "x"}), encoding="utf-8")
    monkeypatch.setenv("NOKIDO_COFFRE_TEST_DIR", str(d))
    monkeypatch.delenv(CLE, raising=False)
    fs.invalidate_cache(CLE)
    yield d
    fs.invalidate_cache(CLE)
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
def couches_reelles(monkeypatch):
    appels = []

    def _enreg(nom):
        def _f(key):
            appels.append((nom, key))
            return "VALEUR-REELLE-NE-DOIT-PAS-SORTIR"
        return _f

    monkeypatch.setattr(fs, "_coffre_reserve", _enreg("coffre_reserve"))
    monkeypatch.setattr(fs, "_machine_vault", _enreg("coffre"))
    monkeypatch.setattr(fs, "_wcm", _enreg("wcm"))
    return appels


def test_cle_absente_du_coffre_de_test_ne_descend_pas_aux_couches_reelles(coffre_test, monkeypatch):
    """Couches ORIGINALES en place : leurs lectures de bas niveau (vrai coffre, vraie reserve) ne sont jamais appelees."""
    lectures = []
    monkeypatch.setattr(fmv, "vault_get", lambda k: lectures.append(("coffre", k)) or "REEL")
    monkeypatch.setattr(fmv, "reserve_lire", lambda k: lectures.append(("reserve", k)) or ("REEL", "TROUVE"))
    assert fs._sonder("coffre", CLE) == (None, False)
    assert fs._sonder("coffre_reserve", CLE) == (None, False)
    assert fs._sonder("wcm", CLE) == (None, False)
    assert fs.get_secret(CLE) is None
    assert lectures == []


def test_couche_substituee_par_un_test_reste_consultee(coffre_test, couches_reelles):
    """Mesure job_2fa57a86790f : 25 NR simulent une couche par monkeypatch ; un substitut n'est pas le stockage reel."""
    assert fs.get_secret(CLE) == "VALEUR-REELLE-NE-DOIT-PAS-SORTIR"
    assert couches_reelles


def test_set_secret_sous_pytest_ecrit_au_coffre_de_test(coffre_test, monkeypatch):
    ecritures_reelles = []
    monkeypatch.setattr(fmv, "vault_set", lambda k, v: ecritures_reelles.append(k) or True)
    assert fs.set_secret(CLE, "valeur-de-test-021") is True
    assert ecritures_reelles == []
    data = json.loads((coffre_test / "coffre_test.json").read_text(encoding="utf-8"))
    assert data[CLE] == "valeur-de-test-021" and data["AUTRE"] == "x"
    assert fs.get_secret(CLE) == "valeur-de-test-021"


def test_ecriture_vers_le_vrai_coffre_refusee_sous_pytest(coffre_test):
    assert fmv.ecriture_coffre_reel_refusee(fmv.VAULT_PATH_REEL) is True
    assert fmv.ecriture_coffre_reel_refusee(coffre_test / "autre_coffre.dat") is False


def test_save_consulte_le_garde_et_n_ecrit_pas(coffre_test, monkeypatch):
    ecrit = []
    monkeypatch.setattr(fmv, "ecriture_coffre_reel_refusee", lambda chemin: True)
    monkeypatch.setattr(fmv, "_ecrire_fichier_coffre", lambda chemin, data: ecrit.append(chemin))
    assert fmv._save({"X": "y"}) is False
    assert ecrit == []


def test_hors_pytest_comportement_inchange(coffre_test, couches_reelles, monkeypatch):
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    assert fs.get_secret(CLE) is not None
    assert couches_reelles, "hors pytest, les couches reelles restent consultees"
    assert fmv.ecriture_coffre_reel_refusee(fmv.VAULT_PATH_REEL) is False
