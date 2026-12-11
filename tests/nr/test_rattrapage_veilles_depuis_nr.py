"""NR 04/12 (owner : « go rattrape toutes les veilles depuis mars ») : l'organe ne digerait que le statut
ingere_non_digere (49) alors que l'audit compte 239 veilles ingerees SANS fiche, surtout `completed*`. Perimetre du
rattrapage = veilles depuis une date, ingestion > 0, statut ingere/complete, sans fiche dans docs/veilles ; le worker
le deroule par lots tant que sandbox/veille_rattrapage.wanted existe, puis le retire quand il ne reste rien."""
import json
import sqlite3
import sys
from pathlib import Path

from nokido_agent.app import forge_watch_agent as W

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "tools"))
import forge_watch_agent_worker as WK  # noqa: E402


def _conn():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE watch_jobs (id TEXT, theme TEXT, status TEXT, created_at TEXT, n_ingested INTEGER)")
    rows = [("wj_aaaaaaaa01", "t", "completed", "2026-03-05", 12),        # retenue
            ("wj_bbbbbbbb02", "t", "ingere_non_digere", "2026-06-01", 3),  # retenue
            ("wj_cccccccc03", "t", "completed", "2026-02-20", 9),          # avant mars
            ("wj_dddddddd04", "t", "completed_empty", "2026-04-01", 0),    # vide
            ("wj_eeeeeeee05", "t", "failed", "2026-04-01", 5),             # echec
            ("wj_ffffffff06", "t", "completed", "2026-05-01", 7),          # deja une fiche
            ("wj_99999999a7", "t", "completed_partial", "2026-07-01", 4)]  # retenue
    c.executemany("INSERT INTO watch_jobs VALUES (?,?,?,?,?)", rows)
    return c


def test_perimetre_du_rattrapage(tmp_path, monkeypatch):
    (tmp_path / "docs" / "veilles").mkdir(parents=True)
    (tmp_path / "docs" / "veilles" / "fiche_x.md").write_text("source wj_ffffffff06\n", encoding="utf-8")
    # 06/12 (critique externe P0, NR test_wj_avec_fiche_preuve_canonique_nr) : seule une fiche Pipeline B VALIDE solde
    # une veille ; la validation (testee ailleurs) est simulee ici pour isoler le perimetre.
    monkeypatch.setattr(W, "valider_fiche_pipeline_b", lambda p, job_id=None: (job_id == "wj_ffffffff06", ""))
    ids = [j for j, _t in W.veilles_rattrapables(_conn(), "2026-03-01", racine=tmp_path)]
    assert ids == ["wj_aaaaaaaa01", "wj_bbbbbbbb02", "wj_99999999a7"], ids


def test_vague_candidats_suit_le_perimetre(tmp_path):
    conn = _conn()
    rep = tmp_path / "docs" / "veilles" / "brouillons"
    rep.mkdir(parents=True)
    for jid in ("wj_aaaaaaaa01", "wj_cccccccc03"):
        (rep / f"brouillon_{jid}_x.md").write_text("# B\nchunks_lus=3\n", encoding="utf-8")
    vus = []
    W.vague_candidats(conn, racine=tmp_path, depuis="2026-03-01",
                      candidat_fn=lambda br, racine=None, timeout=None: vus.append(br.name) or {"statut": "INCOMPLET"})
    assert vus == ["brouillon_wj_aaaaaaaa01_x.md"], vus


def test_worker_deroule_puis_retire_la_demande(tmp_path):
    flag = tmp_path / "veille_rattrapage.wanted"
    flag.write_text(json.dumps({"depuis": "2026-03-01"}), encoding="utf-8")
    appels = []
    etapes = {"brouillons": lambda d, n: appels.append(("b", d)) or {"faits": 0},
              "candidats": lambda d, n: appels.append(("c", d)) or {"faits": 0},
              "promotion": lambda d, n: appels.append(("p", d)) or {"faits": 0}}
    # 05/12 soir : TERMINE exige une file RELUE vide (critique P0, NR test_rattrapage_cycle_de_vie_nr)
    r = WK._tick_rattrapage(flag=flag, marque=tmp_path / "m", admission_fn=lambda: {"admit": True}, etapes=etapes,
                            restants_fn=lambda d: [])
    assert [a for a, _d in appels] == ["b", "c", "p"] and all(d == "2026-03-01" for _a, d in appels)
    assert r["etat"] == "TERMINE" and not flag.exists(), r


def test_worker_sans_demande_ne_fait_rien(tmp_path):
    r = WK._tick_rattrapage(flag=tmp_path / "absent.wanted", marque=tmp_path / "m",
                            admission_fn=lambda: {"admit": True}, etapes={})
    assert r["etat"] == "AUCUNE_DEMANDE"
