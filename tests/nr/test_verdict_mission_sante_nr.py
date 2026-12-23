"""NR lot 4 (DLG-030..034) : verdict de mission distinct de la sante de l'executant ; OWNER_DIRECTED jamais refile."""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_task_executor as te
import forge_rsi_adaptateur_routage as rsi

LIVRE = "commits produits : 2 (a..b) ; fichiers non commites : 0"
VIDE = "[RIEN PRODUIT] commits produits : 0 ; fichiers non commites : 0"


def test_dlg030_deux_verdicts():
    v, _m = te.verdict_mission(True, "commits produits : 1 (a..b) ; fichiers non commites : 0", "")
    assert v == "SUCCESS" and te.sante_executant(v) == "SAIN"
    v, _m = te.verdict_mission(False, LIVRE, "")
    assert v == "PARTIAL"
    v, _m = te.verdict_mission(False, VIDE, "429 Too Many Requests quota exceeded")
    assert v == "QUOTA_EXHAUSTED"
    v, _m = te.verdict_mission(False, VIDE, "erreur ACP -32603 overloaded")
    assert v == "TRANSPORT_FAILURE" and te.sante_executant(v) == "PANNE"
    v, _m = te.verdict_mission(False, VIDE, "", superseded=True)
    assert v == "SUPERSEDED"


def test_dlg030_sans_preuve_unknown():
    v, _m = te.verdict_mission(False, "", "")
    assert v == "UNKNOWN"
    assert v in te.VERDICTS_MISSION


def test_dlg031_seul_transport_incremente():
    for ok, effet, detail in [(False, LIVRE, ""), (False, VIDE, "quota exceeded 429"),
                              (False, VIDE, "ERR_INTERNAL outil bloque"), (False, "", "")]:
        assert te._incremente_disjoncteur(ok, effet, detail) is False, (effet, detail)
    assert te._incremente_disjoncteur(False, VIDE, "erreur ACP -32603 overloaded") is True


def test_dlg032_recompense_sur_verdict_mission(tmp_path):
    j = tmp_path / "essai.jsonl"
    e = rsi.ESSAI_PROSPECTIF
    bras = list(e["bras"])[0]
    lignes = [{"essai": e["id"], "task_id": t, "executant": bras, "timestamp": "2026-12-16T10:00:00"}
              for t in ("t1", "t2", "t3", "t4")]
    j.write_text("\n".join(json.dumps(x) for x in lignes) + "\n", encoding="utf-8")
    for t, v in (("t1", "SUCCESS"), ("t2", "QUALITY_FAILURE"), ("t3", "SUPERSEDED"), ("t4", "UNKNOWN")):
        ok, _ = rsi.consigner_verdict(t, False, "X", "c", journal=j, verdict_mission=v)
        assert ok
    c = rsi.etat_essai(journal=j)["itt"][bras]
    assert c["succes"] == 1 and c["echecs"] == 1 and c.get("exclus") == 2


def _base(tmp_path, monkeypatch, desc, mode=None):
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, description TEXT, agent TEXT, status TEXT, result TEXT, "
              "mode_delegation TEXT, motif_attente TEXT, reaffectations TEXT, updated_at TEXT)")
    c.execute("INSERT INTO tasks(id,description,agent,status,mode_delegation) VALUES ('t1',?,?,?,?)",
              (desc, "CLAUDE_HEADLESS", "running", mode))
    c.commit()
    c.close()
    monkeypatch.setattr(te, "_db", lambda: sqlite3.connect(db))
    monkeypatch.setattr(te, "_RACINE_DEPOT", tmp_path)
    monkeypatch.delenv("LAFORGE_JOURNAL_TACHES_DIR", raising=False)  # le journal lu est tmp_path/sandbox
    return db


