"""NR 06/12 (rattrapage lot 1, job_0d8545a5164a) : la vague redigeait des candidats sur des brouillons ANTERIEURS a la
lecture integrale (0e3dd473e : 120 fragments, aucune ligne `chunks_disponibles=`), pendant que les brouillons
regeneres du lot etaient d'autres veilles. Un brouillon perime est regenere par l'organe AVANT sa redaction ; un
echec de regeneration est DIT et la redaction se fait sur l'ancien, jamais en silence."""
import sqlite3

from nokido_agent.app import forge_watch_agent as W


def _base(tmp_path, entete):
    rep = tmp_path / "docs" / "veilles" / "brouillons"
    rep.mkdir(parents=True)
    br = rep / "brouillon_wj_0000000002_theme_2026-12-01.md"
    br.write_text("# brouillon\n%s\nmatiere\n" % entete, encoding="utf-8")
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE watch_jobs (id TEXT, theme TEXT, status TEXT, created_at TEXT)")
    conn.execute("INSERT INTO watch_jobs VALUES ('wj_0000000002','theme neutre','ingere_non_digere','2026-12-01')")
    return rep, br, conn


def _det(vus):
    def det(br, racine=None, timeout=300):
        vus.append(br.name)
        return {"statut": "CANDIDAT", "triage": "archive_basse_priorite", "candidat": "c.md"}
    return det


def test_un_brouillon_perime_est_regenere_avant_redaction(tmp_path):
    rep, br, conn = _base(tmp_path, "`chunks_lus=120`")
    neuf = rep / "brouillon_wj_0000000002_theme_2026-12-06.md"
    regen = []

    def regenerer(conn_, ids):
        regen.append(list(ids))
        neuf.write_text("# brouillon\n`chunks_lus=911` · `chunks_disponibles=911 (0 NON lus)`\n", encoding="utf-8")
        return {"regeneres": [{"job_id": ids[0], "draft_path": str(neuf)}], "echecs": []}

    vus = []
    r = W.vague_candidats(conn, racine=tmp_path, candidat_fn=_det(vus), regenerer_fn=regenerer)
    assert regen == [["wj_0000000002"]]
    assert vus == [neuf.name]
    assert r["resultats"][0]["brouillon"] == neuf.name


def test_un_brouillon_a_jour_n_est_pas_regenere(tmp_path):
    _, br, conn = _base(tmp_path, "`chunks_lus=50` · `chunks_disponibles=50 (0 NON lus)`")
    regen = []
    vus = []
    W.vague_candidats(conn, racine=tmp_path, candidat_fn=_det(vus),
                      regenerer_fn=lambda c, ids: regen.append(ids) or {})
    assert regen == [] and vus == [br.name]


def test_un_echec_de_regeneration_est_dit(tmp_path):
    _, br, conn = _base(tmp_path, "`chunks_lus=120`")

    def casse(conn_, ids):
        raise RuntimeError("plan non selectif")

    vus = []
    r = W.vague_candidats(conn, racine=tmp_path, candidat_fn=_det(vus), regenerer_fn=casse)
    assert vus == [br.name]
    assert "plan non selectif" in str(r["resultats"][0].get("brouillon_perime"))
