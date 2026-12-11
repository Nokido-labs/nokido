# -*- coding: utf-8 -*-
"""NR 06/12 (critique ChatGPT P2 « triage non calibre sur les faux negatifs » : on ne sait pas combien de veilles utiles
le tri deterministe ecarte). Une veille `ecartee_par_tri` non encore calibree est relue par un grand modele sur SES
fragments E<n> : APPORTE avec au moins une preuve reelle = FAUX_NEGATIF, la veille est ROUVERTE (analyse + jury
complets) ; N_APPORTE_PAS = ECART_CONFIRME ; APPORTE sans preuve reelle = ILLISIBLE, jamais une reouverture. Un juge
MUET n'ecrit rien (une panne ne consomme pas l'echantillon). Echantillon borne (cible) ; taux au journal. Etape du
lot de rattrapage, jamais comptee comme progres (c'est une mesure)."""
import importlib.util
import json
import sqlite3
import sys
from pathlib import Path

from nokido_agent.app import forge_watch_agent as W

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app", ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
_spec = importlib.util.spec_from_file_location("ww_calib", ROOT / "tools" / "forge_watch_agent_worker.py")
WW = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(WW)

JID = "wj_ab12cd34ef"


def _racine(tmp_path, jid=JID, motif="tri : hors_sujet", ts="2026-12-06T00:00:00"):
    br = tmp_path / "docs" / "veilles" / "brouillons"
    br.mkdir(parents=True, exist_ok=True)
    (br / f"brouillon_{jid}_theme_2026-12-06.md").write_text(
        "# Brouillon pipeline B -- memoire a pression\nveille %s\n## 0. MATIERE\n"
        "[E1 0123abcd https://a.org] un fragment utile\n[E2 0123abce https://b.org] un autre\n"
        "## 1. PATTERNS\n- motif\n" % jid, encoding="utf-8")
    d = tmp_path / "docs" / "veilles" / "candidats" / ".dispositions"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{jid}.json").write_text(json.dumps({"job_id": jid, "statut": "ecartee_par_tri",
                                               "ancien_statut": "ingere_non_digere", "motif": motif,
                                               "ts": ts}), encoding="utf-8")
    return tmp_path


def _conn(*jids):
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE watch_jobs (id TEXT, theme TEXT, status TEXT, created_at TEXT, n_ingested INT)")
    for j in jids or (JID,):
        c.execute("INSERT INTO watch_jobs VALUES (?, 't', 'ecartee_par_tri', '2026-12-05', 4)", (j,))
    return c


def _juge(verdict, preuves):
    vus = []

    def j(prompt):
        vus.append(prompt)
        return json.dumps([{"verdict": verdict, "raison": "r", "preuves": preuves}])
    j.vus = vus
    return j


def _journal(tmp_path):
    p = tmp_path / "docs" / "veilles" / "candidats" / ".dispositions" / "calibration_tri.jsonl"
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


def _statut(c, jid=JID):
    return c.execute("SELECT status FROM watch_jobs WHERE id=?", (jid,)).fetchone()[0]


def test_faux_negatif_rouvre_la_veille(tmp_path):
    c = _conn()
    juge = _juge("APPORTE", ["E1"])
    r = W.calibrer_tri(c, racine=_racine(tmp_path), juge_fn=juge)
    assert r["faits"] == 1 and r["faux_negatifs"] == 1 and r["taux_faux_negatifs"] == 1.0, r
    assert _statut(c) == "ingere_non_digere"
    assert _journal(tmp_path)[0]["verdict"] == "FAUX_NEGATIF"
    # critique externe 06/12 (P1) : DEUX juges, a l'AVEUGLE du motif du tri
    assert len(juge.vus) == 2 and "[E1 0123abcd" in juge.vus[0] and "hors_sujet" not in juge.vus[0]


def test_ecart_confirme_reste_ecarte(tmp_path):
    c = _conn()
    r = W.calibrer_tri(c, racine=_racine(tmp_path), juge_fn=_juge("N_APPORTE_PAS", ["E2"]))
    assert (r["confirmes"], r["taux_faux_negatifs"]) == (1, 0.0) and _statut(c) == "ecartee_par_tri"
    assert r["statut_mesure"] == "PILOTE" and r["borne_sup_95"] > 0.5  # 0 sur 1 ne prouve pas un taux nul


