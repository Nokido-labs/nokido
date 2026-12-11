"""NR 27/11 (owner « tu captes les logs temps reel de ces executants au moins ? ») : `--task` ne suivait que le
STATUT ; DeepSeek puis MiMo ont touche leur limite gratuite (-32603) et tourne de modele sans qu'aucune ligne ne
remonte. Le veilleur lit desormais les lignes NOUVELLES du journal de l'executeur de la tache et emet celles qui
citent la tache ET un evenement (limite, rotation, 429, -32603, tour, erreur), sans doublon ni passe."""
import importlib.util
import sqlite3
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
TID = "job_0d4e96c9_1795782908_oauth_nkc_nb_cvt_task_assign"


def _module():
    spec = importlib.util.spec_from_file_location("forge_job_watch_cli_nr_journal",
                                                  RACINE / "tools" / "forge_job_watch_cli.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _db(tmp_path):
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, agent TEXT, status TEXT, result TEXT, cause_echec TEXT,"
              " progress_at TEXT, depend_de TEXT, created_at TEXT)")
    c.execute("INSERT INTO tasks VALUES (?, 'OPENCODE_DEFAUT2', 'running', '', NULL, NULL, NULL, '2026-11-27')",
              (TID,))
    c.commit(); c.close()
    return db


def test_evenement_du_journal_emis_une_fois_sans_le_passe(tmp_path):
    m = _module()
    db = _db(tmp_path)
    logs = tmp_path / "logs"; logs.mkdir()
    j = logs / "task_executor_opencode_defaut2.log"
    j.write_text("ancien : limite gratuite de x -> modele suivant pour %s\n" % TID[:24], encoding="utf-8")
    sorties, tours = [], {"n": 0}

    def dormir(_s):
        tours["n"] += 1
        if tours["n"] == 1:
            with j.open("a", encoding="utf-8") as f:
                f.write("13:55 WARNING [opencode] OPENCODE_DEFAUT2 : limite gratuite de opencode/deepseek-v4.1-flash-free"
                        " -> modele suivant pour %s\n" % TID[:24])
                f.write("13:55 WARNING limite gratuite de y -> modele suivant pour job_autre_tache_000000000\n")
                f.write("13:55 INFO bruit sans evenement pour %s\n" % TID[:24])
        elif tours["n"] == 3:
            c = sqlite3.connect(db); c.execute("UPDATE tasks SET status='done'"); c.commit(); c.close()

    t = {"v": 0.0}

    def horloge():
        t["v"] += 1.0
        return t["v"]

    m.surveiller_tache(TID, gel_s=10_000, max_s=10_000, intervalle=1, ecrire=sorties.append, db=db,
                       horloge=horloge, dormir=dormir, pouls_dir=tmp_path, journaux_dir=logs)
    journal = [s for s in sorties if "JOURNAL" in s]
    assert len(journal) == 1, sorties
    assert "deepseek-v4.1-flash-free" in journal[0] and "modele suivant" in journal[0]
    assert not any("ancien" in s or "job_autre" in s or "bruit" in s for s in sorties)


def test_journal_absent_ne_casse_pas_le_veilleur(tmp_path):
    m = _module()
    db = _db(tmp_path)
    c = sqlite3.connect(db); c.execute("UPDATE tasks SET status='done'"); c.commit(); c.close()
    sorties = []
    rc = m.surveiller_tache(TID, gel_s=60, max_s=60, intervalle=1, ecrire=sorties.append, db=db,
                            horloge=lambda: 1.0, dormir=lambda s: None, pouls_dir=tmp_path,
                            journaux_dir=tmp_path / "absent")
    assert rc == 0 and any("TERMINALE" in s for s in sorties)
