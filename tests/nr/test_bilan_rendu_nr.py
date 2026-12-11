"""NR -- bilan de rendu automatique (consigne outils_economie_llm_20261126, SECTION B).

Une tache factice terminee -> UN bilan complet (statut reel, cause, plage de commits, diff --stat, tests joues et
verdict, compte rendu borne avec coupe DITE, verdict de la pre-revue A), emis dans le message de resultat ET
persiste en tete du result ; le veilleur `--task` l'imprime tel quel. Chemin reel, aucun alias.
"""
from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "tools"))

import forge_job_watch_cli as veilleur  # noqa: E402
import forge_task_executor as ex  # noqa: E402


def _git(d, *a):
    r = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(d), *a],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def _depot_factice(tmp_path):
    d = tmp_path / "wt"
    d.mkdir()
    _git(d, "init", "-q", "-b", "alpha")
    (d / "a.txt").write_text("base\n", encoding="utf-8")
    _git(d, "add", "-A")
    _git(d, "commit", "-q", "-m", "base")
    base = _git(d, "rev-parse", "HEAD")
    _git(d, "checkout", "-q", "-b", "tache")
    (d / "tests").mkdir()
    (d / "tests" / "test_x.py").write_text("def test_x():\n    assert True\n", encoding="utf-8")
    _git(d, "add", "-A")
    _git(d, "commit", "-q", "-m", "livraison")
    return d, base


def test_bilan_complet_champs_et_coupe_dite(tmp_path):
    wt, base = _depot_factice(tmp_path)
    long_cr = "compte rendu " * 400
    bilan = ex.composer_bilan_rendu(
        "task_abc", "SUCCESS", None, str(wt), long_cr,
        base=base, tests=["tests/test_x.py"], verdict_tests="VERT",
        pre_revue="REFUS regle=alias_serie tests/test_x.py:3", borne=300)
    for attendu in ("BILAN DE RENDU task_abc", "statut=SUCCESS", "cause=aucune",
                    base[:9], "tests/test_x.py", "1 file changed", "verdict_tests=VERT",
                    "alias_serie", "TRONQUE"):
        assert attendu in bilan, attendu
    assert "sur %d" % len(long_cr) in bilan          # la coupe dit combien


def test_inconnu_n_est_pas_non(tmp_path):
    bilan = ex.composer_bilan_rendu("t1", "FAILURE", "NON_LIVRE", str(tmp_path / "absent"), "x")
    assert "cause=NON_LIVRE" in bilan
    assert "plage=ILLISIBLE" in bilan
    assert "verdict_tests=NON_RENSEIGNE" in bilan
    assert "pre_revue=NON_RENSEIGNEE" in bilan


def test_tache_factice_terminee_un_bilan_sans_appel_supplementaire(tmp_path, monkeypatch):
    wt, base = _depot_factice(tmp_path)
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, status TEXT, result TEXT, cause_echec TEXT, "
              "updated_at TEXT, next_retry_at TEXT, attempt INTEGER, description TEXT)")
    c.execute("INSERT INTO tasks (id, status, description) VALUES ('t_fact', 'running', ?)",
              ('x [LIVRABLE_CONTRAT] {"livrable": {"type": "tests_verts", "chemins": ["tests/test_x.py"]}}',))
    c.commit()
    c.close()

    def _db_temp():
        k = sqlite3.connect(db)
        k.row_factory = sqlite3.Row
        return k

    appels = []
    monkeypatch.setattr(ex, "_db", _db_temp)
    monkeypatch.setattr(ex, "_hub_call", lambda tool, args, token, timeout=30: appels.append((tool, args)) or {})
    monkeypatch.setattr(ex, "_tenter_relance_apres_red", lambda *a, **k: None)
    monkeypatch.setattr(ex, "_base_de_livraison", lambda workdir: base)

    ex._clore_delegation("t_fact", "tok", True, "fait\n{\"intent\":\"OK_DONE\"}", workdir=str(wt))

    assert len(appels) == 1                                   # UN seul message vers l'emetteur
    payload = json.loads(appels[0][1]["result"])
    assert "BILAN DE RENDU t_fact" in payload["bilan"]
    assert base[:9] in payload["bilan"]
    assert "pre_revue=" in payload["bilan"]

    lignes = []
    rc = veilleur.surveiller_tache("t_fact", 600, 5, 1, ecrire=lignes.append, db=db,
                                   horloge=lambda: 0, dormir=lambda s: None)
    assert rc == 0
    sortie = "\n".join(lignes)
    assert "BILAN DE RENDU t_fact" in sortie and "1 file changed" in sortie
    assert sortie.count("BILAN DE RENDU") == 1


def test_bilan_en_tete_preserve_statut_livraison_et_json_veilleur(tmp_path):
    wt, base = _depot_factice(tmp_path)
    bilan = ex.composer_bilan_rendu("t_json", "SUCCESS", None, str(wt), "ok | [RIEN PRODUIT] cite", base=base)
    detail = "[effet observe] commits produits : 1 (%s..%s) ; fichiers non commites : 0 | livre" % (
        base[:9], _git(wt, "rev-parse", "HEAD")[:9])
    assert ex._statut_livraison(True, bilan + "\n\n" + detail) == "SUCCESS"

    db = tmp_path / "tasks_json.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, status TEXT, result TEXT, cause_echec TEXT)")
    c.execute("INSERT INTO tasks (id, status, result) VALUES ('t_json', 'done', ?)",
              (json.dumps({"intent": "OK_DONE", "status_code": "SUCCESS", "bilan": bilan}),))
    c.commit()
    c.close()

    lignes = []
    rc = veilleur.surveiller_tache("t_json", 600, 5, 1, ecrire=lignes.append, db=db,
                                   horloge=lambda: 0, dormir=lambda s: None)
    assert rc == 0
    sortie = "\n".join(lignes)
    assert "BILAN DE RENDU t_json" in sortie
    assert "1 file changed" in sortie
    assert sortie.count("BILAN DE RENDU") == 1
