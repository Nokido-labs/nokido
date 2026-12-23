"""NR du lot 1B (mandat owner « delegation fiable », echec E3) : POULS DE BOUCLE et re-file des taches non reclamees.

F3 mesure le 19/11 : apres la relance hub + superviseur de 16:24, des executeurs VIVANTS n'ont plus reclame pendant
1 h 30 alors que `_executeur_bat` rendait VRAI. Le pouls prouvait le processus (ou un fil de battement de delegation),
pas la boucle de reclamation. Banc : tasks.db et fichiers de pouls TEMPORAIRES, horloge injectee, aucun service reel.

Lot 1B-bis (report sur alpha f97f5e512) : `pending` + lease_until = tache DIFFEREE (`_differer_tache`, « pas avant »),
jamais une reclamation orpheline. Le re-file ne touche JAMAIS une tache differee dont l'echeance n'est pas passee, et
`reclaim_expired` ne lit toujours pas les taches pending (NR F1 de test_executeur_bail_proprietaire_nr.py).
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import sys
import threading
import time
import types
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_task_executor as E  # noqa: E402

NOW = time.mktime((2026, 11, 19, 17, 50, 0, 0, 0, -1))
T1 = "job_refile_1b"


def iso(t: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(t))


class _PoulsGarde(type(Path())):
    """Le pouls d'un banc survit a la fin de `run_loop(once=True)` (qui le retire a l'arret propre)."""

    def unlink(self, missing_ok=False):  # noqa: D401
        return None


@pytest.fixture
def banc(tmp_path, monkeypatch):
    db = tmp_path / "tasks.db"
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE tasks (id TEXT PRIMARY KEY, agent TEXT, status TEXT, description TEXT, result TEXT, "
        "updated_at TEXT, created_at TEXT, lease_until TEXT, attempt INTEGER DEFAULT 0, "
        "checkpoint TEXT DEFAULT '{}', progress_at TEXT, garde INTEGER DEFAULT 0, job_id TEXT, "
        "exec_pid INTEGER, exec_cree REAL, cause_echec TEXT, depend_de TEXT, reaffectations TEXT, classe TEXT)"
    )
    conn.commit()
    conn.close()

    def db_conn():
        c = sqlite3.connect(db, timeout=5)
        c.row_factory = sqlite3.Row
        return c

    horloge = {"t": NOW}
    monkeypatch.setattr(E, "TASKS_DB", db)
    monkeypatch.setattr(E, "_db", db_conn)
    monkeypatch.setattr(E, "SANDBOX", sandbox)
    monkeypatch.setattr(E.time, "time", lambda: horloge["t"])
    monkeypatch.setattr(E, "_publier_tache", lambda *a, **k: None)
    monkeypatch.setattr(E, "_pids_enfants", lambda: [])
    monkeypatch.setattr(E, "_mon_service_superviseur", lambda: None)
    monkeypatch.setattr(E, "_PALIER_TOUTES_S", 1000)
    monkeypatch.setattr(E, "_PROGRES_TOUTES_S", 1000)
    monkeypatch.setattr(E, "_vivacite_processus", lambda pid, cree: None)

    # Pouls canonique remplace : il ecrit dans le bac temporaire, jamais dans sandbox/ du depot.
    hbmod = types.ModuleType("nokido_agent.app.forge_heartbeat")

    def beat_daemon(name, **extra):
        p = E.SANDBOX / f"{name}.heartbeat"
        p.write_text(json.dumps({"ts": iso(E.time.time()), "pid": os.getpid(), **extra}, default=str),
                     encoding="utf-8")
        return True

    hbmod.beat_daemon = beat_daemon
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_heartbeat", hbmod)

    # Re-file : regles d'eligibilite reelles (_reaffecter), sans registres partages du depot.
    alertes = []
    monkeypatch.setattr(E, "_alerter_owner", lambda sujet, gravite, detail: alertes.append((sujet, gravite, detail)) or "emise",
                        raising=False)
    monkeypatch.setattr(E, "_candidat_eligible", lambda a, desc=None: E._executeur_bat(a))
    monkeypatch.setattr(E, "_ordre_repli_pour", lambda *a, **k: ("CODEX",))
    monkeypatch.setattr(E, "_repli_gratuit_seul", lambda: False)
    monkeypatch.setattr(E, "surface_capable", lambda a, exig: True)
    monkeypatch.setattr(E, "autoriser_essai_half_open", lambda a, *k: (True, "ok"))
    monkeypatch.setattr(E, "_noter_indisponibilite", lambda *a, **k: False)
    monkeypatch.setattr(E, "marquer_surface_indisponible", lambda *a, **k: None)
    monkeypatch.setattr(E, "executeur_en_repos", lambda *a, **k: None)
    monkeypatch.setattr(E, "surface_est_indisponible", lambda *a, **k: None)
    return {"db": db, "sandbox": sandbox, "horloge": horloge, "alertes": alertes, "conn": db_conn}


def _pouls(agent, **d):
    p = E._hb_file(agent)
    p.write_text(json.dumps(d), encoding="utf-8")
    return p


def _lire(agent):
    return json.loads(E._hb_file(agent).read_text(encoding="utf-8"))


def _tache(db, *, agent="OPENCODE_GLM", depuis=NOW - 20 * 60, desc="consigne", status="pending"):
    c = sqlite3.connect(db)
    c.execute("INSERT INTO tasks (id, agent, status, description, result, created_at, updated_at) "
              "VALUES (?,?,?,?,?,?,?)", (T1, agent, status, desc, "", iso(depuis), iso(depuis)))
    c.commit()
    c.close()


def _row(db):
    c = sqlite3.connect(db)
    c.row_factory = sqlite3.Row
    try:
        return dict(c.execute("SELECT * FROM tasks WHERE id=?", (T1,)).fetchone())
    finally:
        c.close()


# ── F3 : le pouls prouvait le processus, pas la boucle ────────────────────────────────────────────────────────────

def test_f3_un_battement_de_delegation_seul_ne_prouve_pas_la_boucle_de_reclamation(banc):
    # 16:25:09 : dernier signe de la boucle. 17:50 : seul le fil `battement-delegation` ecrit encore le pouls.
    with E._battement_delegation("OPENCODE_GLM", "job_en_vol"):
        bat = E._executeur_bat("OPENCODE_GLM")
    # Avant correctif : VRAI (le fil de battement rafraichit `ts`), et le repli poussait des taches a une boucle muette.
    assert bat is False


# ── A : pouls de BOUCLE ────────────────────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def boucle(banc, monkeypatch):
    original = E._hb_file
    monkeypatch.setattr(E, "_hb_file", lambda a: _PoulsGarde(str(original(a))))
    monkeypatch.setattr(E, "_load_token", lambda: "jeton-de-banc")
    monkeypatch.setattr(E.signal, "signal", lambda *a, **k: None)
    monkeypatch.setattr(E, "_peut_lancer_agy", lambda: (False, "banc"))
    monkeypatch.setattr(E, "_identite_executeur", lambda a: {"sub": "banc", "prouve": False, "pourquoi": "banc"})
    monkeypatch.setattr(E, "_claim_enforce", lambda: False)
    monkeypatch.setattr(E, "_wt_tache_arme", lambda: False)
    monkeypatch.setattr(E, "_coupler_pression", lambda *a, **k: None)
    monkeypatch.setattr(E, "_pool_delegations", ThreadPoolExecutor(max_workers=1))
    monkeypatch.setattr(E, "_stop", False)
    wt = types.ModuleType("tools.forge_worktree")
    wt.reconcilier_orphelins_boucle = lambda: None
    monkeypatch.setitem(sys.modules, "tools.forge_worktree", wt)
    membrane = types.ModuleType("nokido_agent.app.forge_sovereign_membrane")
    membrane.refus_sujet_prive = lambda desc, agent, ring=None: None   # 68403662f : argument ring ajoute
    # 20/12 : 68403662f (18/12) importe aussi _ring_registre dans la boucle ; sans lui le faux module levait ImportError
    # et le test lisait « erreur de boucle » au lieu du refus par delegations saturees. Ring illisible = None (le vrai).
    membrane._ring_registre = lambda nom: None
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_sovereign_membrane", membrane)
    palier = {"v": "CALME"}
    monkeypatch.setattr(E, "_palier_pression", lambda: palier["v"])
    if hasattr(E, "_REFUS_DIT"):
        monkeypatch.setitem(E._REFUS_DIT, "ts", 0.0)
    banc["palier"] = palier
    return banc


def test_a_chaque_tour_ecrit_heure_decision_et_tache_dans_le_pouls_existant(boucle):
    E.run_loop("CODEX", once=True)
    d = _lire("CODEX")
    assert d["boucle_ts"] == iso(NOW)
    assert d["reclamation"] == "permise"
    assert d["etat"] == "attend" and d["taches_en_cours"] == []
    # Pas de second fichier : le seul pouls du bac est celui declare au superviseur.
    assert sorted(p.name for p in boucle["sandbox"].glob("*.heartbeat")) == ["task_executor_codex.heartbeat"]

    boucle["horloge"]["t"] = NOW + 90
    boucle["palier"]["v"] = "GENE"
    E.run_loop("CODEX", once=True)
    d = _lire("CODEX")
    assert d["boucle_ts"] == iso(NOW + 90)
    assert d["reclamation"] == "refusee" and "GENE" in d["motif"]


def _delegations_saturees_liberees_au_drain(monkeypatch):
    """Cause du blocage (faulthandler : run_loop -> time.sleep(2) de la boucle de DRAIN) : le banc force
    `_delegations_en_vol` au maximum sans delegation reelle pour le decrementer ; `run_loop(once=True)` attend alors
    la fin des delegations en vol, a jamais. Le banc libere ce compteur factice a la 1re ecriture de pouls du drain
    (non ecrite : elle ecraserait la decision du tour, seule chose que ces cas lisent) ; le sommeil reste reel."""
    original = E._pouls_tour

    def pouls(hb, agent, etat, *a, **k):
        if str(etat).startswith("drain"):
            monkeypatch.setattr(E, "_delegations_en_vol", 0)
            return None
        return original(hb, agent, etat, *a, **k)
    monkeypatch.setattr(E, "_pouls_tour", pouls)


def test_a_refus_par_delegations_saturees_est_ecrit_avec_son_motif(boucle, monkeypatch):
    _tache(boucle["db"], agent="CODEX")
    monkeypatch.setattr(E, "_delegation_pour", lambda a: (lambda t, tok: None))
    monkeypatch.setattr(E, "_quota_codex", lambda *a: 0)
    monkeypatch.setattr(E, "_capacite_pour", lambda a: (lambda: (True, "ok")))
    monkeypatch.setattr(E, "_essai_reserve_a_cette_tache", lambda *a: False)
    monkeypatch.setattr(E, "_delegations_en_vol", E.LAFORGE_TASK_PARALLEL)
    _delegations_saturees_liberees_au_drain(monkeypatch)
    E.run_loop("CODEX", once=True)
    d = _lire("CODEX")
    assert d["reclamation"] == "refusee" and "delegations en vol" in d["motif"]
    assert _row(boucle["db"])["status"] == "pending"


def test_a_battement_de_delegation_tient_le_pouls_a_jour_en_etat_travaille(boucle):
    E.run_loop("CODEX", once=True)
    boucle["horloge"]["t"] = NOW + 30
    with E._battement_delegation("CODEX", "job_long"):
        d = _lire("CODEX")
        assert d["etat"] == "travaille" and d["tache"] == "job_long" and d["travail_en_cours"] is True
        assert d["ts"] == iso(NOW + 30)
        # La decision du dernier tour reste lisible : le battement ne la fabrique pas.
        assert d["boucle_ts"] == iso(NOW) and d["reclamation"] == "permise"
    d = _lire("CODEX")
    assert d["etat"] == "attend" and d["travail_en_cours"] is False


def test_a_seuils_aucune_attente_legitime_ne_depasse_la_peremption(banc):
    # Sieste la plus longue (palier RALENTISSEMENT) + une etape bornee de tour : sous le seuil de peremption.
    sieste_max = E._intervalle_boucle(E.POLL_INTERVAL, "RALENTISSEMENT")
    assert sieste_max + E._ETAPE_TOUR_MAX_S <= E._POULS_BOUCLE_PERIME_S
    # Superviseur (proxy_deno/core/supervisor.ts HEARTBEAT_TIERS) : normal releve a 600 s, slow a 3600 s.
    assert E._POULS_BOUCLE_PERIME_S < 600
    # Attente du harness / delegation longue : battue toutes les _PROGRES_TOUTES_S, sous le releve du tier normal.
    assert float(os.environ.get("LAFORGE_PROGRES_TOUTES_S", "300")) < 600


# ── B : lecture a trois etats ──────────────────────────────────────────────────────────────────────────────────────

def test_b_lecture_a_trois_etats(banc):
    _pouls("CODEX", ts=iso(NOW), pouls_version=2, boucle_ts=iso(NOW - 10), reclamation="permise")
    assert E.lire_pouls_boucle("CODEX")[0] == "BAT"
    assert E._executeur_bat("CODEX") is True

    _pouls("CODEX", ts=iso(NOW), pouls_version=2, boucle_ts=iso(NOW - 3600), reclamation="permise",
           travail_en_cours=True)
    etat, d = E.lire_pouls_boucle("CODEX")
    assert etat == "PERIME" and d["age_s"] == pytest.approx(3600, abs=1)   # perime n'est pas mort : on le DIT, sans plus
    assert E._executeur_bat("CODEX") is False

    E._hb_file("CODEX").write_text("{tronque", encoding="utf-8")
    assert E.lire_pouls_boucle("CODEX")[0] == "ILLISIBLE"                   # illisible n'est pas perime
    E._hb_file("CODEX").unlink()
    assert E.lire_pouls_boucle("CODEX")[0] == "ILLISIBLE"
    assert E._executeur_bat("CODEX") is False

    # Pouls d'un executeur d'ANCIEN code (sans version) : jugee sur `ts`, comme avant.
    _pouls("CODEX", ts=iso(NOW - 5), pid=1)
    assert E.lire_pouls_boucle("CODEX")[0] == "BAT"


# ── C : attentes bornees, refus jamais silencieux ──────────────────────────────────────────────────────────────────

def test_c_une_etape_de_tour_bloquee_est_bornee_et_le_tour_va_a_son_terme(boucle, monkeypatch):
    bloque = threading.Event()
    monkeypatch.setattr(E, "_ETAPE_TOUR_MAX_S", 0.3)
    monkeypatch.setattr(E, "router_taches_auto", lambda *a, **k: bloque.wait(5))
    t0 = time.monotonic()
    try:
        E.run_loop("CODEX", once=True)
    finally:
        bloque.set()
    assert time.monotonic() - t0 < 4
    assert _lire("CODEX")["boucle_ts"] == iso(NOW)


def test_c_un_reconciliateur_lent_ne_retarde_ni_le_tour_ni_la_reclamation(boucle, monkeypatch):
    # Lot 1B-ter (job_f2f267c40b28 20:44, job_2c02c6bbb16e 20:48 : test_delegations_paralleles_et_limite « task_1 n'a
    # pas demarre » en 5 s). Dans l'arbre partage l'interrupteur sandbox/reconciliateur_boucle.switch est ALLUME : le
    # vrai balayage (git status de chaque worktree, pytest des NR livres via scorecard_de_livraison, timeout 300 s)
    # passait AVANT la premiere reclamation. Banc : meme NR, reconciliateur de 8 s -> rouge sur alpha SANS le lot 1B
    # comme avec. L'hygiene ne tient plus la reclamation : lancee en fond, un seul balayage en vol, jamais attendue.
    lache = threading.Event()
    appels = []

    def lent(*a, **k):
        appels.append(1)
        lache.wait(10)

    monkeypatch.setattr(sys.modules["tools.forge_worktree"], "reconcilier_orphelins_boucle", lent)
    t0 = time.monotonic()
    try:
        E.run_loop("CODEX", once=True)
        duree = time.monotonic() - t0
        E.run_loop("CODEX", once=True)        # balayage precedent toujours en vol : pas de second balayeur
    finally:
        lache.set()
    assert duree < 2
    assert len(appels) == 1
    assert _lire("CODEX")["boucle_ts"] == iso(NOW)


def test_c_un_refus_laisse_une_ligne_au_journal_au_plus_une_par_minute(boucle, caplog):
    boucle["palier"]["v"] = "GENE"
    with caplog.at_level(logging.INFO, logger="TaskExecutor"):
        E.run_loop("CODEX", once=True)
        boucle["horloge"]["t"] = NOW + 20
        E.run_loop("CODEX", once=True)
        n1 = sum("RECLAMATION REFUSEE" in r.getMessage() for r in caplog.records)
        boucle["horloge"]["t"] = NOW + 61
        E.run_loop("CODEX", once=True)
        lignes = [r.getMessage() for r in caplog.records if "RECLAMATION REFUSEE" in r.getMessage()]
    assert n1 == 1
    assert len(lignes) == 2 and all("GENE" in m for m in lignes)


# ── D : re-file des taches non reclamees ───────────────────────────────────────────────────────────────────────────

def _receveur_frais():
    _pouls("CODEX", ts=iso(NOW), pouls_version=2, boucle_ts=iso(NOW - 5), reclamation="permise")


def test_d_pouls_perime_la_tache_est_reaffectee_sans_consommer_attempt(banc):
    _tache(banc["db"])
    _pouls("OPENCODE_GLM", ts=iso(NOW), pouls_version=2, boucle_ts=iso(NOW - 5400), reclamation="permise")
    _receveur_frais()
    out = E.reclaim_expired()
    row = _row(banc["db"])
    assert row["agent"] == "CODEX" and row["status"] == "pending" and row["attempt"] == 0
    trace = json.loads(row["reaffectations"])
    assert trace[-1]["de"] == "OPENCODE_GLM" and "non reclamee" in trace[-1]["motif"]
    assert [r["id"] for r in out["refilees"]] == [T1]
    # Le re-file n'est pas une reprise de bail : la tache pending n'est pas comptee par le balayeur des claims.
    assert out["reprises"] == 0 and out["abandonnees"] == 0


def test_d_pouls_frais_mais_reclamation_refusee_est_reaffectee(banc):
    _tache(banc["db"])
    _pouls("OPENCODE_GLM", ts=iso(NOW), pouls_version=2, boucle_ts=iso(NOW - 5), reclamation="refusee",
           motif="palier GENE")
    _receveur_frais()
    E.reclaim_expired()
    assert _row(banc["db"])["agent"] == "CODEX"


@pytest.mark.parametrize("cas", ["bat_permise", "illisible", "absent", "trop_recente"])
def test_d_abstentions(banc, cas):
    _tache(banc["db"], depuis=NOW - (5 * 60 if cas == "trop_recente" else 20 * 60))
    if cas == "bat_permise":
        _pouls("OPENCODE_GLM", ts=iso(NOW), pouls_version=2, boucle_ts=iso(NOW - 5), reclamation="permise")
    elif cas == "illisible":
        E._hb_file("OPENCODE_GLM").write_text("{", encoding="utf-8")
    elif cas == "trop_recente":
        _pouls("OPENCODE_GLM", ts=iso(NOW), pouls_version=2, boucle_ts=iso(NOW - 5400))
    _receveur_frais()
    E.reclaim_expired()
    row = _row(banc["db"])
    assert row["agent"] == "OPENCODE_GLM" and row["status"] == "pending"
    assert banc["alertes"] == []


def test_d_sans_executeur_capable_reste_pending_et_alerte(banc):
    _tache(banc["db"])
    _pouls("OPENCODE_GLM", ts=iso(NOW), pouls_version=2, boucle_ts=iso(NOW - 5400))
    _pouls("CODEX", ts=iso(NOW), pouls_version=2, boucle_ts=iso(NOW - 5400))   # receveur perime aussi
    E.reclaim_expired()
    row = _row(banc["db"])
    assert row["agent"] == "OPENCODE_GLM" and row["status"] == "pending" and row["attempt"] == 0
    assert len(banc["alertes"]) == 1 and "OPENCODE_GLM" in banc["alertes"][0][0]


def test_d_tache_reservee_jamais_reaffectee_ni_brulee(banc):
    _tache(banc["db"], desc="RESERVE A OPENCODE_GLM\nconsigne privee")
    _pouls("OPENCODE_GLM", ts=iso(NOW), pouls_version=2, boucle_ts=iso(NOW - 5400))
    _receveur_frais()
    E.reclaim_expired()
    row = _row(banc["db"])
    assert row["agent"] == "OPENCODE_GLM" and row["status"] == "pending"
    assert len(banc["alertes"]) == 1


def _espionner_attente_mandant(monkeypatch):
    # le banc n'a pas la colonne `motif_attente` : l'UPDATE de l'attente echouerait en silence et la tache resterait
    # pending de toute facon. On observe donc l'APPEL, seul discriminant.
    appels = []
    monkeypatch.setattr(E, "_attendre_decision_mandant", lambda t, m: appels.append(m))
    if hasattr(E, "_refile_attente_mandant"):  # lot C6 : voie du refile, statut inchange + alerte
        monkeypatch.setattr(E, "_refile_attente_mandant", lambda r, a, m: appels.append(m))
    return appels


def test_d_owner_directed_boucle_vivante_occupee_reste_pending(banc, monkeypatch):
    appels = _espionner_attente_mandant(monkeypatch)
    """17/12 (job_d9e856dd, job_21988dcb) : une tache OWNER_DIRECTED non reclamee parce que la boucle VIVANTE de son
    agent est pleine passait en `failed` (attente mandant) au bout de 15 min. Une boucle qui bat et refuse faute de
    place n'est pas une panne : la destination choisie par le mandant attend son tour, pending, chez le meme agent."""
    _tache(banc["db"], desc="travail confie\nhors_essai: demande owner explicite")
    _pouls("OPENCODE_GLM", ts=iso(NOW), pouls_version=2, boucle_ts=iso(NOW - 5), reclamation="refusee",
           motif="delegations saturees")
    _receveur_frais()
    E.reclaim_expired()
    row = _row(banc["db"])
    assert row["agent"] == "OPENCODE_GLM" and row["status"] == "pending"
    assert appels == [], "boucle vivante occupee : aucune attente de decision du mandant"


