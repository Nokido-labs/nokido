"""NR 27/11 -- une veille soldee (completed_partial ou tout verdict terminal) relache son claim Docker,
et aucun NR n'ecrit le vrai sandbox/docker.claims.json.

Mesure du 27/11 : `sandbox/docker.claims.json` portait ["wj_712ffe464d", "wj_a", "wj_b"] :
  - wj_712ffe464d avait watch_jobs.status = 'completed_partial', step = 'done' ;
  - wj_a / wj_b correspondaient aux identifiants utilises par des NR non isoles sur docker.claims.json.
"""
from __future__ import annotations

import builtins
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import nokido_agent.app.forge_chain_executor as CE  # noqa: E402
import nokido_agent.app.forge_watch_agent as W  # noqa: E402
import nokido_agent.tools.forge_docker_keeper as K  # noqa: E402
from nokido_agent.app.forge_chain_executor import ChainExecutor  # noqa: E402


def _setup_keeper(monkeypatch, tmp_path):
    monkeypatch.setattr(K, "WANT_FLAG", tmp_path / "docker.wanted")
    monkeypatch.setattr(K, "_release_at_path", lambda: tmp_path / "docker.release_at")
    arrets = []
    monkeypatch.setattr(K, "_release_docker", lambda: arrets.append(1) or {"engine_verdict": "ARRETE"})
    monkeypatch.setattr(K, "_audit", lambda *a, **k: None)
    monkeypatch.setattr(K, "relever_keeper_si_mort", lambda *a, **k: "vivant")
    monkeypatch.setattr(K, "palier_courant", lambda: "CALME")
    monkeypatch.setattr(K, "intentions_docker_en_attente", lambda *a, **k: 0)
    return arrets


def _creer_base_chaine(
    tmp_path,
    chain_id: str,
    etapes: list[tuple[str, str]],
    *,
    job_status: str = "en_cours",
    job_step: str = "store",
    n_stored: int = 0,
    n_ingested: int = 0,
):
    base = tmp_path / "chain.db"
    ex = ChainExecutor(base)
    ex.docs_veilles_dir = tmp_path / "docs_veilles"
    c = sqlite3.connect(base)
    c.executescript(W.DDL_WATCH)
    c.execute(
        "INSERT INTO watch_jobs (id, theme, status, step, n_stored, n_ingested, created_at, updated_at) "
        "VALUES (?, 'theme test', ?, ?, ?, ?, '2026-11-26T23:34:33+00:00', '2026-11-26T23:53:50+00:00')",
        (chain_id, job_status, job_step, n_stored, n_ingested),
    )
    for i, (nom, st) in enumerate(etapes):
        c.execute(
            "INSERT INTO agent_chain_nodes (id, chain_id, step_index, step_name, agent_role, status) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (f"n_{chain_id}_{i}", chain_id, i, nom, f"{nom.title()}Agent", st),
        )
    c.commit()
    c.close()
    return ex, base


def test_aucun_nr_n_ecrit_le_vrai_docker_claims(monkeypatch):
    import importlib

    vrai_claims = ROOT / "sandbox" / "docker.claims.json"
    vrai_wanted = ROOT / "sandbox" / "docker.wanted"

    for nom in ("nokido_agent.tools.forge_docker_keeper", "tools.forge_docker_keeper", "forge_docker_keeper"):
        mod = importlib.import_module(nom)
        assert mod.WANT_FLAG.resolve() != vrai_wanted.resolve(), (
            f"{nom}.WANT_FLAG pointe encore vers le vrai sandbox/docker.wanted sous pytest"
        )
        assert mod._claims_path().resolve() != vrai_claims.resolve(), (
            f"{nom}._claims_path() pointe encore vers le vrai sandbox/docker.claims.json sous pytest"
        )

    for nom in ("nokido_agent.app.forge_chain_executor", "app.forge_chain_executor", "forge_chain_executor"):
        mod = importlib.import_module(nom)
        assert mod._FICHIER_CLAIMS_DOCKER.resolve() != vrai_claims.resolve(), (
            f"{nom}._FICHIER_CLAIMS_DOCKER pointe encore vers le vrai sandbox/docker.claims.json sous pytest"
        )

    avant_claims = vrai_claims.read_bytes() if vrai_claims.exists() else None
    avant_wanted = vrai_wanted.read_bytes() if vrai_wanted.exists() else None
    monkeypatch.setattr(K, "relever_keeper_si_mort", lambda *a, **k: "vivant")
    monkeypatch.setattr(K, "_audit", lambda *a, **k: None)
    monkeypatch.setattr(K, "_release_docker", lambda: {"engine_verdict": "ARRETE"})
    monkeypatch.setattr(K, "palier_courant", lambda: "CALME")
    monkeypatch.setattr(K, "intentions_docker_en_attente", lambda *a, **k: 0)

    K.claim_docker("wj_probe_isolation")
    assert "wj_probe_isolation" in K._lire_claims()
    K.release_claim("wj_probe_isolation", immediat=True)
    assert "wj_probe_isolation" not in K._lire_claims()

    apres_claims = vrai_claims.read_bytes() if vrai_claims.exists() else None
    apres_wanted = vrai_wanted.read_bytes() if vrai_wanted.exists() else None
    assert apres_claims == avant_claims
    assert apres_wanted == avant_wanted


