# -*- coding: utf-8 -*-
"""NR : la soif livre ses enquetes de code jusqu'a alpha (docs/enquetes/73232a920f1b2d90.md §2.3, §3).

Avant : le demon deposait puis ne relisait jamais ; 14 rapports restaient sur leurs branches, et une tache echouee
(`completed` + ERR_INTERNAL) n'etait jamais redeposee. Le verdict se lit sur l'INTENT, jamais sur le statut.
Aucun acte reel : `_reconcilier`, `_deposer_enquete` et la joignabilite sont doubles.
"""
import importlib
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

daemon = importlib.import_module("forge_epistemic_daemon")

OK = ('[effet observe] commits produits : 1 (aaaaaaaaa..bbbbbbbbb) ; fichiers non commites : 0 | fait '
      '{"intent":"OK_DONE","pointer_ref":"docs/enquetes/cle1.md"}')
KO = ('[effet observe] commits produits : 0 (aaaaaaaaa..aaaaaaaaa) ; fichiers non commites : 0 | consigne '
      '{"intent":"OK_DONE"} puis {"intent":"ERR_INTERNAL"}')


def _banc(monkeypatch, tmp_path, taches, cles=("cle1",), decision="INTEGRE", actif=True):
    etat = tmp_path / "etat.json"
    etat.write_text(json.dumps({"cles": {c: {"task_id": "T_%s" % c, "ts": 1.0} for c in cles}, "jours": {}}),
                    encoding="utf-8")
    db = tmp_path / "tasks.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, agent TEXT, status TEXT, result TEXT, description TEXT)")
    for tid, (statut, result) in taches.items():
        conn.execute("INSERT INTO tasks VALUES (?,?,?,?,?)",
                     (tid, "OPENCODE_GLM", statut, result, "SEUL fichier : docs/enquetes/%s.md" % tid[2:]))
    conn.commit()
    conn.close()
    if actif:
        monkeypatch.setenv("LAFORGE_EPISTEMIC_ENQUETE_CODE", "1")
    else:
        monkeypatch.delenv("LAFORGE_EPISTEMIC_ENQUETE_CODE", raising=False)
    integres, depots, journal = [], [], []

    def _reconcilier(sha, fichiers, **kw):
        integres.append((sha, fichiers, kw))
        r = {"decision": decision, "plan": {"a_integrer": list(fichiers), "hors_consigne": []}}
        if decision == "INTEGRE":
            r["commit"] = "c" * 40
        return r

    monkeypatch.setattr(daemon.ev, "corps_sous_tension", lambda: (False, "test"))
    monkeypatch.setattr(daemon, "_ENQUETE_CODE_ETAT", etat)
    monkeypatch.setattr(daemon, "_TASKS_DB", db)
    monkeypatch.setattr(daemon, "_reconcilier", _reconcilier)
    monkeypatch.setattr(daemon, "_deposer_enquete",
                        lambda d, agent="?": depots.append((d, agent)) or {"task_id": "R%d" % len(depots)})
    monkeypatch.setattr(daemon, "_executeur_joignable", lambda a: True)
    monkeypatch.setattr(daemon, "_journal", journal.append)
    monkeypatch.setattr(daemon, "_rapport_dans_alpha", lambda c: None, raising=False)
    return lambda: json.loads(etat.read_text(encoding="utf-8"))["cles"], integres, depots, journal


def test_ok_done_integre_le_seul_rapport(monkeypatch, tmp_path):
    lire, integres, depots, _j = _banc(monkeypatch, tmp_path, {"T_cle1": ("completed", OK)})
    daemon._suivre_enquetes_code()
    assert [(s, f) for s, f, _k in integres] == [("bbbbbbbbb", ["docs/enquetes/cle1.md"])]
    assert integres[0][2]["apply"] is True
    assert lire()["cle1"]["integre_sha"] == "c" * 40 and lire()["cle1"]["statut"] == "INTEGREE"
    daemon._suivre_enquetes_code()
    assert len(integres) == 1 and depots == []


def test_completed_err_internal_redepose_une_fois_puis_echec_dit(monkeypatch, tmp_path):
    lire, integres, depots, journal = _banc(monkeypatch, tmp_path,
                                            {"T_cle1": ("completed", KO), "R1": ("completed", KO)})
    daemon._suivre_enquetes_code()
    assert integres == [] and len(depots) == 1
    assert depots[0][1] != "OPENCODE_GLM" and "docs/enquetes/cle1.md" in depots[0][0]
    assert lire()["cle1"]["task_id"] == "R1"
    daemon._suivre_enquetes_code()
    daemon._suivre_enquetes_code()
    assert integres == [] and len(depots) == 1
    assert lire()["cle1"]["statut"] == "ECHEC_DIT"
    assert sum("ECHEC_DIT" in x for x in journal) == 1


