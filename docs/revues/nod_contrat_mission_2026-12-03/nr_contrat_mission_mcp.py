"""NR du contrat de mission MCP (revue owner 03/12, v3). PIECE DE REVUE : a l'application, ce fichier devient
tests/nr/test_contrat_mission_mcp_nr.py (nom actuel non collecte par pytest, volontairement).

Constat (code vivant) : filtre du claim = `args.agent or agent` (revendication au nom d'un autre) ; claim `WHERE id=?`
seul ; ni detenteur, ni bail, ni garde ; restitution sans controle, effets annexes (scorecard, dep_manager
dry_run=False, notification, RAG) AVANT toute ecriture de statut ; assign `INSERT OR REPLACE` ecrase une mission en
vol. Contrat : fencing = `garde` (+1 par claim), `attempt` intact ; `detenteur` = principal authentifie ;
`detenteur_declare` = declarations ; acceptation durable par ecriture conditionnelle AVANT tout effet ; bail renouvele
sous garde ; reprise par le reconciliateur existant `forge_task_executor.reclaim_expired` ; lien `besoin_ref`.
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

def _racine() -> Path:
    """Racine Nokido sans chemin machine : NOKIDO_ROOT, sinon le premier parent qui porte app/forge_mcp_registry.py."""
    import os
    if os.environ.get("NOKIDO_ROOT"):
        return Path(os.environ["NOKIDO_ROOT"])
    for p in Path(__file__).resolve().parents:
        if (p / "app" / "forge_mcp_registry.py").is_file():
            return p
    raise RuntimeError("racine Nokido introuvable : definir NOKIDO_ROOT")


ROOT = _racine()
sys.path.insert(0, str(ROOT))
from nokido_agent.app.forge_mcp_registry import ToolRegistry  # noqa: E402

NOD = "OAUTH_NKC_NODTEST"
AUTRE = "OAUTH_NKC_AUTRE"
TASKS_DB_REEL = ROOT / "sandbox" / "tasks.db"
_SCHEMA_REPLI = ("CREATE TABLE tasks (id TEXT PRIMARY KEY, description TEXT, agent TEXT, status TEXT, result TEXT,"
                 " created_at TEXT, updated_at TEXT, job_id TEXT, from_agent TEXT, scorecard_json TEXT,"
                 " lease_until TEXT, attempt INTEGER DEFAULT 0, garde INTEGER DEFAULT 0, from_ring INTEGER,"
                 " reaffectations TEXT, executant_observe TEXT, exec_pid INTEGER, exec_cree REAL, progress_at TEXT,"
                 " checkpoint TEXT, motif_attente TEXT, cause_echec TEXT)")
_FMT = "%Y-%m-%dT%H:%M:%S"


def _schema_de_preuve() -> tuple[str, str]:
    """(sql, source). Source `reel` si tasks.db existe : sa lecture qui echoue FAIT ECHOUER le test (aucun repli
    silencieux). Source `repli` seulement si le fichier est absent (clone sans base), et c'est dit."""
    if not TASKS_DB_REEL.exists():
        return _SCHEMA_REPLI, "repli"
    c = sqlite3.connect(f"file:{TASKS_DB_REEL}?mode=ro", uri=True, timeout=2)
    try:
        sql = c.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='tasks'").fetchone()[0]
    finally:
        c.close()
    return sql, "reel"


def _colonnes(db) -> set:
    c = sqlite3.connect(db)
    try:
        return {r[1] for r in c.execute("PRAGMA table_info(tasks)")}
    finally:
        c.close()


def _inserer(db, tid, agent, status="pending", **extra):
    c = sqlite3.connect(db)
    cols = {"id": tid, "description": "lire l'etat du corps et proposer", "agent": agent, "status": status,
            "created_at": datetime.now().isoformat(), "attempt": 0, **extra}
    c.execute(f"INSERT INTO tasks({','.join(cols)}) VALUES({','.join('?' * len(cols))})", tuple(cols.values()))
    c.commit()
    c.close()


def _executer(db, sql, *p):
    c = sqlite3.connect(db)
    c.execute(sql, p)
    c.commit()
    c.close()


def _modules_admission():
    mods = []
    for nom in ("app.forge_lane_admission", "nokido_agent.app.forge_lane_admission"):
        try:
            mods.append(__import__(nom, fromlist=["x"]))
        except ModuleNotFoundError as e:
            if e.name not in (nom, nom.rsplit(".", 1)[0], "app", "nokido_agent"):
                raise   # une dependance cassee du module n'est pas « chemin absent »
    assert mods, "aucun chemin d'import de forge_lane_admission : l'admission n'est pas neutralisee"
    return mods