def test_rejet_sans_preuve_illisible(tmp_path):
    """Symetrie : N_APPORTE_PAS doit aussi citer les fragments examines, sinon ILLISIBLE."""
    c = _conn()
    W.calibrer_tri(c, racine=_racine(tmp_path), juge_fn=_juge("N_APPORTE_PAS", []))
    assert _journal(tmp_path)[0]["verdict"] == "ILLISIBLE"


def test_desaccord_des_juges_ne_rouvre_pas(tmp_path):
    c = _conn()
    r = W.calibrer_tri(c, racine=_racine(tmp_path),
                       juges=[_juge("APPORTE", ["E1"]), _juge("N_APPORTE_PAS", ["E2"])])
    e = _journal(tmp_path)[0]
    assert e["verdict"] == "FAUX_NEGATIF_SUSPECTE" and len(e["juges"]) == 2, e
    assert _statut(c) == "ecartee_par_tri" and r["desaccords"] == 1


def test_echantillon_stratifie(tmp_path):
    """La strate (bande de score, triage) la moins representee au journal passe avant l'ordre d'anciennete."""
    _racine(tmp_path, "wj_aa00aa00aa", motif="score deterministe 12/100 = x, triage hors_sujet", ts="2026-12-01")
    _racine(tmp_path, "wj_bb00bb00bb", motif="score deterministe 15/100 = x, triage hors_sujet", ts="2026-12-02")
    _racine(tmp_path, "wj_cc00cc00cc", motif="score deterministe 55/100 = x, triage bruit", ts="2026-12-03")
    c = _conn("wj_aa00aa00aa", "wj_bb00bb00bb", "wj_cc00cc00cc")
    W.calibrer_tri(c, racine=tmp_path, juge_fn=_juge("N_APPORTE_PAS", ["E2"]))
    W.calibrer_tri(c, racine=tmp_path, juge_fn=_juge("N_APPORTE_PAS", ["E2"]))
    assert [e["job_id"] for e in _journal(tmp_path)] == ["wj_aa00aa00aa", "wj_cc00cc00cc"]
    assert _journal(tmp_path)[1]["strate"] == "40-59/bruit"


def test_apporte_sans_preuve_reelle_illisible(tmp_path):
    c = _conn()
    W.calibrer_tri(c, racine=_racine(tmp_path), juge_fn=_juge("APPORTE", ["E9"]))
    assert _journal(tmp_path)[0]["verdict"] == "ILLISIBLE" and _statut(c) == "ecartee_par_tri"


def test_juge_muet_ne_consomme_pas_l_echantillon(tmp_path):
    c = _conn()
    r = W.calibrer_tri(c, racine=_racine(tmp_path), juge_fn=lambda p: "")
    assert r["etat"] == "JUGE_MUET" and r["faits"] == 0 and _journal(tmp_path) == []


def test_deja_calibree_pas_rejugee_et_cible(tmp_path):
    c = _conn()
    _racine(tmp_path)
    W.calibrer_tri(c, racine=tmp_path, juge_fn=_juge("N_APPORTE_PAS", ["E2"]))
    r = W.calibrer_tri(c, racine=tmp_path, juge_fn=_juge("APPORTE", ["E1"]))
    assert r["faits"] == 0 and len(_journal(tmp_path)) == 1
    _racine(tmp_path, "wj_ff00ff00ff")
    r = W.calibrer_tri(_conn("wj_ff00ff00ff"), racine=tmp_path, juge_fn=_juge("APPORTE", ["E1"]), cible=1)
    assert r["etat"] == "ECHANTILLON_ATTEINT" and r["faits"] == 0


def test_calibration_n_est_pas_un_progres_du_lot(tmp_path):
    flag = tmp_path / "veille_rattrapage.wanted"
    flag.write_text(json.dumps({"depuis": "2026-03-01"}), encoding="utf-8")
    etapes = {"brouillons": lambda d, l: {"faits": 0}, "candidats": lambda d, l: {"faits": 0},
              "promotion": lambda d, l: {"faits": 0}, "calibration": lambda d, l: {"faits": 1}}
    r = WW._tick_rattrapage(flag=flag, marque=tmp_path / "m.last", admission_fn=lambda: {"admit": True},
                            etapes=etapes, restants_fn=lambda d: [])
    assert r["etat"] == "TERMINE" and r["calibration"] == {"faits": 1}, r