def test_tache_en_vol_ou_illisible_attend(monkeypatch, tmp_path):
    lire, integres, depots, _j = _banc(monkeypatch, tmp_path, {"T_cle1": ("running", OK)}, cles=("cle1", "absente"))
    daemon._suivre_enquetes_code()
    assert integres == [] and depots == []
    assert "statut" not in lire()["cle1"] and "statut" not in lire()["absente"]


def test_failed_ne_s_integre_pas_meme_s_il_cite_ok_done(monkeypatch, tmp_path):
    _l, integres, depots, _j = _banc(monkeypatch, tmp_path, {"T_cle1": ("failed", OK)})
    daemon._suivre_enquetes_code()
    assert integres == [] and len(depots) == 1


def test_un_seul_redepot_par_passage(monkeypatch, tmp_path):
    _l, _i, depots, _j = _banc(monkeypatch, tmp_path, {"T_a": ("completed", KO), "T_b": ("completed", KO)},
                               cles=("a", "b"))
    daemon._suivre_enquetes_code()
    assert len(depots) == 1


def test_aucun_autre_executeur_joignable_dit(monkeypatch, tmp_path):
    lire, _i, depots, _j = _banc(monkeypatch, tmp_path, {"T_cle1": ("completed", KO)})
    monkeypatch.setattr(daemon, "_executeur_joignable", lambda a: False)
    daemon._suivre_enquetes_code()
    assert depots == [] and lire()["cle1"]["statut"] == "ECHEC_DIT"


def test_redepot_exclut_l_executant_reel(monkeypatch, tmp_path):
    _l, _i, depots, _j = _banc(monkeypatch, tmp_path, {"T_cle1": ("failed", KO)})
    conn = sqlite3.connect(tmp_path / "tasks.db")
    conn.execute("ALTER TABLE tasks ADD COLUMN executant_observe TEXT")
    conn.execute("UPDATE tasks SET executant_observe=?", (json.dumps({"surface": "ANTIGRAVITY"}),))
    conn.commit()
    conn.close()
    daemon._suivre_enquetes_code()
    assert [a for _d, a in depots] == ["MISTRAL"]


def test_desarme_n_agit_pas(monkeypatch, tmp_path):
    lire, integres, depots, _j = _banc(monkeypatch, tmp_path, {"T_cle1": ("completed", OK)}, actif=False)
    daemon._suivre_enquetes_code()
    assert integres == [] and depots == [] and "statut" not in lire()["cle1"]


def test_refus_du_gate_reste_ouvert_et_dit_une_fois(monkeypatch, tmp_path):
    lire, integres, _d, journal = _banc(monkeypatch, tmp_path, {"T_cle1": ("completed", OK)},
                                        decision="ABANDON : le canonique n'est pas sur alpha")
    daemon._suivre_enquetes_code()
    daemon._suivre_enquetes_code()
    assert len(integres) == 2 and "integre_sha" not in lire()["cle1"]
    assert sum("ABANDON" in x for x in journal) == 1


def test_rapport_deja_dans_alpha_n_est_pas_redepose(monkeypatch, tmp_path):
    lire, integres, depots, _j = _banc(monkeypatch, tmp_path, {"T_cle1": ("failed", KO)})
    monkeypatch.setattr(daemon, "_rapport_dans_alpha", lambda c: "d" * 40, raising=False)
    daemon._suivre_enquetes_code()
    assert integres == [] and depots == []
    assert lire()["cle1"]["statut"] == "INTEGREE" and lire()["cle1"]["integre_sha"] == "d" * 40


def test_ok_done_deja_dans_alpha_ne_rejoue_pas_le_gate(monkeypatch, tmp_path):
    lire, integres, _d, _j = _banc(monkeypatch, tmp_path, {"T_cle1": ("completed", OK)})
    monkeypatch.setattr(daemon, "_rapport_dans_alpha", lambda c: "d" * 40)
    daemon._suivre_enquetes_code()
    assert integres == [] and lire()["cle1"]["statut"] == "INTEGREE"


def test_compteur_de_cycle_partage(monkeypatch):
    vus = []
    monkeypatch.setattr(daemon.ev, "collecter_sources", lambda *a, **k: {})
    monkeypatch.setattr(daemon.ev, "lire_lacunes", lambda: {"k": {"etat": next(iter(daemon.ev.ACTIVES))}})
    monkeypatch.setattr(daemon, "MAX_REMESURES_CYCLE", 0)
    monkeypatch.setattr(daemon, "_journal", lambda m: None)
    monkeypatch.setattr(daemon, "_traiter_lacune_stagnante",
                        lambda c, l, t, n, creer=None: vus.append(n) or {"voie": "attente"})
    daemon._remesurer_lacunes(enquetes_deja=1)
    assert vus == [1]