@pytest.fixture
def reg(tmp_path, monkeypatch):
    db = tmp_path / "sandbox" / "tasks.db"
    db.parent.mkdir(parents=True)
    sql, source = _schema_de_preuve()
    _executer(db, sql)
    _inserer(db, "t1", NOD)
    r = object.__new__(ToolRegistry)
    r.root = tmp_path
    r._task_db = lambda: sqlite3.connect(db, timeout=0.5)
    r.schema_source = source
    # Admission neutre : le test porte le contrat, pas la charge de la machine.
    for mod in _modules_admission():
        monkeypatch.setattr(mod, "estimer_lourdeur", lambda *a, **k: {"est_lourde": False, "lourdeur": "legere"})
        monkeypatch.setattr(mod, "compter_taches_lourdes_en_vol", lambda *a, **k: 0)
    return r, db


def _ligne(db, tid, *cols):
    c = sqlite3.connect(db)
    v = c.execute(f"SELECT {','.join(cols)} FROM tasks WHERE id=?", (tid,)).fetchone()
    c.close()
    return v


def _claim(r, agent=NOD, args=None, ring=1):
    return json.loads(asyncio.run(r.handle_task_claim(args or {}, agent, ring)))


def _rendre(r, agent=NOD, ring=1, **args):
    return json.loads(asyncio.run(r.handle_task_result({"task_id": "t1", "result": "fait", **args}, agent, ring)))


def _renouveler(r, agent=NOD, **args):
    return json.loads(asyncio.run(r.handle_task_renew({"task_id": "t1", **args}, agent, 1)))


_EFFETS = (("forge_quality_gate", "gate_check_result"), ("forge_scorecard", "store_for_task"),
           ("forge_dep_manager", "manage"))


def _sentinelles(monkeypatch, avec_controles=True):
    """Toute fonction a effet de bord de la restitution leve si elle est atteinte."""
    appels = []

    def piege(nom):
        def _f(*a, **k):
            appels.append(nom)
            raise AssertionError(f"effet de bord atteint : {nom}")
        return _f

    cibles = _EFFETS + ((("forge_m2m_protocol", "check"), ("forge_separation", "enforce_separation"))
                        if avec_controles else ())
    for mod, fn in cibles:
        monkeypatch.setattr(__import__(f"nokido_agent.app.{mod}", fromlist=["x"]), fn, piege(fn))
    return appels


def _executor_sur(db, monkeypatch):
    """Le VRAI reconciliateur (forge_task_executor.reclaim_expired), branche sur la base du test."""
    from nokido_agent.tools import forge_task_executor as fte

    def _db():
        c = sqlite3.connect(db, timeout=2)
        c.row_factory = sqlite3.Row
        return c
    monkeypatch.setattr(fte, "_db", _db)
    return fte


def _vieillir(db, heures=3):
    vieux = (datetime.now() - timedelta(hours=heures)).strftime(_FMT)
    _executer(db, "UPDATE tasks SET lease_until=?, progress_at=?, updated_at=? WHERE id='t1'", vieux, vieux, vieux)


# ---------------------------------------------------------------- preuve elle-meme

def test_le_schema_de_preuve_est_identifie(reg):
    r, db = reg
    if TASKS_DB_REEL.exists():
        assert r.schema_source == "reel", "tasks.db present mais schema de repli utilise"
    else:
        pytest.skip("tasks.db absent : preuve sur le schema de REPLI (dit, pas cache)")
    assert {"lease_until", "attempt", "garde"} <= _colonnes(db), "schema reel sans les colonnes du bail"


# ---------------------------------------------------------------- claim

def test_claim_pose_detenteur_bail_garde_sans_toucher_attempt_ni_executant(reg):
    r, db = reg
    rep = _claim(r, args={"instance": "nod-1", "session": "s9", "pid": 4242, "hote": "pc"})
    assert rep["ok"] is True
    det, decl, bail, garde, attempt, obs = _ligne(db, "t1", "detenteur", "detenteur_declare", "lease_until",
                                                  "garde", "attempt", "executant_observe")
    assert det == NOD, "principal authentifie absent"
    assert json.loads(decl) == {"instance": "nod-1", "session": "s9", "pid": "4242", "hote": "pc"}
    assert bail and datetime.fromisoformat(bail) > datetime.now()
    assert int(garde) == 1 and str(rep.get("fencing")) == "1"
    assert int(attempt or 0) == 0, "attempt = plafond de reprises, pas le fencing"
    assert obs is None, "executant_observe = executant OBSERVE au demarrage, pas le principal du claim"


