"""NR 15/11 -- noyau d'orchestration (tasks.db + forge_task_executor) : une dependance perdue se DIT, une tache
failed se remet en file SANS changer d'id.

Mesures du 15/11 (choix owner : tasks.db + tools/forge_task_executor.py = noyau d'orchestration unique) :
(3) job_bf9bc6ae (`pending`) dependait de job_c836c1bd (`failed`) : l'enfant restait `pending` A VIE, muet ;
(4) aucune transition de remise en file : il a fallu CLONER la consigne, ce qui casse `depend_de` ;
(5) `task action=status` rendait status=failed ET statut_jobs_state=pending : deux etats pour la meme tache.

Contrats prouves ici, sur une tasks.db JETABLE (tmp_path), avec les VRAIES fonctions :
(a) une entree PERDUE (failed, done-en-echec, inconnue) fait passer l'enfant en BLOQUE_PAR_DEPENDANCE explicite,
    motif ECRIT en base ; jamais `pending` muet, jamais `failed` ; une entree EN COURS ne fige pas l'enfant ;
(b) requeuter une tache `failed` GARDE son id : pending, attempt+1, cause gardee, detail precedent lisible ;
    l'enfant bloque redevient eligible, sans clone ;
(c) `task action=status` rend le statut de tasks.db et l'ecart jobs_state est NOMME (`statut_jobs_state`).
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
import sys
import types
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app"), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_task_executor as E  # noqa: E402
import nokido_agent.app.forge_jobid as J  # noqa: E402
from nokido_agent.app.forge_mcp_registry import ToolRegistry  # noqa: E402

pytestmark = pytest.mark.timeout(30)

AGENT = "OPENCODE_GLM"
PARENT = "job_c836c1bd_20261115_claude_task_assign"
ENFANT = "job_bf9bc6ae_20261115_opencode_task_assign"

_SCHEMA = (
    "CREATE TABLE tasks (id TEXT PRIMARY KEY, description TEXT, agent TEXT, status TEXT DEFAULT 'pending',"
    " result TEXT, created_at TEXT, updated_at TEXT, job_id TEXT, from_agent TEXT, depend_de TEXT,"
    " cause_echec TEXT, attempt INTEGER DEFAULT 0, checkpoint TEXT DEFAULT '{}', lease_until TEXT,"
    " progress_at TEXT, garde INTEGER DEFAULT 0, exec_pid INTEGER, exec_cree REAL)"
)


@pytest.fixture()
def base(tmp_path, monkeypatch):
    """tasks.db jetable ; le bus d'essaim est coupe (aucun test n'ecrit sandbox/reflexion.jsonl)."""
    monkeypatch.setenv("NOKIDO_BUS_TACHES", "0")
    monkeypatch.setattr(E, "TASKS_DB", tmp_path / "tasks.db")
    monkeypatch.setattr(E, "_BLOQUEES_DITES", set())
    c = sqlite3.connect(tmp_path / "tasks.db")
    c.execute(_SCHEMA)
    c.commit()
    c.close()
    return tmp_path / "tasks.db"


def _tache(chemin, tid, statut, depend_de=None, cause="", result="", attempt=0, agent=AGENT):
    c = sqlite3.connect(chemin)
    c.execute(
        "INSERT INTO tasks (id, description, agent, status, result, created_at, updated_at, job_id, depend_de,"
        " cause_echec, attempt) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (tid, "consigne de " + tid, agent, statut, result, tid, tid, tid,
         json.dumps(depend_de) if depend_de else None, cause or None, attempt),
    )
    c.commit()
    c.close()


def _lire(chemin, tid):
    c = sqlite3.connect(chemin)
    try:
        return c.execute("SELECT status, attempt, cause_echec, result FROM tasks WHERE id=?", (tid,)).fetchone()
    finally:
        c.close()


def _maj(chemin, tid, **champs):
    sets = ", ".join("%s=?" % k for k in champs)
    c = sqlite3.connect(chemin)
    c.execute("UPDATE tasks SET %s WHERE id=?" % sets, (*champs.values(), tid))
    c.commit()
    c.close()


def _servis(chemin):
    c = sqlite3.connect(chemin)
    try:
        return [r[0] for r in E._fetch_batch(c, AGENT)]
    finally:
        c.close()


# ------------------------------------------------------------------ (a) entree perdue
def test_entree_failed_enfant_bloque_et_dit_sa_cause_en_base(base):
    """Mesure (3) : l'enfant d'un parent `failed` ne reste plus `pending` en silence."""
    _tache(base, PARENT, "failed", cause="NON_LIVRE", result="[REFUS] rien produit")
    _tache(base, ENFANT, "pending", depend_de=[PARENT])

    assert ENFANT not in _servis(base), "une entree non livree ne doit jamais etre servie"

    statut, _att, _cause, result = _lire(base, ENFANT)
    # 26/11 : entree terminale failed -> echec NOMME de l'enfant (DEPENDANCE_ECHOUEE:<id>).
    assert statut == "failed" and "DEPENDANCE_ECHOUEE:" + PARENT in (result or ""), (statut, result)


def test_entree_done_mais_non_livree_bloque_aussi(base):
    """Une entree `done` avec cause_echec ne repartira pas seule non plus : meme contrat."""
    _tache(base, PARENT, "done", cause="QUOTA", result="quota epuise")
    _tache(base, ENFANT, "pending", depend_de=[PARENT])

    assert ENFANT not in _servis(base)
    statut, _att, _cause, result = _lire(base, ENFANT)
    assert statut == "BLOQUE_PAR_DEPENDANCE"
    assert PARENT in result and "QUOTA" in result


def test_entree_inconnue_bloque_avec_cause(base):
    """Une entree absente de tasks.db ne deviendra jamais done : l'enfant le DIT au lieu d'attendre a vie."""
    _tache(base, ENFANT, "pending", depend_de=["job_fantome_absent"])

    assert ENFANT not in _servis(base)
    statut, _att, _cause, result = _lire(base, ENFANT)
    assert statut == "BLOQUE_PAR_DEPENDANCE" and "job_fantome_absent:inconnue" in result


def test_entree_en_cours_ne_fige_pas_l_enfant(base):
    """Une dependance qui PROGRESSE (running) reste une attente normale : l'enfant reste pending, pas bloque."""
    _tache(base, PARENT, "running")
    _tache(base, ENFANT, "pending", depend_de=[PARENT])

    assert ENFANT not in _servis(base)
    assert _lire(base, ENFANT)[0] == "pending", "une entree en cours ne doit pas figer l'enfant en BLOQUE"