def test_dlg033_owner_directed_jamais_reaffectee(tmp_path, monkeypatch):
    db = _base(tmp_path, monkeypatch, "faire x", "OWNER_DIRECTED")
    monkeypatch.setattr(te, "_ignorer_si_remplacee", lambda *a, **k: False)
    vers = te._reaffecter({"id": "t1", "agent": "CLAUDE_HEADLESS", "description": "faire x"},
                          "NON LIVRE apres delegation (echec sans livraison)")
    assert vers is None
    r = sqlite3.connect(db).execute("SELECT agent, motif_attente FROM tasks WHERE id='t1'").fetchone()
    assert r[0] == "CLAUDE_HEADLESS" and "decision du mandant" in r[1]
    lignes = (tmp_path / "sandbox" / "journal_taches.jsonl").read_text(encoding="utf-8").splitlines()
    ev = [json.loads(x) for x in lignes]
    assert ev[-1]["type"] == "attente_mandant" and ev[-1]["proposition"]


def test_dlg033_alias_hors_essai_dans_description(tmp_path, monkeypatch):
    _base(tmp_path, monkeypatch, "hors_essai: methode\nfaire x")
    assert te._est_owner_directed("t1", "hors_essai: methode\nfaire x") is True


def test_dlg033_negatif_optimize_reste_reaffectable(tmp_path, monkeypatch):
    _base(tmp_path, monkeypatch, "faire x", None)
    assert te._est_owner_directed("t1", "faire x") is False


def _journal_isole(tmp_path, monkeypatch):
    """Journal chaine et disjoncteur dans tmp_path, recompense RSI neutralisee : aucun artefact dans le depot."""
    monkeypatch.setattr(te, "_RACINE_DEPOT", tmp_path)
    monkeypatch.delenv("LAFORGE_JOURNAL_TACHES_DIR", raising=False)
    monkeypatch.setattr(rsi, "consigner_verdict", lambda *a, **k: (False, "hors essai (test)"))
    monkeypatch.setattr(te, "_remplacante_de", lambda *_a, **_k: None)
    appels = []
    monkeypatch.setattr(te, "enregistrer_echec_executeur", lambda a, d="", **k: appels.append(("echec", a)))
    monkeypatch.setattr(te, "enregistrer_succes_executeur", lambda a: appels.append(("succes", a)))
    return tmp_path / "sandbox" / "journal_taches.jsonl", appels


def _registre():
    try:
        from nokido_agent.app import forge_mcp_registry as reg
    except ImportError:
        from app import forge_mcp_registry as reg
    return reg


def test_dlg030_031_fin_de_voie_journal_chaine_et_disjoncteur(tmp_path, monkeypatch):
    """Positif : un TRANSPORT_FAILURE journalise les deux verdicts + l'executant reel par l'ecrivain CHAINE et ouvre
    le disjoncteur sous la cle lue par _reaffecter ; un succes le referme."""
    j, appels = _journal_isole(tmp_path, monkeypatch)
    v, s = te._fin_de_voie("t1", "CODEX", False, VIDE, "erreur ACP -32603 overloaded", executant_reel="CODEX_FREE:groq")
    assert (v, s) == ("TRANSPORT_FAILURE", "PANNE")
    assert appels == [("echec", "CODEX")]
    v, s = te._fin_de_voie("t2", "CODEX", True, "commits produits : 1 (a..b) ; fichiers non commites : 0", "")
    assert (v, s) == ("SUCCESS", "SAIN") and appels[-1] == ("succes", "CODEX")
    ev = [json.loads(x) for x in j.read_text(encoding="utf-8").splitlines()]
    assert [e["type"] for e in ev] == ["fin", "fin"]
    assert ev[0]["verdict_mission"] == "TRANSPORT_FAILURE" and ev[0]["sante_executant"] == "PANNE"
    assert ev[0]["executant_reel"] == "CODEX_FREE:groq" and ev[1]["executant_reel"] == "CODEX"
    assert ev[1]["prev_hash"]  # chaine : pas un append brut
    assert _registre().verifier_journal_taches(j)["ok"] is True


