# -*- coding: utf-8 -*-
"""NR 23/11 (consigne N11) -- relance automatique d'une delegation arretee apres son commit RED.

Contrats prouves avec un faux executeur (tasks.db jetable + depot git jetable, aucun appel reel) :
1. contrat `tests_verts`, rejeu ROUGE + dernier commit RED (`RED --` OU seul le NR du contrat modifie) ->
   tache de SUITE assignee automatiquement au meme agent, meme consigne (meme pointeur), mention
   « repartir du commit <sha> sur la branche <b> », lien `relance_de` et compteur `relances` ;
2. budget de 2 relances au plus par tache d'origine : au 3e echec, `failed` definitif, aucune relance
   supplementaire, et alerte au corps via `_alerter_owner` ;
3. echec d'un autre type (autre contrat, commit de code, 0 commit, QUOTA, ILLISIBLE, TESTS_TOUCHES) ->
   aucune relance, aucune alerte ;
4. suite reprise depuis sa branche RED (`_wt_tache_ouvrir`) qui passe au VERT -> `completed`, sans relance.
"""
from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app"), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_task_executor as E  # noqa: E402

# 180 s : chaque test rejoue de vrais pytest en sous-processus ; mesure 23/11 hors compte owner,
# test_red_puis_green 59,5 s pour 60 s de budget = instable.
pytestmark = pytest.mark.timeout(180)

POINTEUR = "consigne:n11_test_20261123.md@0123456789ab"
NR_PATH = "tests/nr/test_exemple_nr.py"
CONTRAT_TV = {"livrable": {"type": "tests_verts", "chemins": [NR_PATH]}}

_SCHEMA = (
    "CREATE TABLE tasks (id TEXT PRIMARY KEY, description TEXT, agent TEXT, status TEXT DEFAULT 'pending',"
    " result TEXT, created_at TEXT, updated_at TEXT, job_id TEXT, from_agent TEXT, depend_de TEXT,"
    " cause_echec TEXT, attempt INTEGER DEFAULT 0, checkpoint TEXT DEFAULT '{}', lease_until TEXT,"
    " progress_at TEXT, garde INTEGER DEFAULT 0, exec_pid INTEGER, exec_cree REAL)"
)


def _git(wd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-c", "safe.directory=*", "-c", "user.name=t", "-c", "user.email=t@t",
         "-c", "commit.gpgsign=false", "-C", str(wd), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
    )


def _desc(contrat: dict | None = CONTRAT_TV, entete: str = "") -> str:
    lignes = []
    if entete:
        lignes.append(entete)
    lignes.append(f"{POINTEUR} — taille: M. Implementer le correctif.")
    if contrat is not None:
        lignes.append("[LIVRABLE_CONTRAT] " + json.dumps(contrat, ensure_ascii=False))
    return "\n".join(lignes)


