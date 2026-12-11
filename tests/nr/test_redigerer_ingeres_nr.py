"""NR 01/12 : regenerer les brouillons des veilles ingere_non_digere est un geste de l'ORGANE.

Mesure : un run_job (compte bac a sable) qui rejouait _step_digest -> PermissionError sur docs/veilles/brouillons
(41/41) ; seul le compte de l'organe ecrit dans le depot. L'organe porte donc la fonction + un point d'entree, et
la garde RAG : EXPLAIN de la lecture ciblee AVANT tout ; SCAN rag_chunks sans index = REFUS, rien n'est lu."""
import sqlite3

from nokido_agent.app import forge_watch_agent as wa


def _base(index=True):
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, text TEXT, source TEXT, domain TEXT, role_hint TEXT)")
    if index:  # index REELS de %NOKIDO_DATA%\embeddings.db (job_400678f6764c) ; un composite (domain, role_hint) est inutile sous +domain
        c.execute("CREATE INDEX idx_rag_chunks_role_hint ON rag_chunks(role_hint)")
        c.execute("CREATE INDEX idx_rag_source ON rag_chunks(source)")
    c.execute("CREATE TABLE watch_jobs (id TEXT PRIMARY KEY, theme TEXT, status TEXT, step TEXT, n_ingested INT, "
              "n_stored INT, created_at TEXT, updated_at TEXT)")
    for j, th in (("wj_a", "theme alpha retiming"), ("wj_b", "theme beta egraph"), ("wj_c", "theme gamma")):
        st = "ingere_non_digere" if j != "wj_c" else "completed"
        c.execute("INSERT INTO watch_jobs VALUES (?,?,?,?,?,?,?,?)", (j, th, st, "done", 1, 1, "2026-12-01", ""))
        c.execute("INSERT INTO rag_chunks VALUES (?,?,?,?,?)",
                  ("c_" + j, "Retiming moves registers across combinational logic to shorten the clock period of "
                   "the circuit while preserving behaviour.", "https://ex/" + j, "watch_veille", "veille:" + th[:30]))
    return c


def test_regenere_seulement_les_ingere_non_digere(tmp_path):
    r = wa.redigerer_ingeres(_base(), docs_dir=tmp_path)
    assert r["refus"] is None
    assert sorted(x["job_id"] for x in r["regeneres"]) == ["wj_a", "wj_b"]
    assert len(list((tmp_path / "brouillons").glob("brouillon_wj_*.md"))) == 2


def test_ids_explicites_regeneres_quel_que_soit_le_statut(tmp_path):
    # 06/12 (rejeu LEGACY lot 1, job_65c7ed646700) : veilles SOLDEES aux brouillons sans E<n> -> regeneres par l'organe
    r = wa.redigerer_ingeres(_base(), docs_dir=tmp_path, ids=["wj_c", "wj_inconnue"])
    assert [x["job_id"] for x in r["regeneres"]] == ["wj_c"], r
    assert r["inconnus"] == ["wj_inconnue"]


def test_scan_sans_index_refuse_sans_rien_lire(tmp_path):
    r = wa.redigerer_ingeres(_base(index=False), docs_dir=tmp_path)
    assert r["refus"] and "SCAN" in r["refus"]
    assert r["regeneres"] == []
    assert not (tmp_path / "brouillons").exists()


def test_sans_connexion_passe_par_get_conn(tmp_path, monkeypatch):
    """Le point d'entree appelle redigerer_ingeres() SANS connexion : elle doit venir de _get_conn (01/12 : un nom
    non defini passait les tests qui fournissaient leur propre connexion)."""
    base = _base()
    monkeypatch.setattr(wa, "_get_conn", lambda: base)
    r = wa.redigerer_ingeres(docs_dir=tmp_path)
    assert r["refus"] is None and len(r["regeneres"]) == 2


def test_limite_respectee(tmp_path):
    r = wa.redigerer_ingeres(_base(), docs_dir=tmp_path, limite=1)
    assert len(r["regeneres"]) == 1