def test_dlg031_fin_de_voie_negatif_quota_qualite_partiel_n_ouvrent_rien(tmp_path, monkeypatch):
    _j, appels = _journal_isole(tmp_path, monkeypatch)
    for effet, detail in [(LIVRE, ""), (VIDE, "429 Too Many Requests quota exceeded"),
                          (VIDE, "ERR_INTERNAL outil bloque"), ("", "")]:
        te._fin_de_voie("t1", "ANTIGRAVITY", False, effet, detail)
    assert appels == []


def test_dlg030_toutes_les_voies_passent_par_fin_de_voie():
    """Cablage par AST : chaque voie de delegation journalise ses verdicts et regle le disjoncteur par le meme organe,
    sous la cle que lit _reaffecter, sans appeler directement enregistrer_echec_executeur."""
    import ast

    tree = ast.parse((ROOT / "tools" / "forge_task_executor.py").read_text(encoding="utf-8"))
    fonctions = {n.name: n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    attendus = {
        "_delegate_to_claude": ("name", "nom_agent"),
        "_delegate_to_codex": ("const", "CODEX"),
        "_delegate_to_agy": ("const", "ANTIGRAVITY"),
        "_delegate_to_vibe": ("const", "MISTRAL"),
        "_delegate_to_opencode": ("name", "inst"),
        "_delegate_to_mammouth": ("name", "inst"),
    }
    for voie, (genre_cle, val_cle) in attendus.items():
        fn = fonctions[voie]
        # 20/12 (famille 948841519) : une voie enveloppee garde son corps dans <voie>_corps ; le contrat porte sur les deux.
        appels = [n for f in (fn, fonctions.get(voie + "_corps")) if f is not None
                  for n in ast.walk(f) if isinstance(n, ast.Call)]
        fin_calls = [
            c for c in appels
            if isinstance(c.func, ast.Name) and c.func.id == "_fin_de_voie"
            and len(c.args) >= 2
            and isinstance(c.args[0], ast.Name) and c.args[0].id == "task_id"
            and (
                (genre_cle == "name" and isinstance(c.args[1], ast.Name) and c.args[1].id == val_cle)
                or (genre_cle == "const" and isinstance(c.args[1], ast.Constant) and c.args[1].value == val_cle)
            )
        ]
        assert fin_calls, voie
        echecs_directs = [
            c for c in appels
            if isinstance(c.func, ast.Name) and c.func.id == "enregistrer_echec_executeur"
        ]
        assert not echecs_directs, voie

    agy = fonctions["_delegate_to_agy"]
    agy_appels = [n for n in ast.walk(agy) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
    fin_lines = [c.lineno for c in agy_appels if c.func.id == "_fin_de_voie"]
    quota_lines = [
        c.lineno for c in agy_appels
        if c.func.id == "_est_quota_epuise" and c.args and isinstance(c.args[0], ast.Name) and c.args[0].id == "detail"
    ]
    assert fin_lines and quota_lines and min(fin_lines) < min(quota_lines)  # QUOTA_EXHAUSTED journalise aussi


def _base_refile(tmp_path, monkeypatch, mode):
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, description TEXT, agent TEXT, status TEXT, result TEXT, "
              "mode_delegation TEXT, motif_attente TEXT, reaffectations TEXT, created_at TEXT, updated_at TEXT)")
    c.execute("INSERT INTO tasks(id,description,agent,status,mode_delegation,created_at) "
              "VALUES ('t1','faire x','CODEX','pending',?,'2026-12-01T00:00:00')", (mode,))
    c.commit()
    c.close()

    def _db():
        cx = sqlite3.connect(db)
        cx.row_factory = sqlite3.Row
        return cx
    monkeypatch.setattr(te, "_db", _db)
    monkeypatch.setattr(te, "_RACINE_DEPOT", tmp_path)
    monkeypatch.delenv("LAFORGE_JOURNAL_TACHES_DIR", raising=False)
    monkeypatch.setattr(te, "lire_pouls_boucle", lambda a, maintenant=None: ("PERIME", {"pourquoi": "test"}))
    monkeypatch.setattr(te, "_pending_depuis", lambda r: 0.0)
    monkeypatch.setattr(te, "_dependances_pretes", lambda c, tid: (True, ""))
    alertes = []
    monkeypatch.setattr(te, "_alerter_owner", lambda *a, **k: alertes.append(a))
    reaff = []
    monkeypatch.setattr(te, "_reaffecter", lambda r, m, ordre=None, rendu="": reaff.append(r["id"]) or "MISTRAL")
    return db, alertes, reaff


def test_dlg033_refile_respecte_owner_directed(tmp_path, monkeypatch):
    """Positif : le refile ne reaffecte JAMAIS une tache OWNER_DIRECTED ; elle reste pending chez son agent,
    decision du mandant journalisee (ecrivain chaine), alerte honnete (pas « aucun executeur capable »)."""
    db, alertes, reaff = _base_refile(tmp_path, monkeypatch, "OWNER_DIRECTED")
    res = te.refiler_non_reclamees(maintenant=10_000_000.0)
    assert reaff == [] and res["refilees"] == []
    assert res["owner_directed"] == ["t1"] and "t1" not in res["laissees"]
    r = sqlite3.connect(db).execute("SELECT status, agent FROM tasks WHERE id='t1'").fetchone()
    assert tuple(r) == ("pending", "CODEX")
    assert alertes and "AUCUN executeur capable" not in alertes[-1][2] and "mandant" in alertes[-1][2]
    j = tmp_path / "sandbox" / "journal_taches.jsonl"
    ev = [json.loads(x) for x in j.read_text(encoding="utf-8").splitlines()]
    assert ev[-1]["type"] == "attente_mandant" and ev[-1]["origine"] == "refile" and ev[-1]["proposition"]
    assert _registre().verifier_journal_taches(j)["ok"] is True


def test_dlg033_refile_negatif_optimize_reste_refilee(tmp_path, monkeypatch):
    _db, _alertes, reaff = _base_refile(tmp_path, monkeypatch, None)
    res = te.refiler_non_reclamees(maintenant=10_000_000.0)
    assert reaff == ["t1"] and res["refilees"][0]["vers"] == "MISTRAL" and res["owner_directed"] == []


def test_fetch_batch_brut_rend_des_rows_meme_sur_connexion_nue(monkeypatch):
    c = sqlite3.connect(":memory:")  # row_factory NON regle par l'appelant
    c.execute("CREATE TABLE tasks (id TEXT, description TEXT, agent TEXT, job_id TEXT, status TEXT, created_at TEXT, "
              "lease_until TEXT)")
    c.execute("INSERT INTO tasks VALUES ('t1','faire x','CODEX','j1','pending','2026-12-01T00:00:00',NULL)")
    c.commit()
    lignes = te._fetch_batch_brut(c, "CODEX")
    assert lignes and isinstance(lignes[0], sqlite3.Row)
    assert lignes[0]["description"] == "faire x" and lignes[0][0] == "t1"
    monkeypatch.setattr(te, "_servables_par_le_generique", lambda: {"CODEX"})
    lignes = te._fetch_batch_brut(c, None)
    assert lignes and isinstance(lignes[0], sqlite3.Row) and lignes[0]["agent"] == "CODEX"
    assert c.row_factory is None  # la connexion de l'appelant n'est pas modifiee


def test_dlg034_err_internal_cite_le_rendu():
    v, m = te.verdict_mission(False, VIDE, "ERR_INTERNAL : outil bloque",
                              rendu_preserve="sandbox/rendus_delegues/t1__A__1.txt")
    assert v == "QUALITY_FAILURE" and "sandbox/rendus_delegues/t1__A__1.txt" in m