def test_entree_completed_est_livree(base):
    """`completed` (vocabulaire de l'executeur) est une livraison au meme titre que `done` : l'enfant est servi."""
    _tache(base, PARENT, "completed", result="livre")
    _tache(base, ENFANT, "pending", depend_de=[PARENT])

    assert ENFANT in _servis(base)


# ------------------------------------------------------------------ (b) remise en file
def test_remise_en_file_garde_l_id_et_reveille_l_enfant(base):
    """Mesure (4) : relancer une tache `failed` sans CLONER -- meme id, attempt+1, cause gardee, chaine vivante."""
    _tache(base, PARENT, "failed", cause="NON_LIVRE", result="[REFUS] rien produit", attempt=1)
    _tache(base, ENFANT, "pending", depend_de=[PARENT])
    _maj(base, ENFANT, status="BLOQUE_PAR_DEPENDANCE")  # etat bloque pose directement (cf. (a), 26/11)
    assert _lire(base, ENFANT)[0] == "BLOQUE_PAR_DEPENDANCE"

    r = E.requeuter_tache(PARENT, motif="relance owner 15/11")

    assert r["ok"] is True and r["task_id"] == PARENT, r
    statut, attempt, cause, result = _lire(base, PARENT)
    assert statut == "pending", "la remise en file garde l'id et remet la MEME tache en pending"
    assert attempt == 2, "attempt doit dire la tentative supplementaire (1 -> 2), lu %r" % attempt
    assert cause == "NON_LIVRE", "la cause precedente doit etre GARDEE (diagnostic), lu %r" % cause
    assert "[REFUS] rien produit" in (result or "") and "REMISE EN FILE" in (result or ""), \
        "le detail precedent reste lisible, precede du motif de remise en file : %r" % result

    assert _lire(base, ENFANT)[0] == "pending", "l'enfant bloque doit redevenir eligible (pending), sans clone"
    assert r.get("enfants_reveilles") and ENFANT in r["enfants_reveilles"], r

    # La chaine repart vraiment : l'entree livre, l'enfant est SERVI (aucun id neuf, aucune consigne clonee).
    _maj(base, PARENT, status="done", cause_echec=None)
    assert ENFANT in _servis(base)