@pytest.mark.parametrize(
    "cas",
    [
        {
            "cid": "wj_712ffe464d",
            "attendu": "completed_partial",
            "etapes": [("crawl", "completed"), ("ingest", "completed"), ("store", "degraded"), ("digest", "completed")],
            "job_status": "en_cours",
            "n_stored": 0,
            "n_ingested": 215,
            "degrade": None,
        },
        {
            "cid": "wj_term_ok",
            "attendu": "completed",
            "etapes": [("search", "completed"), ("ingest", "completed"), ("store", "completed")],
            "job_status": "en_cours",
            "n_stored": 2,
            "n_ingested": 10,
            "degrade": None,
        },
        {
            "cid": "wj_term_empty",
            "attendu": "completed_empty",
            "etapes": [("search", "completed"), ("store", "completed")],
            "job_status": "en_cours",
            "n_stored": 0,
            "n_ingested": 0,
            "degrade": None,
        },
        {
            "cid": "wj_term_dedup",
            "attendu": "completed_dedup",
            "etapes": [("search", "completed"), ("store", "completed")],
            "job_status": "completed_dedup",
            "n_stored": 0,
            "n_ingested": 0,
            "degrade": None,
        },
        {
            "cid": "wj_term_non_dig",
            "attendu": "ingere_non_digere",
            "etapes": [("crawl", "completed"), ("ingest", "completed"), ("store", "completed"), ("digest", "completed")],
            "job_status": "en_cours",
            "n_stored": 2,
            "n_ingested": 10,
            "degrade": None,
        },
        {
            "cid": "wj_term_failed",
            "attendu": "failed",
            "etapes": [("search", "failed"), ("store", "skipped")],
            "job_status": "en_cours",
            "n_stored": 0,
            "n_ingested": 0,
            "degrade": None,
        },
        {
            "cid": "wj_term_bloque",
            "attendu": "bloque_par_dependance",
            "etapes": [("search", "degraded"), ("store", "skipped")],
            "job_status": "en_cours",
            "n_stored": 0,
            "n_ingested": 0,
            "degrade": "SearXNG muet",
        },
    ],
    ids=lambda c: c["attendu"],
)
def test_verdict_terminal_relache_le_claim(tmp_path, monkeypatch, cas):
    _setup_keeper(monkeypatch, tmp_path)
    cid = cas["cid"]
    ex, base = _creer_base_chaine(
        tmp_path,
        cid,
        cas["etapes"],
        job_status=cas["job_status"],
        n_stored=cas["n_stored"],
        n_ingested=cas["n_ingested"],
    )
    if cas["degrade"]:
        ex._degradations = {cid: cas["degrade"]}

    K.claim_docker(cid)
    assert cid in K._lire_claims() and K.WANT_FLAG.exists()

    verdict = ex._clore_job_si_chaine_terminee(cid)
    assert verdict == cas["attendu"]

    c = sqlite3.connect(base)
    step, status = c.execute("SELECT step, status FROM watch_jobs WHERE id=?", (cid,)).fetchone()
    c.close()
    assert step == "done" and status == cas["attendu"]
    assert cid not in K._lire_claims()
    assert not K.WANT_FLAG.exists()


