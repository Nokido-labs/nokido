"""NR 04/12 (décision owner « tri déterministe puis LLM ») : candidat_deterministe trie `escalade_llm` au-delà de
_DET_SEUIL_ESCALADE, mais RIEN n'exécutait cette escalade (aucun consommateur du triage) et vague_candidats perdait
triage et score. Un candidat trié escalade_llm passe à la voie LLM bornée (escalade_fn) ; les autres jamais."""
import sqlite3

from nokido_agent.app import forge_watch_agent as W


def _banc(tmp_path):
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE watch_jobs (id TEXT, theme TEXT, status TEXT, created_at TEXT)")
    rep = tmp_path / "docs" / "veilles" / "brouillons"
    rep.mkdir(parents=True)
    for i, jid in enumerate(("wj_aaaaaaaa01", "wj_bbbbbbbb02")):
        conn.execute("INSERT INTO watch_jobs VALUES (?,?,?,?)", (jid, "theme neutre", "ingere_non_digere", "2026-12-0%d" % (i + 1)))
        (rep / f"brouillon_{jid}_x.md").write_text(f"# Brouillon {jid}\nchunks_lus=4\n", encoding="utf-8")
    return conn


def test_seul_le_triage_escalade_monte_au_llm(tmp_path):
    conn = _banc(tmp_path)
    # 04/12 P0 moelle (decision owner) : fiche_validee monte aussi a l'analyse (test_promotion_refuse_mecanique_nr) ;
    # seul ce qui est trie a ecarter reste hors analyse.
    triages = {"wj_aaaaaaaa01": "escalade_llm", "wj_bbbbbbbb02": "archive_basse_priorite"}
    escalades = []

    def det(br, racine=None, timeout=None):
        jid = br.name.split("_")[1] + "_" + br.name.split("_")[2]
        return {"statut": "CANDIDAT", "triage": triages[jid], "score": {"total": 80 if "aaaa" in jid else 20},
                "candidat": str(br) + ".cand"}

    def esc(br, racine=None, timeout=None):
        escalades.append(br.name)
        return {"statut": "CANDIDAT", "candidat": str(br) + ".llm"}

    r = W.vague_candidats(conn, racine=tmp_path, candidat_fn=det, escalade_fn=esc)
    assert escalades == ["brouillon_wj_aaaaaaaa01_x.md"], escalades
    par = {x["job_id"]: x for x in r["resultats"]}
    assert par["wj_aaaaaaaa01"]["triage"] == "escalade_llm" and par["wj_aaaaaaaa01"]["score"] == 80
    assert par["wj_aaaaaaaa01"]["escalade"]["statut"] == "CANDIDAT"
    assert "escalade" not in par["wj_bbbbbbbb02"]


def test_escalade_en_echec_est_dite_jamais_tue(tmp_path):
    conn = _banc(tmp_path)

    def det(br, racine=None, timeout=None):
        return {"statut": "CANDIDAT", "triage": "escalade_llm", "score": {"total": 90}}

    def esc(br, racine=None, timeout=None):
        raise RuntimeError("quota")

    r = W.vague_candidats(conn, racine=tmp_path, candidat_fn=det, escalade_fn=esc, limite=1)
    assert r["resultats"][0]["escalade"]["statut"] == "INCOMPLET"
    assert "quota" in r["resultats"][0]["escalade"]["raison"]