def test_d_owner_directed_boucle_perimee_n_est_jamais_reaffectee_ailleurs(banc, monkeypatch):
    """Temoin : boucle MORTE (pouls perime) -> la decision revient au mandant (lot 4), jamais un autre agent."""
    appels = _espionner_attente_mandant(monkeypatch)
    _tache(banc["db"], desc="travail confie\nhors_essai: demande owner explicite")
    _pouls("OPENCODE_GLM", ts=iso(NOW), pouls_version=2, boucle_ts=iso(NOW - 5400))
    _receveur_frais()
    E.reclaim_expired()
    assert _row(banc["db"])["agent"] == "OPENCODE_GLM"
    assert len(appels) == 1, "boucle perimee : la decision remonte au mandant"


def test_d_delai_de_refile_est_une_constante_nommee_reglable(banc):
    assert E._REFILE_NON_RECLAMEE_S == float(os.environ.get("LAFORGE_REFILE_NON_RECLAMEE_S", "900"))


# ── D (1B-bis) : une tache DIFFEREE dont l'echeance n'est pas passee n'est JAMAIS re-filee ──────────────────────────

def _differer(db, delai_s):
    c = sqlite3.connect(db)
    try:
        E._differer_tache(c, T1, delai_s)     # le vrai geste de differe : pending + lease_until = maintenant + delai
    finally:
        c.close()


