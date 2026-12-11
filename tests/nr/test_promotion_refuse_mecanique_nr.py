"""NR 04/12 (décision owner « moelle des veilles », P0) : le tri mécanique ORGANISE, il ne promeut jamais seul.
Payé le 04/12 : 22 fiches promues par le rattrapage (33c43e96e) = extraits verbatim, bruit compris, une veille notée
97/100 promue sans analyse. Un candidat `modele: deterministe*` est refusé (REFUSE_MECANIQUE, tracé), et tout
candidat trié fiche_validee OU escalade_llm passe à la voie d'analyse (plus seulement >= 70)."""
import sqlite3

from nokido_agent.app import forge_watch_agent as W

ENTETE = ("---\nbrouillon: docs/veilles/brouillons/brouillon_wj_abcdef0123_x_2026-12-04.md\n"
          "brouillon_sha12: 000000000000\nmodele: deterministe_v1\nprovenance: ORGANE_VEILLE deterministe\n"
          "fiche: fiche_x_2026-12-04.md\njob_id: wj_abcdef0123\n---\n## PATTERNS\n- a\n")


def test_candidat_mecanique_jamais_promu(tmp_path):
    c = tmp_path / "brouillon_wj_abcdef0123_x__deterministe.md"
    c.write_text(ENTETE, encoding="utf-8")
    r = W.promouvoir_candidat(c, surface=W.SURFACE_ORGANE_VEILLE, racine=tmp_path, docs_dir=tmp_path / "docs")
    assert r["statut"] == "REFUSE_MECANIQUE", r
    assert not list((tmp_path / "docs").glob("fiche_*.md"))
    # 06/12 (NR test_journal_promotion_durable_nr) : le journal est CANONIQUE (docs/veilles), jamais la zone docs_dir
    assert "REFUSE_MECANIQUE" in (tmp_path / "docs" / "veilles" / W.JOURNAL_PROMOTIONS).read_text(encoding="utf-8")


def test_fiche_validee_passe_aussi_a_l_analyse(tmp_path):
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE watch_jobs (id TEXT, theme TEXT, status TEXT, created_at TEXT, n_ingested INTEGER)")
    conn.execute("INSERT INTO watch_jobs VALUES ('wj_abcdef0123','t','ingere_non_digere','2026-06-01',3)")
    rep = tmp_path / "docs" / "veilles" / "brouillons"
    rep.mkdir(parents=True)
    (rep / "brouillon_wj_abcdef0123_x_2026-12-04.md").write_text("# B\nchunks_lus=3\n", encoding="utf-8")
    vus = []
    W.vague_candidats(conn, racine=tmp_path,
                      candidat_fn=lambda br, racine=None, timeout=None: {"statut": "CANDIDAT", "triage": "fiche_validee",
                                                                         "score": {"total": 50}},
                      escalade_fn=lambda br, racine=None, timeout=None: vus.append(br.name) or {"statut": "CANDIDAT"})
    assert vus == ["brouillon_wj_abcdef0123_x_2026-12-04.md"], vus
