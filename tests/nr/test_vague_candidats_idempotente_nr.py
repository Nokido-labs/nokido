"""NR 02/12 : vague_candidats repartait TOUJOURS de la plus ancienne veille et refaisait les candidats existants ; sous le
plafond de trusted_script (~60 s, ~12 s par candidat deterministe) le rattrapage des 57 veilles ne depassait jamais la
4e. Un brouillon dont un candidat existe deja, plus recent que lui, est ECARTE en le disant (CANDIDAT_DEJA_FAIT) ;
un brouillon regenere APRES son candidat est retraite."""
import os
import sqlite3
import time

try:
    from nokido_agent.app import forge_watch_agent as W
except ImportError:  # pragma: no cover
    from app import forge_watch_agent as W


def _base(tmp_path):
    br = tmp_path / "docs" / "veilles" / "brouillons"
    ca = tmp_path / "docs" / "veilles" / "candidats"
    br.mkdir(parents=True)
    ca.mkdir(parents=True)
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE watch_jobs (id TEXT, theme TEXT, status TEXT, created_at TEXT)")
    for i, jid in enumerate(("wj_a", "wj_b", "wj_c")):
        conn.execute("INSERT INTO watch_jobs VALUES (?, ?, 'ingere_non_digere', ?)", (jid, "theme " + jid, f"2026-11-2{i}"))
        (br / f"brouillon_{jid}_t_2026-12-02.md").write_text("chunks_lus=5\ncontenu", encoding="utf-8")
    return br, ca, conn


def test_candidat_deja_fait_est_ecarte_et_la_vague_avance(tmp_path):
    br, ca, conn = _base(tmp_path)
    ancien = time.time() - 100
    for jid in ("wj_a", "wj_b"):
        os.utime(br / f"brouillon_{jid}_t_2026-12-02.md", (ancien, ancien))
        # 05/12 soir : « deja fait » = analyse faite (__organe) ; un __deterministe seul attend son analyse
        # (critique P0, NR test_rattrapage_cycle_de_vie_nr)
        (ca / f"brouillon_{jid}_t_2026-12-02__organe.md").write_text("candidat", encoding="utf-8")
    appels = []
    r = W.vague_candidats(conn, racine=tmp_path, limite=1,
                          candidat_fn=lambda b, **k: appels.append(b.name) or {"statut": "CANDIDAT"})
    assert appels == ["brouillon_wj_c_t_2026-12-02.md"]
    assert [e["motif"] for e in r["ecartes"]] == ["CANDIDAT_DEJA_FAIT", "CANDIDAT_DEJA_FAIT"]


def _incomplet(appels):
    return lambda b, **k: appels.append(b.name) or {"statut": "INCOMPLET", "raison": "aucune confrontation au vivant"}


def test_incomplet_recent_ne_consomme_plus_la_limite(tmp_path):
    """NR 03/12 : INCOMPLET n'ecrivait aucun candidat -> refait a chaque lot, la limite consommee par les memes 4
    veilles theoriques, la vague bloquee. Un INCOMPLET recent est marque puis ECARTE en le disant."""
    br, ca, conn = _base(tmp_path)
    appels = []
    W.vague_candidats(conn, racine=tmp_path, limite=1, candidat_fn=_incomplet(appels))
    r = W.vague_candidats(conn, racine=tmp_path, limite=1, candidat_fn=_incomplet(appels))
    assert appels == ["brouillon_wj_a_t_2026-12-02.md", "brouillon_wj_b_t_2026-12-02.md"]
    assert {"job_id": "wj_a", "motif": "INCOMPLET_RECENT"} in r["ecartes"]
    assert not list(ca.glob("*.md")), "la marque INCOMPLET n'est jamais un candidat"


def test_incomplet_perime_ou_brouillon_regenere_est_retente(tmp_path):
    br, ca, conn = _base(tmp_path)
    appels = []
    W.vague_candidats(conn, racine=tmp_path, limite=1, candidat_fn=_incomplet(appels))
    marque = ca / ".incomplets" / "brouillon_wj_a_t_2026-12-02.json"
    assert marque.is_file()
    vieux = time.time() - W.INCOMPLET_TTL_S - 10
    os.utime(marque, (vieux, vieux))
    os.utime(br / "brouillon_wj_a_t_2026-12-02.md", (vieux - 10, vieux - 10))
    W.vague_candidats(conn, racine=tmp_path, limite=1, candidat_fn=_incomplet(appels))
    assert appels[-1] == "brouillon_wj_a_t_2026-12-02.md"


def test_brouillon_regenere_apres_son_candidat_est_retraite(tmp_path):
    br, ca, conn = _base(tmp_path)
    cand = ca / "brouillon_wj_a_t_2026-12-02__deterministe.md"
    cand.write_text("candidat", encoding="utf-8")
    vieux = time.time() - 100
    os.utime(cand, (vieux, vieux))
    appels = []
    W.vague_candidats(conn, racine=tmp_path, limite=1,
                      candidat_fn=lambda b, **k: appels.append(b.name) or {"statut": "CANDIDAT"})
    assert appels == ["brouillon_wj_a_t_2026-12-02.md"]
