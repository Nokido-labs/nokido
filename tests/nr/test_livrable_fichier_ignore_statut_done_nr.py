"""NR 29/11 : un livrable `fichier` present sous un chemin IGNORE par git clot la tache `done`, pas `failed`.

Paye : LAT-A (job_8747f620) et LAT-D (job_88bc8524) ont livre sous sandbox/workspace/.../lat/ (ignore, sauvegarde par le
reconciliateur) et sont restes `failed` : `_juger_livraison` admettait le chemin, puis `_classer_aucun_effet` (0 commit,
aucun pointer_ref) et `_statut_livraison` (0 commit, 0 fichier) le rabattaient. La chaine jouee ici est celle des voies.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import forge_task_executor as T  # noqa: E402

X = "sandbox/workspace/lat/kernel_lat_a.py"
RAPPORT = 'Mesures de latence terminees, noyau ecrit et verifie.\n{"intent": "OK_DONE"}'


def _git(d, *a):
    subprocess.run(["git", "-C", str(d), "-c", "user.email=a@b.c", "-c", "user.name=t", *a],
                   check=True, capture_output=True)


def _depot(tmp_path):
    d = tmp_path / "wt"
    d.mkdir()
    _git(d, "init", "-q")
    (d / ".gitignore").write_text("sandbox/workspace/\n", encoding="utf-8")
    _git(d, "add", "-A")
    _git(d, "commit", "-q", "-m", "init")
    return d


def _desc(type_, chemins):
    contrat = json.dumps({"livrable": {"type": type_, "chemins": chemins}})
    return "[LIVRABLE_CONTRAT] %s\nMesurer la latence." % contrat


@pytest.fixture(params=["agy", "autres_voies"])
def voie(request):
    """AGY juge puis clot ; les autres voies passent en plus par `_classer_aucun_effet`."""
    return request.param


def _clore(tmp_path, monkeypatch, voie, type_="fichier", chemins=(X,), contenu="x = 1\n", detail=RAPPORT,
           produit=X):
    """Rend (ok juge, effet, ok ecrit en base, statut) apres la chaine d'une voie de delegation."""
    d = _depot(tmp_path)
    avant = T._etat_git(str(d))
    if produit:
        p = d / produit
        p.parent.mkdir(parents=True)
        p.write_text(contenu, encoding="utf-8")
    desc = _desc(type_, list(chemins))
    ok, effet, rendu = T._juger_livraison(True, detail, str(d), avant, desc=desc)
    if voie != "agy":
        ok, effet = T._classer_aucun_effet(ok, effet, detail, desc, rendu)
    if "RIEN_PRODUIT" in effet:      # regle de `_finaliser_effet`, sans son ecriture en base
        ok = False

    ecrit = {}

    class _Conn:
        def close(self):
            pass

    monkeypatch.setattr(T, "_db", lambda: _Conn())
    monkeypatch.setattr(T, "_mark_done", lambda conn, tid, det, o, **k: ecrit.update(ok=o))
    monkeypatch.setattr(T, "_noter_cause_echec", lambda *a, **k: None)
    monkeypatch.setattr(T, "_manifester_livraison", lambda *a, **k: [])
    monkeypatch.setattr(T, "_hub_call", lambda *a, **k: None)
    monkeypatch.setattr(T, "_tenter_relance_apres_red", lambda *a, **k: None)
    complet = "%s | %s" % (effet, detail)
    T._clore_delegation("job_nr", "jeton", ok, complet, intent=rendu, workdir=str(d), verdict=effet)
    return ok, effet, ecrit["ok"], T._statut_livraison(ok, complet, rendu)


def test_fichier_ignore_present_donne_done(tmp_path, monkeypatch, voie):
    ok, effet, en_base, statut = _clore(tmp_path, monkeypatch, voie)
    assert "commits produits : 0" in effet and X in effet
    assert ok is True, effet
    assert "[AUCUN EFFET]" not in effet
    assert statut == "SUCCESS", effet
    assert en_base is True


@pytest.mark.parametrize("cas", [
    {"produit": None},                                                  # X absent
    {"produit": "sandbox/workspace/lat/autre.py"},                      # un autre fichier ignore, pas X
    {"chemins": (X, "sandbox/workspace/lat/manquant.md")},              # contrat servi a moitie
    {"contenu": ""},                                                    # X vide
    {"type_": "commit"},                                                # contrat commit sans commit
    {"detail": 'Bloque.\n{"intent": "ERR_INTERNAL"}'},                  # echec declare par l'agent
], ids=["absent", "autre", "partiel", "vide", "commit", "echec_declare"])
def test_gardes_restent_en_echec(tmp_path, monkeypatch, voie, cas):
    ok, effet, en_base, statut = _clore(tmp_path, monkeypatch, voie, **cas)
    # la voie AGY garde ok=True au jugement sur certains gardes : c'est la cloture qui decide
    if voie != "agy":
        assert ok is False, effet
    assert en_base is False
    assert statut != "SUCCESS", effet


def test_marque_citee_par_l_agent_sans_effet():
    effet = "[effet observe] commits produits : 0 (a..a) ; fichiers non commites : 0"
    assert T._statut_livraison(True, "%s | [LIVRABLE IGNORE] fait" % effet) == "FAILURE"