def test_deux_claims_concurrents_un_seul_gagnant(reg, monkeypatch):
    """Un concurrent revendique la mission ENTRE la selection et l'ecriture : le claim doit le voir."""
    r, db = reg
    concurrent = {}

    def estimer_et_doubler(*a, **k):
        c = sqlite3.connect(db, timeout=0.2)
        try:
            concurrent["gagne"] = c.execute(
                "UPDATE tasks SET status='claimed' WHERE id='t1' AND status='pending'").rowcount == 1
            c.commit()
        finally:
            c.close()
        return {"est_lourde": False, "lourdeur": "legere"}

    for mod in _modules_admission():
        monkeypatch.setattr(mod, "estimer_lourdeur", estimer_et_doubler)
    rep = _claim(r)
    assert concurrent.get("gagne") is True
    assert rep["ok"] is False and rep.get("reason") == "claim_concurrent", "double revendication acceptee"


def test_revendication_au_nom_d_une_autre_identite_refusee(reg):
    r, db = reg
    _inserer(db, "t2", AUTRE)
    rep = _claim(r, args={"agent": AUTRE})
    assert rep["ok"] is False and rep.get("error") == "AGENT_NON_AUTHENTIFIE"
    assert _ligne(db, "t2", "status")[0] == "pending"


# ---------------------------------------------------------------- restitution

def test_restitution_par_un_non_detenteur_refusee_sans_effet(reg, monkeypatch):
    r, db = reg
    f = _claim(r)["fencing"]
    avant = _ligne(db, "t1", "status", "result", "updated_at", "lease_until")
    appels = _sentinelles(monkeypatch)
    out = _rendre(r, agent=AUTRE, fencing=f)
    assert out.get("error") == "RESTITUTEUR_NON_DETENTEUR"
    assert appels == [] and _ligne(db, "t1", "status", "result", "updated_at", "lease_until") == avant
    assert not (r.root / "RAG").exists()


def test_restitution_apres_expiration_du_bail_refusee_sans_effet(reg, monkeypatch):
    r, db = reg
    f = _claim(r)["fencing"]
    _executer(db, "UPDATE tasks SET lease_until=? WHERE id='t1'",
              (datetime.now() - timedelta(seconds=5)).strftime(_FMT))
    appels = _sentinelles(monkeypatch)
    out = _rendre(r, fencing=f)
    assert out.get("error") == "BAIL_EXPIRE" and appels == []
    assert _ligne(db, "t1", "status")[0] == "claimed"


def test_fencing_absent_refuse_pour_une_mission_du_protocole(reg, monkeypatch):
    r, db = reg
    _claim(r)
    appels = _sentinelles(monkeypatch)
    assert _rendre(r).get("error") == "FENCING_ABSENT" and appels == []


def test_restitution_devenue_invalide_pendant_le_traitement_ne_produit_aucun_effet(reg, monkeypatch):
    """La course de la 2e revue : le controle passe, puis le reconciliateur REPREND la mission avant l'ecriture.
    Rien ne doit etre ecrit, et aucun effet annexe ne doit partir."""
    r, db = reg
    f = _claim(r)["fencing"]
    fte = _executor_sur(db, monkeypatch)
    appels = _sentinelles(monkeypatch, avec_controles=False)

    def separation_puis_reprise(*a, **k):
        _vieillir(db)
        assert fte.reclaim_expired(agent_filter=NOD)["reprises"] == 1
        return True, ""

    monkeypatch.setattr(__import__("nokido_agent.app.forge_separation", fromlist=["x"]),
                        "enforce_separation", separation_puis_reprise)
    out = _rendre(r, fencing=f)
    assert out.get("ok") is False and out.get("error") == "MISSION_NON_EN_COURS"
    assert appels == [], f"effets annexes partis pour une restitution refusee : {appels}"
    assert _ligne(db, "t1", "status")[0] == "pending" and not (r.root / "RAG").exists()