@pytest.mark.parametrize("pouls", ["perime", "refusee"])
def test_d_tache_differee_a_echeance_future_jamais_refilee(banc, pouls):
    # Non reclamee depuis 20 min chez un agent dont la boucle est perimee (ou refuse) : tout appelle le re-file,
    # SAUF que la tache a ete DIFFEREE (« pas avant » +10 min). Ni re-file, ni reprise, ni alerte : rien ne bouge.
    _tache(banc["db"])
    _differer(banc["db"], 600)
    if pouls == "perime":
        _pouls("OPENCODE_GLM", ts=iso(NOW), pouls_version=2, boucle_ts=iso(NOW - 5400), reclamation="permise")
    else:
        _pouls("OPENCODE_GLM", ts=iso(NOW), pouls_version=2, boucle_ts=iso(NOW - 5), reclamation="refusee",
               motif="delegations en vol 2/2")
    _receveur_frais()
    avant = _row(banc["db"])
    assert avant["status"] == "pending" and avant["lease_until"] == iso(NOW + 600)

    out = E.reclaim_expired()
    direct = E.refiler_non_reclamees()

    row = _row(banc["db"])
    assert row == avant                                    # agent, statut, bail, attempt, trace : INCHANGES
    assert out["refilees"] == [] and out["reprises"] == 0 and out["abandonnees"] == 0
    assert direct["refilees"] == [] and direct["laissees"] == []
    assert banc["alertes"] == []