@pytest.fixture()
def env_faux_executeur(tmp_path, monkeypatch):
    """Faux executeur isole : tasks.db jetable, depot git jetable avec branche alpha + tache, faux hub & alertes."""
    monkeypatch.setenv("NOKIDO_BUS_TACHES", "0")
    monkeypatch.setenv("NOKIDO_VERDICT_AUTO", "0")
    db_path = tmp_path / "tasks.db"
    c = sqlite3.connect(db_path)
    c.execute(_SCHEMA)
    c.commit()
    c.close()
    monkeypatch.setattr(E, "TASKS_DB", db_path)
    monkeypatch.setattr(E, "_TENTATIVE_PRISE", {})
    monkeypatch.setattr(E, "_WORKDIR_TACHE", {})
    monkeypatch.setattr(E, "_palier_pression", lambda: "CALME")
    monkeypatch.setattr(E, "_caviarder", lambda txt: str(txt or ""))
    monkeypatch.setattr(E, "_jeton_de_la_brique", lambda: "tok_test")
    monkeypatch.setattr(E, "_wt_accorder_ecriture_bac", lambda c, a: (True, "ok"))

    alertes: list[tuple[str, str, str]] = []
    monkeypatch.setattr(E, "_alerter_owner", lambda s, g, d: (alertes.append((s, g, d)) or "emise"))

    hub_appels: list[tuple[str, dict]] = []
    compteur = {"n": 0}

    def faux_hub(tool: str, args: dict, token: str = "", timeout: int = 60) -> dict:
        hub_appels.append((tool, dict(args)))
        if tool == "task" and args.get("action") == "assign":
            compteur["n"] += 1
            sid = f"job_suite_{compteur['n']}"
            desc = args.get("task") or args.get("description") or ""
            agent = str(args.get("agent") or "ANTIGRAVITY").upper()
            con = sqlite3.connect(db_path)
            con.execute(
                "INSERT INTO tasks (id, description, agent, status, created_at, updated_at, job_id) "
                "VALUES (?,?,?,?,?,?,?)",
                (sid, desc, agent, "pending", "2026-11-23T20:00:00", "2026-11-23T20:00:00", sid),
            )
            con.commit()
            con.close()
            return {"result": {"content": [{"text": json.dumps({"ok": True, "task_id": sid, "agent": agent})}]}}
        return {"result": {"content": [{"text": json.dumps({"ok": True})}]}}

    monkeypatch.setattr(E, "_hub_call", faux_hub)

    depot = tmp_path / "depot"
    depot.mkdir()
    _git(depot, "init", "-q", "-b", "alpha")
    (depot / "app").mkdir()
    (depot / "app" / "__init__.py").write_text("", encoding="utf-8")
    (depot / "app" / "cible.py").write_text("VALEUR = 0\n", encoding="utf-8")
    _git(depot, "add", "-A")
    _git(depot, "commit", "-q", "-m", "base")
    monkeypatch.setattr(E, "ROOT", depot)
    monkeypatch.setattr(E, "_racine_worktrees_taches", lambda: tmp_path / "wt_taches")

    return {"db": db_path, "depot": depot, "alertes": alertes, "hub": hub_appels, "wt_root": tmp_path / "wt_taches"}


def _inserer_tache(db_path: Path, tid: str, desc: str, agent: str = "ANTIGRAVITY",
                   status: str = "running") -> None:
    con = sqlite3.connect(db_path)
    con.execute(
        "INSERT INTO tasks (id, description, agent, status, created_at, updated_at, job_id) "
        "VALUES (?,?,?,?,?,?,?)",
        (tid, desc, agent, status, "2026-11-23T20:00:00", "2026-11-23T20:00:00", tid),
    )
    con.commit()
    con.close()


def _lire_tache(db_path: Path, tid: str) -> dict:
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        r = con.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
        return dict(r) if r else {}
    finally:
        con.close()


def _toutes_taches(db_path: Path) -> list[dict]:
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute("SELECT * FROM tasks ORDER BY rowid").fetchall()]
    finally:
        con.close()


def _ouvrir_branche_tache(env: dict, tid: str, agent: str = "ANTIGRAVITY",
                          repartir_de=None) -> tuple[Path, tuple]:
    wt = E._wt_tache_ouvrir(agent, tid, depot=env["depot"], racine=env["wt_root"], repartir_de=repartir_de)
    avant = E._etat_git(str(wt))
    return wt, avant


def _committer_red(wt: Path, msg: str = "test(agy): RED -- test rouge", corps: str = "", suffixe: str = "") -> str:
    (wt / "tests" / "nr").mkdir(parents=True, exist_ok=True)
    (wt / NR_PATH).write_text(
        f"from app.cible import VALEUR\n\ndef test_valeur():\n    assert VALEUR == 1{suffixe}\n",
        encoding="utf-8",
    )
    _git(wt, "add", NR_PATH)
    _git(wt, "commit", "-q", "-m", msg, *(["-m", corps] if corps else []))
    return _git(wt, "rev-parse", "HEAD").stdout.strip()