def test_acceptation_durable_avant_les_effets(reg, monkeypatch):
    """Quand le scorecard (premier effet annexe) s'execute, la restitution est DEJA ecrite en base."""
    r, db = reg
    f = _claim(r)["fencing"]
    vu = {}
    sc = __import__("nokido_agent.app.forge_scorecard", fromlist=["x"])
    monkeypatch.setattr(sc, "store_for_task", lambda *a, **k: vu.setdefault("statut", _ligne(db, "t1", "status")[0]))
    assert _rendre(r, fencing=f).get("ok") is True
    assert vu.get("statut") == "done", f"effet annexe AVANT l'acceptation : statut vu {vu.get('statut')!r}"
    assert _ligne(db, "t1", "lease_until")[0] is None, "bail non rendu a la restitution"


def test_restitution_repetee_refusee_et_premier_livrable_intact(reg):
    r, db = reg
    f = _claim(r)["fencing"]
    assert _rendre(r, fencing=f).get("ok") is True
    livre = _ligne(db, "t1", "status", "result")
    out = json.loads(asyncio.run(r.handle_task_result({"task_id": "t1", "result": "autre", "fencing": f}, NOD, 1)))
    assert out.get("error") == "MISSION_NON_EN_COURS"
    assert _ligne(db, "t1", "status", "result") == livre


# ---------------------------------------------------------------- cycle du bail

def test_reprise_reelle_par_le_reconciliateur_puis_ancien_garde_refuse(reg, monkeypatch):
    """Pas de retour a `pending` simule : c'est reclaim_expired (executor) qui reprend la mission echue."""
    r, db = reg
    f1 = _claim(r)["fencing"]
    fte = _executor_sur(db, monkeypatch)
    _vieillir(db)
    out = fte.reclaim_expired(agent_filter=NOD)
    assert out["reprises"] == 1, out
    statut, attempt = _ligne(db, "t1", "status", "attempt")
    assert statut == "pending" and int(attempt) == 1
    assert _rendre(r, fencing=f1).get("error") == "MISSION_NON_EN_COURS"
    f2 = _claim(r)["fencing"]
    assert int(f2) == int(f1) + 1
    assert _rendre(r, fencing=f1).get("error") == "FENCING_PERIME"
    ok = _rendre(r, fencing=f2)
    assert ok.get("ok") is True and _ligne(db, "t1", "status")[0] == "done"


def test_renouvellement_par_le_detenteur_tient_le_reconciliateur_a_distance(reg, monkeypatch):
    r, db = reg
    f = _claim(r)["fencing"]
    # Bail encore valide 30 s, progression vieille de 3 h : sans renouvellement, la mission serait reprise a echeance.
    _executer(db, "UPDATE tasks SET lease_until=?, progress_at=? WHERE id='t1'",
              (datetime.now() + timedelta(seconds=30)).strftime(_FMT),
              (datetime.now() - timedelta(hours=3)).strftime(_FMT))
    avant = _ligne(db, "t1", "lease_until")[0]
    rep = _renouveler(r, fencing=f, checkpoint="etape 2/3")
    assert rep.get("ok") is True, rep
    bail, prog, cp = _ligne(db, "t1", "lease_until", "progress_at", "checkpoint")
    assert bail > avant and cp == "etape 2/3"
    assert datetime.fromisoformat(prog) > datetime.now() - timedelta(minutes=1)
    fte = _executor_sur(db, monkeypatch)
    assert fte.reclaim_expired(agent_filter=NOD)["reprises"] == 0, "mission renouvelee reprise quand meme"


def test_renouvellement_refuse_hors_detenteur_garde_ou_bail(reg):
    r, db = reg
    f = _claim(r)["fencing"]
    assert _renouveler(r, agent=AUTRE, fencing=f).get("error") == "RESTITUTEUR_NON_DETENTEUR"
    assert _renouveler(r, fencing=int(f) + 7).get("error") == "FENCING_PERIME"
    assert _renouveler(r).get("error") == "FENCING_ABSENT"
    _executer(db, "UPDATE tasks SET lease_until=? WHERE id='t1'",
              (datetime.now() - timedelta(seconds=5)).strftime(_FMT))
    assert _renouveler(r, fencing=f).get("error") == "BAIL_EXPIRE"


# ---------------------------------------------------------------- lien besoin -> mission ; assign

def test_besoin_ref_normalise_ou_refuse():
    from nokido_agent.app.forge_mcp_registry import _normaliser_besoin_ref as n
    assert n(None) == (None, None)
    ref, err = n({"producteur": "forge_epistemic_daemon", "identite": "self_care_9e12655ec128", "revision": 68})
    assert err is None and ref == {"producteur": "forge_epistemic_daemon", "identite": "self_care_9e12655ec128",
                                   "revision": "68"}
    assert n({"producteur": "x", "identite": ""})[1].startswith("BESOIN_REF_INVALIDE")
    assert n("self_care_9e12655ec128")[1].startswith("BESOIN_REF_INVALIDE")