def test_d_tache_differee_a_echeance_illisible_jamais_refilee(banc):
    # Une echeance illisible ne prouve pas que le « pas avant » est passe : abstention, comme un pouls illisible.
    _tache(banc["db"])
    c = sqlite3.connect(banc["db"])
    c.execute("UPDATE tasks SET lease_until='pas-une-date' WHERE id=?", (T1,))
    c.commit()
    c.close()
    _pouls("OPENCODE_GLM", ts=iso(NOW), pouls_version=2, boucle_ts=iso(NOW - 5400))
    _receveur_frais()
    E.reclaim_expired()
    row = _row(banc["db"])
    assert row["agent"] == "OPENCODE_GLM" and row["lease_until"] == "pas-une-date" and row["reaffectations"] is None


def test_d_tache_differee_echeance_passee_redevient_refilable(banc):
    # Le differe est un « pas avant », pas un bouclier : echeance passee, la regle commune s'applique.
    _tache(banc["db"])
    banc["horloge"]["t"] = NOW - 20 * 60 + 60
    _differer(banc["db"], 300)                             # differee a 17:31 jusqu'a 17:36
    banc["horloge"]["t"] = NOW
    _pouls("OPENCODE_GLM", ts=iso(NOW), pouls_version=2, boucle_ts=iso(NOW - 5400))
    _receveur_frais()
    out = E.reclaim_expired()
    row = _row(banc["db"])
    assert row["agent"] == "CODEX" and row["status"] == "pending" and row["attempt"] == 0
    assert [r["id"] for r in out["refilees"]] == [T1]