def test_remise_en_file_cascade_sur_les_enfants_bloques(base):
    """Un petit-fils bloque derriere un enfant bloque est reveille par la meme transition (la chaine entiere repart)."""
    _tache(base, PARENT, "failed", cause="NON_LIVRE")
    _tache(base, ENFANT, "pending", depend_de=[PARENT])
    _tache(base, "job_petit_fils", "pending", depend_de=[ENFANT])
    _maj(base, ENFANT, status="BLOQUE_PAR_DEPENDANCE")
    _maj(base, "job_petit_fils", status="BLOQUE_PAR_DEPENDANCE")

    r = E.requeuter_tache(PARENT)

    assert r["ok"] is True
    assert _lire(base, ENFANT)[0] == "pending"
    assert _lire(base, "job_petit_fils")[0] == "pending"


def test_remise_en_file_refuse_un_etat_non_echoue(base):
    """Transition NOMMEE : on ne remet en file que ce qui a echoue ; le refus se lit, l'etat ne bouge pas."""
    _tache(base, PARENT, "running")

    r = E.requeuter_tache(PARENT)

    assert r["ok"] is False and "running" in r["refus"], r
    assert _lire(base, PARENT)[0] == "running"


def test_remise_en_file_refuse_un_id_absent(base):
    r = E.requeuter_tache("job_qui_n_existe_pas")

    assert r["ok"] is False and "absente" in r["refus"], r


# ------------------------------------------------------------------ (c) une seule source de statut
def _ctx(statut):
    return types.SimpleNamespace(job_id=PARENT, status=statut, agent=AGENT, intent_type="TASK",
                                 result_summary=None, error=None)


def _registry(chemin):
    return types.SimpleNamespace(_task_db=lambda: sqlite3.connect(chemin))


def _status(chemin, tid):
    return json.loads(asyncio.run(ToolRegistry.handle_task_status(_registry(chemin), {"task_id": tid},
                                                                  "CLAUDE", 1)))


def test_task_status_rend_tasks_db_et_nomme_l_ecart_jobs_state(base, monkeypatch):
    """Mesure (5) : status = tasks.db (failed) ; jobs_state a l'assignment (pending) est NOMME, jamais substitue."""
    _tache(base, PARENT, "failed", cause="NON_LIVRE")
    monkeypatch.setattr(J, "load_job", lambda jid: _ctx("pending"))

    rep = _status(base, PARENT)

    assert rep["status"] == "failed", "le statut rendu est celui de tasks.db (source unique)"
    assert rep["statut_jobs_state"] == "pending", "l'ecart jobs_state doit etre DIT, pas cache"


def test_task_status_rend_le_nouvel_etat_bloque_par_dependance(base):
    """Le nouvel etat du noyau est visible par la MEME voie (tasks.db), pas seulement en base."""
    _tache(base, ENFANT, "pending", depend_de=["job_fantome_absent"])
    _servis(base)

    rep = _status(base, ENFANT)

    assert rep["status"] == "BLOQUE_PAR_DEPENDANCE", rep
