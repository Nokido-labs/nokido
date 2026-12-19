"""NR (16/12) -- CI publique « Installation complete », run 49579387097 : paquet_premiere_requete_cli FAIL avec rc 0,
mais la CI ne montrait que les 900 derniers caracteres de la sortie, ou le critere PASSAIT. La cause etait hors de la
fenetre. Le controle nomme desormais la cause (marqueur absent, ancien nom + contexte) dans son detail.
Banc de rejeu repris de la livraison AGY 08b335107 (rejetee : son NR rejouait la seule fenetre visible)."""
from __future__ import annotations

import importlib.util
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
FENETRE_CI = '#   pip install "nokido-agent[full]"  # tout sauf dev/bench\n#   pip install "nokido-agent[all]"'


def _charger():
    spec = importlib.util.spec_from_file_location("acceptance_motif_nr", RACINE / "tools" / "forge_install_acceptance.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.R.clear()
    return m


def _rejouer(monkeypatch, rc, sortie):
    m = _charger()
    monkeypatch.setattr(m, "_bin", lambda nom: nom)
    monkeypatch.setattr(m, "_sh_p", lambda cmd, timeout=180: (rc, sortie))
    m.R["paquet_hub"] = {"etat": "PASS"}
    m._p_premiere_requete_cli()
    return m.R["paquet_premiere_requete_cli"]


def _detail(res):
    return str(res.get("detail") or res.get("preuve") or res)


def test_ancien_nom_hors_fenetre_est_nomme(monkeypatch):
    sortie = "## Migration\npip install laforge-agent (ancien nom)\n" + ("x" * 1200) + "\n" + FENETRE_CI
    res = _rejouer(monkeypatch, 0, sortie)
    assert res["etat"] == "FAIL"
    assert "ancien nom 'laforge-agent'" in _detail(res), res


def test_fenetre_ci_seule_passe(monkeypatch):
    assert _rejouer(monkeypatch, 0, FENETRE_CI)["etat"] == "PASS"


def test_marqueur_absent_est_nomme(monkeypatch):
    res = _rejouer(monkeypatch, 0, "Nokido is a local-first AI organism.")
    assert res["etat"] == "FAIL" and "marqueur(s) absent(s)" in _detail(res), res


def test_refus_est_nomme(monkeypatch):
    res = _rejouer(monkeypatch, 0, "GATE_DENIED: ring 3\n" + FENETRE_CI)
    assert res["etat"] == "FAIL" and "refus GATE_DENIED" in _detail(res), res