def test_red_seul_message_red_cree_suite_avec_sha_et_pointeur(env_faux_executeur):
    desc = _desc()
    tid = "job_orig_001"
    _inserer_tache(env_faux_executeur["db"], tid, desc, agent="ANTIGRAVITY")
    wt, avant = _ouvrir_branche_tache(env_faux_executeur, tid)
    sha = _committer_red(wt, msg="test(agy): RED -- attend VALEUR == 1")
    branche = _git(wt, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()

    ok, effet, rendu = E._juger_livraison(True, "RED livre.", str(wt), avant, desc=desc)
    assert ok is False and "contrat livrable tests_verts : rejeu ROUGE" in effet

    E._clore_delegation(tid, "tok", ok, f"{effet} | RED livre.", intent=rendu, workdir=str(wt), verdict=effet)

    orig = _lire_tache(env_faux_executeur["db"], tid)
    assert orig["status"] == "failed"
    assert orig["relances"] == 1

    taches = _toutes_taches(env_faux_executeur["db"])
    assert len(taches) == 2
    suite = taches[1]
    assert suite["status"] == "pending"
    assert suite["agent"] == "ANTIGRAVITY"
    assert suite["relance_de"] == tid
    assert suite["relances"] == 1
    assert f"repartir du commit {sha} sur la branche {branche}" in suite["description"]
    assert POINTEUR in suite["description"]
    assert "[LIVRABLE_CONTRAT]" in suite["description"]
    assert env_faux_executeur["alertes"] == []


def test_red_seul_nr_contrat_modifie_sans_prefixe_red_cree_suite(env_faux_executeur):
    desc = _desc()
    tid = "job_orig_nr_seul"
    _inserer_tache(env_faux_executeur["db"], tid, desc, agent="CLAUDE_HEADLESS")
    wt, avant = _ouvrir_branche_tache(env_faux_executeur, tid, agent="CLAUDE_HEADLESS")
    sha = _committer_red(wt, msg="chore(claude): ajout du test de non-regression")
    branche = _git(wt, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()

    ok, effet, rendu = E._juger_livraison(True, "test ajoute", str(wt), avant, desc=desc)
    assert ok is False and "rejeu ROUGE" in effet

    E._clore_delegation(tid, "tok", ok, f"{effet} | test ajoute", intent=rendu, workdir=str(wt), verdict=effet)

    taches = _toutes_taches(env_faux_executeur["db"])
    assert len(taches) == 2
    suite = taches[1]
    assert suite["agent"] == "CLAUDE_HEADLESS"
    assert suite["relance_de"] == tid
    assert f"repartir du commit {sha} sur la branche {branche}" in suite["description"]
    assert POINTEUR in suite["description"]


@pytest.mark.timeout(300)  # rejoue un VRAI pytest par livraison (_rejouer_contrat_tests) : 60 s trop court (23/11)
def test_troisieme_echec_pas_de_relance_et_alerte(env_faux_executeur):
    desc = _desc()
    t0 = "job_budget_0"
    _inserer_tache(env_faux_executeur["db"], t0, desc)

    # Echec 1 (origine -> relance 1)
    wt0, av0 = _ouvrir_branche_tache(env_faux_executeur, t0)
    _committer_red(wt0, msg="test(agy): RED -- tour 0")
    ok0, ef0, r0 = E._juger_livraison(True, "RED 0", str(wt0), av0, desc=desc)
    E._clore_delegation(t0, "tok", ok0, f"{ef0} | RED 0", intent=r0, workdir=str(wt0), verdict=ef0)
    E._wt_tache_retirer(wt0, depot=env_faux_executeur["depot"])

    t1 = _toutes_taches(env_faux_executeur["db"])[1]["id"]
    desc1 = _lire_tache(env_faux_executeur["db"], t1)["description"]
    wt1, av1 = _ouvrir_branche_tache(env_faux_executeur, t1, repartir_de=E._repartir_de_consigne(desc1))
    _committer_red(wt1, msg="test(agy): RED -- tour 1", suffixe="  # tour 1")
    ok1, ef1, r1 = E._juger_livraison(True, "RED 1", str(wt1), av1, desc=desc1)
    E._clore_delegation(t1, "tok", ok1, f"{ef1} | RED 1", intent=r1, workdir=str(wt1), verdict=ef1)
    E._wt_tache_retirer(wt1, depot=env_faux_executeur["depot"])

    taches_apres_2 = _toutes_taches(env_faux_executeur["db"])
    assert len(taches_apres_2) == 3
    t2 = taches_apres_2[2]["id"]
    assert taches_apres_2[2]["relance_de"] == t0
    assert taches_apres_2[2]["relances"] == 2
    assert env_faux_executeur["alertes"] == []

    # 3e echec (t2) : budget de 2 relances epuise -> aucune 3e relance + alerte au corps
    desc2 = _lire_tache(env_faux_executeur["db"], t2)["description"]
    wt2, av2 = _ouvrir_branche_tache(env_faux_executeur, t2, repartir_de=E._repartir_de_consigne(desc2))
    _committer_red(wt2, msg="test(agy): RED -- tour 2", suffixe="  # tour 2")
    ok2, ef2, r2 = E._juger_livraison(True, "RED 2", str(wt2), av2, desc=desc2)
    E._clore_delegation(t2, "tok", ok2, f"{ef2} | RED 2", intent=r2, workdir=str(wt2), verdict=ef2)

    assert len(_toutes_taches(env_faux_executeur["db"])) == 3, "aucune 3e relance ne doit naitre"
    assert _lire_tache(env_faux_executeur["db"], t2)["status"] == "failed"
    assert len(env_faux_executeur["alertes"]) == 1
    sujet, gravite, detail = env_faux_executeur["alertes"][0]
    assert t0 in sujet and t0 in detail
    assert gravite in ("warn", "error", "critical")


def test_echec_autre_type_pas_de_relance(env_faux_executeur):
    # Cas A : commit de code (non RED) et tests toujours rouges -> pas de relance
    desc_a = _desc()
    tid_a = "job_code_rouge"
    _inserer_tache(env_faux_executeur["db"], tid_a, desc_a)
    wt_a, av_a = _ouvrir_branche_tache(env_faux_executeur, tid_a)
    (wt_a / "tests" / "nr").mkdir(parents=True, exist_ok=True)
    (wt_a / NR_PATH).write_text("from app.cible import VALEUR\n\ndef test_v():\n    assert VALEUR == 1\n",
                                 encoding="utf-8")
    (wt_a / "app" / "cible.py").write_text("VALEUR = 99\n", encoding="utf-8")
    _git(wt_a, "add", "-A")
    _git(wt_a, "commit", "-q", "-m", "fix(agy): tentative incomplete")
    ok_a, ef_a, r_a = E._juger_livraison(True, "fait", str(wt_a), av_a, desc=desc_a)
    assert ok_a is False
    E._clore_delegation(tid_a, "tok", ok_a, f"{ef_a} | fait", intent=r_a, workdir=str(wt_a), verdict=ef_a)

    # Cas B : contrat `commit` (pas `tests_verts`) -> pas de relance
    desc_b = _desc(contrat={"livrable": {"type": "commit", "chemins": ["app/cible.py"]}})
    tid_b = "job_contrat_commit"
    _inserer_tache(env_faux_executeur["db"], tid_b, desc_b)
    wt_b, _ = _ouvrir_branche_tache(env_faux_executeur, tid_b)
    _committer_red(wt_b, msg="test(agy): RED -- hors tests_verts")
    E._clore_delegation(tid_b, "tok", False, "[RIEN PRODUIT] 0 commit | echec",
                        workdir=str(wt_b), verdict="[RIEN PRODUIT] contrat livrable commit : 0 commit produit")

    # Cas C : cause QUOTA meme avec commit RED -> pas de relance
    tid_c = "job_quota"
    _inserer_tache(env_faux_executeur["db"], tid_c, desc_a)
    wt_c, _ = _ouvrir_branche_tache(env_faux_executeur, tid_c)
    _committer_red(wt_c, msg="test(agy): RED -- quota")
    E._clore_delegation(tid_c, "tok", False,
                        "commits produits : 1 (a..b) ; fichiers non commites : 0 ; "
                        "[RIEN PRODUIT] contrat livrable tests_verts : rejeu ROUGE : 1/1 | quota exceeded",
                        workdir=str(wt_c),
                        verdict="commits produits : 1 (a..b) ; fichiers non commites : 0 ; "
                                "[RIEN PRODUIT] contrat livrable tests_verts : rejeu ROUGE : 1/1 | quota exceeded")

    # Cas D : 0 commit produit -> pas de relance
    tid_d = "job_zero_commit"
    _inserer_tache(env_faux_executeur["db"], tid_d, desc_a)
    wt_d, _ = _ouvrir_branche_tache(env_faux_executeur, tid_d)
    E._clore_delegation(tid_d, "tok", False,
                        "[effet observe] commits produits : 0 (aaa..aaa) ; fichiers non commites : 0 ; "
                        "[RIEN PRODUIT] contrat livrable tests_verts : rejeu ROUGE : 1/1 | rien",
                        workdir=str(wt_d),
                        verdict="[effet observe] commits produits : 0 (aaa..aaa) ; fichiers non commites : 0 ; "
                                "[RIEN PRODUIT] contrat livrable tests_verts : rejeu ROUGE : 1/1")

    assert len(_toutes_taches(env_faux_executeur["db"])) == 4
    assert env_faux_executeur["alertes"] == []


def test_red_puis_green_sur_tache_suite_clot_completed(env_faux_executeur):
    desc = _desc()
    t0 = "job_red_puis_green"
    _inserer_tache(env_faux_executeur["db"], t0, desc)
    wt0, av0 = _ouvrir_branche_tache(env_faux_executeur, t0)
    sha0 = _committer_red(wt0, msg="test(agy): RED -- attend VALEUR == 1")
    ok0, ef0, r0 = E._juger_livraison(True, "RED seul", str(wt0), av0, desc=desc)
    E._clore_delegation(t0, "tok", ok0, f"{ef0} | RED seul", intent=r0, workdir=str(wt0), verdict=ef0)
    E._wt_tache_retirer(wt0, depot=env_faux_executeur["depot"])

    suite = _toutes_taches(env_faux_executeur["db"])[1]
    assert sha0 in suite["description"]

    # La suite repart de la branche RED, implemente le correctif et passe VERT
    wt1, av1 = _ouvrir_branche_tache(env_faux_executeur, suite["id"],
                                     repartir_de=E._repartir_de_consigne(suite["description"]))
    assert (wt1 / NR_PATH).exists(), "le NR du commit RED doit etre deja present dans le worktree de suite"
    (wt1 / "app" / "cible.py").write_text("VALEUR = 1\n", encoding="utf-8")
    _git(wt1, "add", "app/cible.py")
    _git(wt1, "commit", "-q", "-m", "fix(agy): VALEUR = 1")

    ok1, ef1, r1 = E._juger_livraison(True, "Tout est vert.", str(wt1), av1, desc=suite["description"])
    assert ok1 is True, ef1
    E._clore_delegation(suite["id"], "tok", ok1, f"{ef1} | Tout est vert.", intent=r1, workdir=str(wt1), verdict=ef1)

    assert _lire_tache(env_faux_executeur["db"], suite["id"])["status"] == "completed"
    assert len(_toutes_taches(env_faux_executeur["db"])) == 2
    assert env_faux_executeur["alertes"] == []


def test_description_suite_preserve_reserve_a_et_remplace_ancien_entete():
    d0 = _desc(entete="RESERVE A CLAUDE_HEADLESS")
    d1 = E._description_suite_apres_red(d0, "a" * 40, "tache/claude_headless/abc1")
    assert E._reservee_a(d1) == "CLAUDE_HEADLESS"
    assert "repartir du commit " + ("a" * 40) + " sur la branche tache/claude_headless/abc1" in d1
    assert POINTEUR in d1

    d2 = E._description_suite_apres_red(d1, "b" * 40, "tache/claude_headless/def2")
    assert E._reservee_a(d2) == "CLAUDE_HEADLESS"
    assert ("a" * 40) not in d2
    assert "repartir du commit " + ("b" * 40) + " sur la branche tache/claude_headless/def2" in d2
    assert POINTEUR in d2
