"""NR 20/11 -- le registre des surfaces indisponibles ne ferme pas une surface des jours sans la re-sonder, et dit QUELLE
erreur l'a fermee. Mesure : OLLAMA_CLOUD ecarte du 7/11 au 1/12 sur un « quota exceeded » jamais re-teste ; MISTRAL 7 j
par une entree manuelle. Registre factice en tmp_path : jamais le registre reel."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "app"), str(ROOT)]

import forge_task_executor as E  # noqa: E402
import pytest  # noqa: E402

T0 = 1_800_000_000.0
J = 86400.0


@pytest.fixture()
def reg(tmp_path, monkeypatch):
    p = tmp_path / "surfaces_indisponibles.json"
    monkeypatch.setattr(E, "_FICHIER_INDISPO", p)
    E.reinitialiser_surfaces_indisponibles()
    yield p
    E.reinitialiser_surfaces_indisponibles()


def _ecrire(p, d):
    p.write_text(json.dumps(d), encoding="utf-8")


def _lire(p):
    return json.loads(p.read_text(encoding="utf-8"))


def test_lever_garde_l_entree_ramene_jusqu_a_et_ecrit_levee(reg):
    _ecrire(reg, {"X": {"marque": T0, "motif": "quota exceeded", "jusqu_a": T0 + 20 * J}})
    assert E.lever_surface_indisponible("x", "owner", "re-sonder") is True
    e = _lire(reg)["X"]
    assert e["motif"] == "quota exceeded" and e["jusqu_a_avant_levee"] == T0 + 20 * J
    assert e["jusqu_a"] < T0 + 20 * J
    assert e["levee"]["par"] == "owner" and e["levee"]["raison"] == "re-sonder" and "quand" in e["levee"]
    assert E.surface_est_indisponible("X", maintenant=e["jusqu_a"] + 1) is None
    assert not reg.with_suffix(".tmp").exists()


def test_lever_entree_absente_ne_cree_rien(reg):
    _ecrire(reg, {})
    assert E.lever_surface_indisponible("Y", "owner", "r") is False
    assert _lire(reg) == {}


def test_echeance_sans_source_lue_devient_a_resonder_une_seule_sonde(reg):
    _ecrire(reg, {"O": {"marque": T0, "motif": "quota exceeded", "jusqu_a": T0 + 20 * J, "classe": "QUOTA"}})
    assert E.surface_est_indisponible("O", maintenant=T0 + 3600) == "quota exceeded"
    t = T0 + E.INDISPO_DEFAUT_S + 10
    assert E.surface_est_indisponible("O", maintenant=t) is None          # la sonde passe
    assert E.surface_est_indisponible("O", maintenant=t + 5) is not None  # pas deux sondes en meme temps


def test_sonde_echouee_reconduit_par_nouvelle_marque(reg):
    _ecrire(reg, {"O": {"marque": T0, "motif": "quota exceeded", "jusqu_a": T0 + 20 * J}})
    t = T0 + E.INDISPO_DEFAUT_S + 10
    assert E.surface_est_indisponible("O", maintenant=t) is None
    E.marquer_surface_indisponible("O", "quota exceeded (journal)", jusqu_a=t + 20 * J)
    assert "sonde_le" not in _lire(reg)["O"]


def test_echeance_lue_dans_le_message_reste_respectee(reg):
    motif = "usage limit, try again at Nov 17th, 2026 1:38 PM"
    _ecrire(reg, {"C": {"marque": T0, "motif": motif, "jusqu_a": T0 + 20 * J}})
    assert E.surface_est_indisponible("C", maintenant=T0 + 2 * E.INDISPO_DEFAUT_S) == motif
    _ecrire(reg, {"C": {"marque": T0, "motif": "x", "jusqu_a": T0 + 20 * J, "echeance_lue": True}})
    assert E.surface_est_indisponible("C", maintenant=T0 + 2 * E.INDISPO_DEFAUT_S) == "x"


@pytest.mark.parametrize("msg,classe", [
    ("quota exceeded (journal OpenCode)", "QUOTA"),
    ("HTTP 429 too many requests", "QUOTA"),
    ("You've hit your usage limit", "QUOTA"),
    ("billing_api_budget_exhausted", "BUDGET"),
    ("402 payment required", "BUDGET"),
    ("tier_not_allowed for this model", "PALIER"),
    ("403 forbidden", "PALIER"),
    ("Authentication required: provider authentication required", "AUTH"),
    ("panne etrange", "INCONNU"),
    ("", "INCONNU"),
])
def test_classe_deduite_du_message(msg, classe):
    assert E.classer_indisponibilite(msg) == classe


def test_classe_qualite_pour_entree_manuelle(reg):
    assert E.classer_indisponibilite("FABRICATION mesuree", manuel=True) == "QUALITE"
    E.marquer_surface_indisponible("M", "FABRICATION mesuree", jusqu_a=T0 + J, manuel=True)
    assert _lire(reg)["M"]["classe"] == "QUALITE"


def test_marque_ecrit_classe_et_echeance_lue(reg):
    E.marquer_surface_indisponible("Q", "429 quota exceeded", jusqu_a=T0 + J, echeance_lue=True)
    e = _lire(reg)["Q"]
    assert e["classe"] == "QUOTA" and e["echeance_lue"] is True
