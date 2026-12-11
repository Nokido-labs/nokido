"""NR -- une tache `pending` qui attend son tour derriere une autre tache RUNNING du meme agent est EN_FILE, pas
FIGEE (27/11 : 3 explorateurs du panel AGY dits « FIGEE » apres 15 min de file, l'executeur traitant une autre tache).
Sans aucune tache running pour cet agent, le gel reste vrai (executeur arrete = alerte)."""
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from nokido_agent.tools import forge_job_watch_cli as W
except ImportError:  # pragma: no cover
    from tools import forge_job_watch_cli as W


def _base(tmp_path, lignes):
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, description TEXT, agent TEXT, status TEXT, result TEXT)")
    c.executemany("INSERT INTO tasks (id, description, agent, status, result) VALUES (?, '', ?, ?, '')", lignes)
    c.commit()
    c.close()
    return db


def _surveiller(db, tid):
    t = {"v": 0.0}
    sortie = []
    W.surveiller_tache(tid, gel_s=60, max_s=300, intervalle=30, ecrire=sortie.append, db=db,
                       horloge=lambda: t["v"], dormir=lambda s: t.__setitem__("v", t["v"] + s),
                       pouls_dir=db.parent)
    return "\n".join(sortie)


def test_pending_derriere_une_tache_running_du_meme_agent_est_en_file(tmp_path):
    db = _base(tmp_path, [("t_courante", "ANTIGRAVITY", "running"), ("t_file", "ANTIGRAVITY", "pending")])
    out = _surveiller(db, "t_file")
    assert "EN_FILE" in out and "t_courante" in out
    assert "FIGEE" not in out


def test_pending_sans_aucune_tache_running_reste_un_gel(tmp_path):
    db = _base(tmp_path, [("t_seule", "ANTIGRAVITY", "pending"), ("t_autre", "OPENCODE_GLM", "running")])
    out = _surveiller(db, "t_seule")
    assert "FIGEE" in out
