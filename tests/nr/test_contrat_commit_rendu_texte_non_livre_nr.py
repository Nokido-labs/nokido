"""NR 19/11 : une tache WORKER dont la consigne porte un contrat commit/fichier/tests_verts ne finit pas done sur un
rendu de texte seul (job_e6176efd, job_09d76435). Sans contrat ou contrat aucun : comportement inchange."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_task_executor as T  # noqa: E402

TEXTE = "Voici une reponse longue en texte avec un bloc de code explicatif sans effet reel."


def _tache(type_=None):
    d = "Ecris le module et commite le resultat dans le depot, merci beaucoup."
    if type_:
        d += "\n[LIVRABLE_CONTRAT] " + json.dumps({"livrable": {"type": type_, "chemins": ["a.py", "b.py"]}})
    return {"agent": "WORKER", "description": d, "id": "job_test"}


def _lancer(monkeypatch, type_):
    monkeypatch.setattr(T, "_ask", lambda p, m, t: (True, TEXTE))
    monkeypatch.setattr(T.time, "sleep", lambda s: None)
    return T.process_task(_tache(type_), "tok")


def test_commit_texte_seul_est_non_livre(monkeypatch):
    for t in ("commit", "fichier", "tests_verts"):
        ok, detail = _lancer(monkeypatch, t)
        assert ok is False, t
        assert T.classer_cause_echec(detail) == "NON_LIVRE", t


def test_contrat_aucun_reste_done(monkeypatch):
    ok, detail = _lancer(monkeypatch, "aucun")
    assert ok is True and detail.startswith("[groq]")


def test_sans_contrat_reste_done(monkeypatch):
    ok, detail = _lancer(monkeypatch, None)
    assert ok is True and detail.startswith("[groq]")


def test_commit_refuse_avant_appel_fournisseur(monkeypatch):
    appels = []
    monkeypatch.setattr(T, "_ask", lambda p, m, t: (appels.append(p), (True, TEXTE))[1])
    monkeypatch.setattr(T.time, "sleep", lambda s: None)
    ok, detail = T.process_task(_tache("commit"), "tok")
    assert ok is False
    assert T.classer_cause_echec(detail) == "NON_LIVRE"
    assert appels == []
    appels.clear()
    ok, detail = T.process_task(_tache("aucun"), "tok")
    assert ok is True and len(appels) == 1