def test_le_claim_rend_le_besoin_qui_motive_la_mission(reg):
    r, db = reg
    asyncio.run(r.handle_task_claim({}, "OAUTH_NKC_PERSONNE", 1))   # pose les colonnes du protocole
    ref = {"producteur": "forge_epistemic_daemon", "identite": "self_care_9e12655ec128", "revision": "68"}
    _executer(db, "UPDATE tasks SET besoin_ref=? WHERE id='t1'", json.dumps(ref))
    rep = _claim(r)
    assert rep.get("besoin_ref") == ref


def test_assign_n_ecrase_pas_une_mission_en_vol(reg):
    """INSERT OR REPLACE d'assign remettait une mission revendiquee a `pending`, detenteur et garde effaces."""
    r, db = reg
    f = _claim(r)["fencing"]
    out = json.loads(asyncio.run(r.handle_task_assign(
        {"task_id": "t1", "description": "ecraser la mission", "agent": AUTRE, "hors_essai": True}, "OWNER", 0)))
    assert out.get("ok") is False and out.get("error") == "TASK_ID_EN_VOL", out
    assert _ligne(db, "t1", "status", "detenteur", "garde") == ("claimed", NOD, int(f))


def _garde_fou_assign(monkeypatch):
    """Un assign qui irait au-dela de sa persistance (jobs_state, M2M) leve ici : le test n'ecrit jamais hors tmp."""
    class _Arret(Exception):
        pass
    jid = __import__("nokido_agent.app.forge_jobid", fromlist=["x"])

    def _stop(*a, **k):
        raise _Arret("assign a persiste la mission")
    monkeypatch.setattr(jid, "persist_job", _stop)
    return _Arret


def _claim_executor(db, monkeypatch, tid="t1", agent=NOD):
    """Le VRAI claim de l'executor (forge_task_executor._reclamer), sur une AUTRE connexion ; ses effets hors base
    (bus, tentatives, observation du demarrage, estampille de process) sont neutralises."""
    fte = _executor_sur(db, monkeypatch)
    for nom in ("_publier_tache", "_retenir_tentative", "_observer_demarrage", "_estampiller_proprietaire"):
        monkeypatch.setattr(fte, nom, lambda *a, **k: None)
    monkeypatch.setattr(fte, "_verifier_admission_lourdeur", lambda *a, **k: (True, "", {"lourdeur": "legere"}))

    def reclamer():
        c = sqlite3.connect(db, timeout=0.3)
        try:
            return fte._reclamer(c, tid, agent, None, enforce=False)
        finally:
            c.close()
    return reclamer


def test_assign_ne_peut_pas_ecraser_un_claim_executor_intercale(reg, monkeypatch):
    """3e revue : un claim de l'executor arrive au DERNIER instant avant la persistance d'assign (pendant la validation
    du besoin_ref, la ou la v3 avait deja fait sa verification sur une autre connexion). La verification doit le voir."""
    r, db = reg
    reclamer = _claim_executor(db, monkeypatch)
    _garde_fou_assign(monkeypatch)
    regmod = __import__("nokido_agent.app.forge_mcp_registry", fromlist=["x"])
    vrai, vu = regmod._normaliser_besoin_ref, {}

    def normaliser_puis_claim(v):
        vu["claim"] = reclamer()
        return vrai(v)
    monkeypatch.setattr(regmod, "_normaliser_besoin_ref", normaliser_puis_claim)
    out = json.loads(asyncio.run(r.handle_task_assign(
        {"task_id": "t1", "description": "ecraser la mission", "agent": NOD, "hors_essai": True}, "OWNER", 0)))
    assert vu.get("claim") is True, "le claim de l'executor n'a pas eu lieu : test sans objet"
    assert out.get("error") == "TASK_ID_EN_VOL", out
    statut, garde = _ligne(db, "t1", "status", "garde")
    assert statut == "running" and int(garde) == 1, "la mission prise par l'executor a ete ecrasee"


