"""NR 01/12 : la vague 1 (brouillon -> candidat, LLM local) est un geste de l'ORGANE, sur le DERNIER brouillon.

Mesures : run_job bac a sable = PermissionError sur docs/veilles (le candidat s'ecrit en zone candidats) ; les
brouillons ont ete regeneres (extraits propres, provenance exacte) : l'ancien fichier du meme job ne doit plus servir.
Les sujets take-home / complexes vont en voie 2 (deleguee), jamais en voie 1. Aucun LLM reel ici (llm_fn injecte)."""
import os
import sqlite3
import time

from nokido_agent.app import forge_watch_agent as wa


def _base():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE watch_jobs (id TEXT PRIMARY KEY, theme TEXT, status TEXT, created_at TEXT)")
    for jid, th in (("wj_simple1", "TRIZ ARIZ ideal final result"), ("wj_th", "VLIW modulo scheduling superoptimization"),
                    ("wj_simple2", "Design by Contract Meyer")):
        c.execute("INSERT INTO watch_jobs VALUES (?,?,?,?)", (jid, th, "ingere_non_digere", "2026-12-01 " + jid))
    return c


def _brouillon(rep, jid, date, corps="chunks_lus=5"):
    p = rep / f"brouillon_{jid}_x_{date}.md"
    p.write_text(f"# Brouillon Pipeline B — x\n{corps}\n", encoding="utf-8")
    return p


def test_dernier_brouillon_et_exclusion_takehome(tmp_path):
    rep = tmp_path / "docs" / "veilles" / "brouillons"
    rep.mkdir(parents=True)
    vieux = _brouillon(rep, "wj_simple1", "2026-11-30")
    os.utime(vieux, (time.time() - 3600, time.time() - 3600))
    neuf = _brouillon(rep, "wj_simple1", "2026-12-01")
    _brouillon(rep, "wj_th", "2026-12-01")
    _brouillon(rep, "wj_simple2", "2026-12-01", corps="`chunks_lus=0`")
    vus = []

    def faux_candidat(br, **kw):
        vus.append(br.name)
        return {"statut": "INCOMPLET", "raison": "test"}

    det, esc = [], []

    def faux_det(br, **kw):
        det.append(br.name)
        return {"statut": "CANDIDAT", "candidat": "c_det", "triage": "a_ecarter"}

    def fausse_escalade(br, **kw):
        esc.append(br.name)
        return {"statut": "CANDIDAT", "candidat": "c_L"}

    r = wa.vague_candidats(_base(), racine=tmp_path, candidat_fn=faux_candidat, voie2_fn=faux_det,
                           escalade_fn=fausse_escalade)
    assert vus == [neuf.name]  # la voie 1 locale ne voit JAMAIS un sujet take-home
    ecartes = {e["job_id"]: e["motif"] for e in r["ecartes"]}
    # 07/12 owner « il faut que les veilles take home aboutissent » : l'executant de la voie 2 (AGY-GCP) est coupe
    # depuis le 05/12 -> 73/83 veilles ecartees sans fin. La voie 2 = candidat deterministe (sans LLM) puis analyse au
    # palier L QUEL QUE SOIT le tri (calibration 07/12 : 9 faux negatifs / 9 lisibles).
    assert "wj_th" not in ecartes
    assert any(x.startswith("brouillon_wj_th_") for x in det) and any(x.startswith("brouillon_wj_th_") for x in esc)
    th = [x for x in r["resultats"] if x["job_id"] == "wj_th"][0]
    assert th["voie"] == 2 and th["escalade"]["statut"] == "CANDIDAT"
    assert ecartes["wj_simple2"] == "BROUILLON_VIDE"


def test_limite(tmp_path):
    rep = tmp_path / "docs" / "veilles" / "brouillons"
    rep.mkdir(parents=True)
    for j in ("wj_simple1", "wj_simple2"):
        _brouillon(rep, j, "2026-12-01")
    r = wa.vague_candidats(_base(), racine=tmp_path, limite=1, candidat_fn=lambda br, **kw: {"statut": "INCOMPLET"})
    assert len(r["resultats"]) == 1