def test_cloture_completed_partial_relache_meme_si_stdout_casse(tmp_path, monkeypatch):
    _setup_keeper(monkeypatch, tmp_path)
    cid = "wj_stdout_ko"
    ex, base = _creer_base_chaine(
        tmp_path,
        cid,
        [("crawl", "completed"), ("ingest", "completed"), ("store", "degraded"), ("digest", "completed")],
        job_status="en_cours",
        n_stored=0,
        n_ingested=215,
    )
    K.claim_docker(cid)
    assert cid in K._lire_claims() and K.WANT_FLAG.exists()

    monkeypatch.setattr(
        builtins,
        "print",
        lambda *a, **k: (_ for _ in ()).throw(BrokenPipeError("broken pipe")),
    )

    verdict = ex._clore_job_si_chaine_terminee(cid)
    assert verdict == "completed_partial"
    assert cid not in K._lire_claims()
    assert not K.WANT_FLAG.exists()

    c = sqlite3.connect(base)
    st_rel, rel_at = c.execute(
        "SELECT status, released_at FROM docker_releases WHERE chain_id=?", (cid,)
    ).fetchone()
    c.close()
    assert st_rel == "released" and rel_at is not None


def test_relache_docker_persistee_et_rejouee_apres_mort_processus(tmp_path, monkeypatch):
    _setup_keeper(monkeypatch, tmp_path)
    cid = "wj_crash_relache"
    ex, base = _creer_base_chaine(
        tmp_path,
        cid,
        [("crawl", "completed"), ("ingest", "completed"), ("store", "degraded"), ("digest", "completed")],
        job_status="en_cours",
        n_stored=0,
        n_ingested=215,
    )
    K.claim_docker(cid)
    assert cid in K._lire_claims() and K.WANT_FLAG.exists()

    with monkeypatch.context() as mp:
        mp.setattr(
            W,
            "_relacher_docker",
            lambda _cid: (_ for _ in ()).throw(RuntimeError("mort processus avant relache")),
        )
        verdict = ex._clore_job_si_chaine_terminee(cid)

    assert verdict == "completed_partial"
    assert cid not in getattr(ex, "_relaches", set())
    assert cid in K._lire_claims()

    c = sqlite3.connect(base)
    step, status = c.execute("SELECT step, status FROM watch_jobs WHERE id=?", (cid,)).fetchone()
    rel_status, req_at, rel_at = c.execute(
        "SELECT status, requested_at, released_at FROM docker_releases WHERE chain_id=?",
        (cid,),
    ).fetchone()
    c.close()
    assert step == "done" and status == "completed_partial"
    assert rel_status == "pending" and req_at is not None and rel_at is None

    ex2 = ChainExecutor(base)
    rejoues = ex2._rejouer_relaches_docker_en_attente()
    assert rejoues == [cid]
    assert cid not in K._lire_claims()
    assert not K.WANT_FLAG.exists()

    c = sqlite3.connect(base)
    rel_status2, rel_at2 = c.execute(
        "SELECT status, released_at FROM docker_releases WHERE chain_id=?",
        (cid,),
    ).fetchone()
    c.close()
    assert rel_status2 == "released" and rel_at2 is not None


def test_relacher_claims_veilles_soldees_purge_outbox_pending(tmp_path, monkeypatch):
    _setup_keeper(monkeypatch, tmp_path)
    base = tmp_path / "chain.db"
    ChainExecutor(base)
    conn = sqlite3.connect(base)
    conn.executescript(W.DDL_WATCH)
    conn.execute(
        "INSERT INTO docker_releases (chain_id, status, requested_at) "
        "VALUES ('wj_outbox_pending', 'pending', '2026-11-26T23:53:50+00:00')"
    )
    conn.commit()

    K.claim_docker("wj_outbox_pending")
    assert "wj_outbox_pending" in K._lire_claims()

    relaches = W.relacher_claims_veilles_soldees(conn=conn)
    conn.close()

    assert relaches == ["wj_outbox_pending"]
    assert "wj_outbox_pending" not in K._lire_claims()
    assert not K.WANT_FLAG.exists()