def test_pendant_la_persistance_d_assign_aucun_claim_ne_s_intercale(reg, monkeypatch):
    """Garde de non-regression : du BEGIN IMMEDIATE au commit, un claim concurrent (vrai _reclamer) est bloque."""
    r, db = reg
    reclamer = _claim_executor(db, monkeypatch)
    arret = _garde_fou_assign(monkeypatch)
    vu = {}

    def estimer_et_tenter(*a, **k):
        try:
            vu["claim"] = reclamer()
        except sqlite3.OperationalError as e:
            vu["claim"] = f"verrou: {e}"
        return {"est_lourde": False, "lourdeur": "legere"}
    for mod in _modules_admission():
        monkeypatch.setattr(mod, "estimer_lourdeur", estimer_et_tenter)
    with pytest.raises(arret):
        asyncio.run(r.handle_task_assign(
            {"task_id": "t1", "description": "reecrire la mission", "agent": NOD, "hors_essai": True}, "OWNER", 0))
    assert str(vu.get("claim", "")).startswith("verrou"), f"claim concurrent non bloque : {vu}"
    assert _ligne(db, "t1", "status")[0] == "pending"


def test_le_schema_mcp_de_task_expose_le_contrat():
    """3e revue : les champs du contrat sont DECLARES aux clients MCP (lu dans le source, sans instancier le hub)."""
    import ast
    import os
    regmod = __import__("nokido_agent.app.forge_mcp_registry", fromlist=["x"])
    src = Path(os.environ.get("NOD_PATCHED_PATH") or regmod.__file__).read_text(encoding="utf-8")
    outil = None
    for n in ast.walk(ast.parse(src)):
        if not isinstance(n, ast.Dict):
            continue
        cles = {k.value: v for k, v in zip(n.keys, n.values) if isinstance(k, ast.Constant)}
        nom = cles.get("name")
        if "inputSchema" in cles and isinstance(nom, ast.Constant) and nom.value == "task":
            outil = ast.literal_eval(n)   # seul le dict de l'outil task doit etre litteral
    assert outil, "outil task introuvable dans le registre"
    props = outil["inputSchema"]["properties"]
    assert "renouveler" in props["action"]["enum"]
    for champ in ("fencing", "checkpoint", "besoin_ref", "instance", "session", "tentative", "pid", "hote"):
        assert champ in props, f"champ du contrat non declare : {champ}"
    assert props["besoin_ref"]["required"] == ["producteur", "identite", "revision"]
    assert "renouveler" in outil["description"] and "fencing" in outil["description"]


def test_duree_du_bail_jamais_masquee_par_une_dependance_cassee(monkeypatch):
    """3e revue : seul le module executor ABSENT autorise le repli ; une dependance cassee DANS l'executor remonte."""
    import builtins
    regmod = __import__("nokido_agent.app.forge_mcp_registry", fromlist=["x"])
    fte = __import__("nokido_agent.tools.forge_task_executor", fromlist=["x"])
    assert regmod._duree_bail_s() == float(fte._LEASE_DURATION_S)
    vrai_import = builtins.__import__

    def import_qui_casse(nom_casse):
        def _imp(name, *a, **k):
            if name == "nokido_agent.tools.forge_task_executor":
                raise ModuleNotFoundError(f"No module named {nom_casse!r}", name=nom_casse)
            return vrai_import(name, *a, **k)
        return _imp
    monkeypatch.setattr(builtins, "__import__", import_qui_casse("psutil"))
    with pytest.raises(ModuleNotFoundError):
        regmod._duree_bail_s()
    monkeypatch.setattr(builtins, "__import__", import_qui_casse("nokido_agent.tools.forge_task_executor"))
    monkeypatch.setenv("TASK_LEASE_DURATION_S", "123")
    assert regmod._duree_bail_s() == 123.0


# ---------------------------------------------------------------- historique

def test_mission_historique_sans_detenteur_inchangee(reg):
    """Une mission revendiquee AVANT le protocole (aucun detenteur) se rend comme avant."""
    r, db = reg
    _executer(db, "UPDATE tasks SET status='claimed' WHERE id='t1'")
    out = _rendre(r)
    assert out.get("ok") is True and _ligne(db, "t1", "status")[0] == "done"


def test_mission_historique_reaffectee_proprietaire_non_prouve(reg, monkeypatch):
    r, db = reg
    if "detenteur" not in _colonnes(db):
        _executer(db, "ALTER TABLE tasks ADD COLUMN detenteur TEXT")
    _executer(db, "UPDATE tasks SET status='claimed', reaffectations='[\"x\"]' WHERE id='t1'")
    appels = _sentinelles(monkeypatch)
    assert _rendre(r).get("error") == "PROPRIETAIRE_NON_PROUVE" and appels == []