# ── Revue (A_CORRIGER) : F3 tel que MESURE pour OPENCODE_GLM, et heure du battement ─────────────────────────────────

_CANDIDAT_ELIGIBLE_REEL = E._candidat_eligible


def test_f3_glm_mesure_boucle_saturee_qui_refuse_n_est_plus_candidate_au_repli(boucle, monkeypatch):
    # NokidoTaskExecutorOpencodeGlm.log 19/11 17:54:47 -> 18:02:47 : « 1 taches a traiter » puis « delegations en vol
    # (2/2) : limite atteinte -- laissee pending » a CHAQUE tour, pendant que le pouls (ecrit en tete de tour) restait
    # frais : le repli (_candidat_eligible -> _executeur_bat) continuait de lui pousser des taches qui y restaient pending.
    _tache(boucle["db"], agent="CODEX")
    monkeypatch.setattr(E, "_delegation_pour", lambda a: (lambda t, tok: None))
    monkeypatch.setattr(E, "_quota_codex", lambda *a: 0)
    monkeypatch.setattr(E, "_capacite_pour", lambda a: (lambda: (True, "ok")))
    monkeypatch.setattr(E, "_essai_reserve_a_cette_tache", lambda *a: False)
    monkeypatch.setattr(E, "_delegations_en_vol", E.LAFORGE_TASK_PARALLEL)
    _delegations_saturees_liberees_au_drain(monkeypatch)
    E.run_loop("CODEX", once=True)
    monkeypatch.setattr(E, "_executeur_suspendu", lambda *a, **k: None)
    monkeypatch.setattr(E, "_opencode_hors_quota", lambda *a, **k: False)
    monkeypatch.setattr(E, "statut_coupe_circuit", lambda *a, **k: ("CLOSED", ""))
    assert E.lire_pouls_boucle("CODEX")[0] == "BAT"        # la boucle tourne...
    assert _CANDIDAT_ELIGIBLE_REEL("CODEX") is False        # ...mais refuse : on ne lui pousse plus rien


def test_revue_le_battement_de_delegation_ecrit_son_heure_sans_fabriquer_un_tour(boucle):
    E.run_loop("CODEX", once=True)
    boucle["horloge"]["t"] = NOW + 400
    with E._battement_delegation("CODEX", "job_long"):
        d = _lire("CODEX")
        assert d["travail_ts"] == iso(NOW + 400) and d["ts"] == iso(NOW + 400)
        assert d["boucle_ts"] == iso(NOW)                   # F3 : jamais rafraichi par le battement
        etat, det = E.lire_pouls_boucle("CODEX")
        assert etat == "PERIME" and det["occupe"] is True   # perime mais OCCUPE : dit, pas confondu avec bloque