def test_relacher_claims_veilles_soldees_purge_completed_partial_et_orphelins(tmp_path, monkeypatch):
    _setup_keeper(monkeypatch, tmp_path)
    base = tmp_path / "chain.db"
    ChainExecutor(base)
    conn = sqlite3.connect(base)
    conn.executescript(W.DDL_WATCH)
    conn.execute(
        "INSERT INTO watch_jobs (id, theme, status, step, n_stored, n_ingested, created_at, updated_at) "
        "VALUES ('wj_partiel', 't1', 'completed_partial', 'done', 0, 215, '2026-11-26', '2026-11-26')"
    )
    for i, (nom, st) in enumerate([("crawl", "completed"), ("ingest", "completed"), ("store", "degraded"), ("digest", "completed")]):
        conn.execute(
            "INSERT INTO agent_chain_nodes (id, chain_id, step_index, step_name, agent_role, status) "
            "VALUES (?, 'wj_partiel', ?, ?, 'Role', ?)",
            (f"np_{i}", i, nom, st),
        )
    conn.execute(
        "INSERT INTO watch_jobs (id, theme, status, step, n_stored, n_ingested, created_at, updated_at) "
        "VALUES ('wj_active', 't2', 'running', 'crawl', 0, 0, '2026-11-26', '2026-11-26')"
    )
    conn.execute(
        "INSERT INTO agent_chain_nodes (id, chain_id, step_index, step_name, agent_role, status) "
        "VALUES ('na_0', 'wj_active', 0, 'crawl', 'CrawlAgent', 'pending')"
    )
    conn.commit()

    for owner in ("wj_partiel", "wj_active", "wj_fantome", "searxng_ponctuel"):
        K.claim_docker(owner)

    relaches = W.relacher_claims_veilles_soldees(conn=conn)
    conn.close()

    assert set(relaches) == {"wj_partiel", "wj_fantome"}
    assert set(K._lire_claims()) == {"wj_active", "searxng_ponctuel"}
    assert K.WANT_FLAG.exists()


def test_relacher_claims_veilles_soldees_fail_closed_si_base_illisible(tmp_path, monkeypatch):
    _setup_keeper(monkeypatch, tmp_path)
    K.claim_docker("wj_solde")
    conn = sqlite3.connect(":memory:")
    relaches = W.relacher_claims_veilles_soldees(conn=conn)
    conn.close()
    assert relaches == []
    assert K._lire_claims() == ["wj_solde"]


def test_reveiller_si_travail_en_attente_purge_claim_solde_et_garde_contrat(tmp_path, monkeypatch):
    _setup_keeper(monkeypatch, tmp_path)
    base = tmp_path / "chain.db"
    ChainExecutor(base)
    conn = sqlite3.connect(base)
    conn.executescript(W.DDL_WATCH)
    conn.execute(
        "INSERT INTO watch_jobs (id, theme, status, step, n_stored, n_ingested, created_at, updated_at) "
        "VALUES ('wj_solde', 't1', 'completed_partial', 'done', 0, 215, '2026-11-26', '2026-11-26')"
    )
    conn.execute(
        "INSERT INTO agent_chain_nodes (id, chain_id, step_index, step_name, agent_role, status) "
        "VALUES ('ns_0', 'wj_solde', 0, 'store', 'StoreAgent', 'degraded')"
    )
    conn.execute(
        "INSERT INTO agent_chain_nodes (id, chain_id, step_index, step_name, agent_role, status) "
        "VALUES ('nw_0', 'wj_attente', 0, 'keywords', 'KeywordAgent', 'pending')"
    )
    conn.commit()

    K.claim_docker("wj_solde")
    r = W.reveiller_si_travail_en_attente(conn=conn, reveil=lambda: "DEMANDE", reclamer=lambda c: None)
    conn.close()

    assert "wj_solde" not in K._lire_claims()
    assert r == {"etat": "DEMANDE", "chaines_en_attente": 1}
