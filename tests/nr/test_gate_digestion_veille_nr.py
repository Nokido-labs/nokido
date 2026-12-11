# -*- coding: utf-8 -*-
"""NR — Gate de digestion des veilles : 8e noeud digest, verdict, dette executeurs, gate SSoT.

Consigne : consigne:gate_digestion_veille_20261123.md@408cbfa075bb
Tranche egalement le rouge alpha `test_veille_cloture_store_nr::test_le_job_se_clot_quand_store_est_sa_derniere_etape`.

100 % hermetique (tmp_path / sqlite :memory:, 0 reseau, 0 ecriture dans %NOKIDO_DATA%\embeddings.db) :
  1. `create_job` cree un 8e noeud `digest` (`DigestAgent`) apres `store`, chaines URL comprises ;
  2. `_llm_digest_souverain` passe en local d'abord (intention Ollama + loopback), jamais en cloud non filtre ;
  3. `_step_digest` produit un brouillon Pipeline B sous `docs/veilles/brouillons/` (NOKIDO_EXISTING = A VERIFIER)
     en lecture ciblee, et laisse le verdict `ingere_non_digere` ;
  4. `verdict_chaine` :
       - chaine avec `digest` (ou `fiche_valide` explicite) + ingest > 0 sans fiche -> `ingere_non_digere` ;
       - fiche Pipeline B validee citant `wj_*` -> `completed` ;
       - chaine historique sans `digest` ni `fiche_valide` ou `store` est la derniere etape -> `completed_empty`
         (tranche `test_veille_cloture_store_nr`), et `store=degraded` + `n_ingested>0` -> `completed_partial`
         (y compris via `ChainExecutor._clore_job_si_chaine_terminee`) ;
  5. Dette `ingere_non_digere` visible en UNE ligne dans le contexte de demarrage de TOUTES les surfaces :
     hook Claude Code, `introspect`, ET contexte servi aux executeurs (`forge_task_executor._alleger_contexte_tache`),
     uniquement quand dette > 0 (absente si 0), en lecture seule sans ouvrir d'ecrivain sur V: ;
  6. Gate SSoT (`forge_ssot.point` / `verifier_citation_veille`) : signale toute veille `ingere_non_digere`.
"""
from __future__ import annotations

import sqlite3
import subprocess
import sys
import types
import urllib.error
import urllib.request
from pathlib import Path

import pytest

pytestmark = pytest.mark.timeout(120)

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_chain_executor as CE  # noqa: E402
from nokido_agent.app import forge_introspect as INTRO  # noqa: E402
from nokido_agent.app import forge_ssot as SSOT  # noqa: E402
from nokido_agent.app import forge_watch_agent as W  # noqa: E402
from nokido_agent.tools import claude_session_start as CSS  # noqa: E402
from nokido_agent.tools import forge_task_executor as FTE  # noqa: E402


def _init_db(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.executescript(W.DDL_WATCH)
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS agent_chain_context (
            chain_id TEXT PRIMARY KEY,
            global_vars TEXT,
            updated_at TEXT
        );
        CREATE TABLE IF NOT EXISTS agent_chain_nodes (
            id TEXT PRIMARY KEY,
            chain_id TEXT NOT NULL,
            step_index INTEGER NOT NULL,
            step_name TEXT NOT NULL,
            agent_role TEXT,
            llm_preferred TEXT,
            output_key TEXT,
            status TEXT DEFAULT 'pending',
            result_json TEXT,
            retry_count INTEGER DEFAULT 0,
            max_retries INTEGER DEFAULT 3,
            error TEXT,
            created_at TEXT,
            started_at TEXT,
            done_at TEXT,
            runner_pid INTEGER,
            runner_cree TEXT
        );
        CREATE TABLE IF NOT EXISTS rag_chunks (
            id TEXT PRIMARY KEY,
            source TEXT,
            text TEXT,
            domain TEXT,
            role_hint TEXT
        );
        """
    )
    conn.commit()
    return conn


def _fiche_valide(job_id: str) -> str:
    return (
        f"# Fiche de sortie — Digestion test (2026-11-26)\n\n"
        f"Source : `{job_id}`.\n\n"
        f"## 1. PATTERNS\n\n- Pattern verifie (`{job_id}`).\n\n"
        f"## 2. NOKIDO_EXISTING\n\n- `app/forge_watch_agent.py:291` (`verdict_chaine`, VIVANT).\n\n"
        f"## 3. EVIDENCE\n\n| Element | Niveau |\n|---|---|\n| `verdict_chaine` | **VERIFIED** |\n\n"
        f"## 4. GAPS\n\n- Aucun.\n\n"
        f"## 5. MINIMAL_EXPERIMENT\n\n- Fixture SQLite locale.\n\n"
        f"## 6. NR\n\n- `test_gate_digestion_veille_nr`.\n\n"
        f"## 7. DECISION\n\n- ADOPTER l'existant.\n"
    )


def _git(d: Path, *args: str):
    return subprocess.run(
        ["git", "-c", "safe.directory=*", "-C", str(d), *args],
        capture_output=True,
        text=True,
        errors="replace",
    )


def _depot_executeur(tmp_path: Path) -> Path:
    d = tmp_path / "wt_exec"
    d.mkdir(parents=True, exist_ok=True)
    _git(d, "init", "-q")
    _git(d, "config", "user.email", "t@t")
    _git(d, "config", "user.name", "t")
    for nom in ("GEMINI.md", "AGENTS.md", "CLAUDE.md"):
        (d / nom).write_text("contexte long\n" * 400, encoding="utf-8")
    _git(d, "add", "GEMINI.md", "AGENTS.md", "CLAUDE.md")
    _git(d, "commit", "-q", "-m", "init")
    return d


# ── 1. Noeud digest + voie souveraine locale d'abord ─────────────────────────

def test_create_job_ajoute_huitieme_noeud_digest_y_compris_urls(tmp_path, monkeypatch):
    db = tmp_path / "watch.db"
    _init_db(db).close()

    import nokido_agent.app.forge_db_path as fdp

    def _fake_write_retry(fn):
        c = sqlite3.connect(str(db), isolation_level=None)
        try:
            return fn(c)
        finally:
            c.close()

    monkeypatch.setattr(fdp, "write_retry", _fake_write_retry)
    monkeypatch.setattr(W, "_reveiller_consommateur", lambda: "TEST")

    cid_std = W.create_job("Execution durable", agent="CLAUDE")
    cid_url = W.create_job("Spec URL", agent="ANTIGRAVITY", urls=["https://example.org/doc"])

    c = sqlite3.connect(str(db))
    std = [r[0] for r in c.execute(
        "SELECT step_name FROM agent_chain_nodes WHERE chain_id=? ORDER BY step_index", (cid_std,)
    ).fetchall()]
    url = [r[0] for r in c.execute(
        "SELECT step_name FROM agent_chain_nodes WHERE chain_id=? ORDER BY step_index", (cid_url,)
    ).fetchall()]
    c.close()

    assert std == ["keywords", "verify_kw", "search", "refine", "crawl", "ingest", "store", "digest"]
    assert url == ["crawl", "ingest", "store", "digest"]


def test_llm_digest_souverain_local_dabord_et_jamais_cloud_non_filtre(monkeypatch):
    """Voie souveraine : intention Ollama + appel loopback d'abord ; jamais d'envoi cloud non filtre."""
    from nokido_agent.app import forge_resource_manager as rm

    appels = []
    monkeypatch.setattr(
        rm,
        "declare_ollama_intent",
        lambda model, caller, reason, **kw: appels.append(("intent", model, caller, reason)) or {},
    )

    class _FakeResp:
        def __init__(self, body: bytes):
            self._body = body

        def read(self):
            return self._body

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def _fake_urlopen(req, timeout=None):
        url = getattr(req, "full_url", str(req))
        appels.append(("http", url))
        return _FakeResp(b'{"response": "- Motif local souverain 1"}')

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    out = W._llm_digest_souverain("Resume cette veille", timeout=5)
    assert "Motif local souverain 1" in out
    assert appels[0][0] == "intent" and appels[0][2] == "WATCH_AGENT"
    assert any(a[0] == "http" and "127.0.0.1:11434" in a[1] for a in appels[1:])

    # Si Ollama est indisponible et aucun fallback cloud autorise -> "" (repli extractif, 0 cloud)
    def _ko(req, timeout=None):
        raise urllib.error.URLError("ollama arrete")

    monkeypatch.setattr(urllib.request, "urlopen", _ko)
    assert W._llm_digest_souverain("Resume cette veille", timeout=2) == ""

    # Meme avec use_cloud_fallback=True, si le redacteur DLP leve -> fail-closed (0 envoi cloud en clair)
    from nokido_agent.app import forge_semantic_firewall as fw

    def _redact_ko(_txt):
        raise RuntimeError("DLP hors service")

    monkeypatch.setattr(fw, "redact_text", _redact_ko)
    assert W._llm_digest_souverain("Secret potentiel", timeout=2, use_cloud_fallback=True) == ""


# ── 2. Verdict : digestion + tranchement test_veille_cloture_store_nr ────────

def test_verdict_tranche_chaine_historique_vs_chaine_avec_digest(tmp_path, monkeypatch):
    """Chaine sans digest ou store est la derniere etape -> completed_empty ; chaine avec digest -> ingere_non_digere."""
    # 1. Chaine historique SANS digest : store=completed, n_stored=0, n_ingested=594 -> completed_empty
    etapes_hist = [("search", "completed"), ("ingest", "completed"), ("store", "completed")]
    assert W.verdict_chaine(etapes_hist, 0, n_ingested=594) == "completed_empty"

    # 2. Chaine historique SANS digest : store=degraded, n_stored=0, n_ingested=270 -> completed_partial (7749c6a49)
    etapes_deg = [("search", "completed"), ("ingest", "completed"), ("store", "degraded")]
    assert W.verdict_chaine(etapes_deg, 0, n_ingested=270) == "completed_partial"

    # 3. Meme cas via ChainExecutor._clore_job_si_chaine_terminee (chaine historique sans digest)
    db = tmp_path / "hist.db"
    conn = _init_db(db)
    conn.execute(
        "INSERT INTO watch_jobs(id, theme, step, status, n_ingested, n_stored, created_at, updated_at) "
        "VALUES ('wj_histdeg1', 'sujet', 'store', 'running', 270, 0, '2026-11-23', '2026-11-23')"
    )
    for i, (s, st) in enumerate(etapes_deg):
        conn.execute(
            "INSERT INTO agent_chain_nodes(id, chain_id, step_index, step_name, status) VALUES (?, 'wj_histdeg1', ?, ?, ?)",
            (f"h{i}", i, s, st),
        )
    conn.commit()
    ex = object.__new__(CE.ChainExecutor)
    ex._get_conn = lambda: sqlite3.connect(str(db))
    ex._relaches = set()
    monkeypatch.setattr(W, "_relacher_docker", lambda _cid: None)
    assert ex._clore_job_si_chaine_terminee("wj_histdeg1") == "completed_partial"

    # 4. Chaine 8 noeuds AVEC digest : ingest > 0 sans fiche -> ingere_non_digere ; avec fiche -> completed
    etapes_8 = [
        ("keywords", "completed"), ("verify_kw", "completed"), ("search", "completed"),
        ("refine", "completed"), ("crawl", "completed"), ("ingest", "completed"),
        ("store", "completed"), ("digest", "completed"),
    ]
    assert W.verdict_chaine(etapes_8, 0, n_ingested=15) == "ingere_non_digere"
    assert W.verdict_chaine(etapes_8, 3, n_ingested=15, fiche_valide=False) == "ingere_non_digere"
    assert W.verdict_chaine(etapes_8, 3, n_ingested=15, fiche_valide=True) == "completed"
    assert W.verdict_chaine(etapes_8, 0, n_ingested=0, fiche_valide=False) == "completed_empty"

    # 5. Bout en bout : brouillon -> ingere_non_digere -> fiche validee -> completed
    docs_dir = tmp_path / "docs_veilles"
    conn.execute(
        "INSERT INTO watch_jobs(id, theme, step, status, n_ingested, n_stored, created_at, updated_at) "
        "VALUES ('wj_dig00001', 'Gate digestion', 'digest', 'running', 12, 2, '2026-11-25', '2026-11-25')"
    )
    for i, (s, st) in enumerate(etapes_8):
        conn.execute(
            "INSERT INTO agent_chain_nodes(id, chain_id, step_index, step_name, status) VALUES (?, 'wj_dig00001', ?, ?, ?)",
            (f"d{i}", i, s, st),
        )
    conn.execute(
        "INSERT INTO rag_chunks(id, source, text, domain, role_hint) VALUES (?, ?, ?, 'watch_veille', ?)",
        ("c1", "https://example.org/p", "Pattern durable avec checkpoint SQL.", "veille:Gate digestion"),
    )
    conn.commit()
    res = W._step_digest(conn, "wj_dig00001", "Gate digestion", docs_dir=docs_dir)
    assert res["ok"] is True and res["status"] == "ingere_non_digere"
    assert "À VÉRIFIER" in Path(res["draft_path"]).read_text(encoding="utf-8")

    (docs_dir / "fiche_v99_gate_test_2026-11-26.md").write_text(_fiche_valide("wj_dig00001"), encoding="utf-8")
    reval = W.revalider_verdict_veille("wj_dig00001", conn=conn, docs_dir=docs_dir)
    assert reval["ok"] is True and reval["status"] == "completed"
    conn.close()


# ── 3. Dette visible sur TOUTES les surfaces (dont executeurs) + lecture seule

def test_dette_visible_contexte_executeurs_hook_et_introspect(tmp_path, monkeypatch):
    """Dette > 0 -> 1 ligne dans hook Claude, introspect ET contexte des executeurs ; 0 dette -> absente."""
    db = tmp_path / "dette_surfaces.db"
    conn = _init_db(db)

    # Faux module memoire active pour ne jamais toucher au vivant dans _alleger_contexte_tache
    m = types.ModuleType("forge_memoire_active")
    m.projeter = lambda intention, budget_chars=1200: {"strates": {}, "non_vu": {}, "ecarte": 0}
    m.rendre = lambda proj: "MEMOIRE_STUB"
    monkeypatch.setitem(sys.modules, "forge_memoire_active", m)
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_memoire_active", m)

    wt_zero = _depot_executeur(tmp_path / "zero")
    FTE._alleger_contexte_tache(wt_zero, "tache sans dette", watch_conn=conn)
    assert FTE.alerte_dette_digestion(conn=conn) == ""
    assert CSS.alerte_dette_digestion(conn=conn) == ""
    assert INTRO._dette_digestion(base=db) == ""
    for nom in ("GEMINI.md", "AGENTS.md", "CLAUDE.md"):
        assert "[dette-veille]" not in (wt_zero / nom).read_text(encoding="utf-8")

    # Ajout de 2 veilles ingere_non_digere
    conn.executemany(
        "INSERT INTO watch_jobs(id, theme, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
        [
            ("wj_ancien01", "Ancienne veille", "ingere_non_digere", "2026-10-14T09:00:00Z", "2026-10-14T09:00:00Z"),
            ("wj_recent02", "Recente veille", "ingere_non_digere", "2026-11-25T10:00:00Z", "2026-11-25T10:00:00Z"),
        ],
    )
    conn.commit()

    wt_dette = _depot_executeur(tmp_path / "avec_dette")
    FTE._alleger_contexte_tache(wt_dette, "tache avec dette", watch_conn=conn)
    ligne_exec = FTE.alerte_dette_digestion(conn=conn)
    ligne_claude = CSS.alerte_dette_digestion(conn=conn)
    ligne_intro = INTRO._dette_digestion(base=db)

    for ligne in (ligne_exec, ligne_claude, ligne_intro):
        assert ligne and "\n" not in ligne
        assert "2 veille(s) ingere_non_digere" in ligne
        assert "wj_ancien01" in ligne
        assert "2026-10-14" in ligne

    for nom in ("GEMINI.md", "AGENTS.md", "CLAUDE.md"):
        contenu = (wt_dette / nom).read_text(encoding="utf-8")
        assert ligne_exec in contenu
        # Le bloc memoire reste borne <= 1200 car.
        corps_mem = contenu.split("# Memoire de travail (Nokido)", 1)[1]
        assert len(corps_mem.strip()) <= 1200

    # Lecture seule : dette_digestion_veilles(conn=None) n'appelle jamais _get_conn() (ecrivain + DDL)
    monkeypatch.setattr(W, "DB", db)
    monkeypatch.setattr(W, "_get_conn", lambda: (_ for _ in ()).throw(AssertionError("ecrivain interdit")))
    res_ro = W.dette_digestion_veilles()
    assert res_ro["ok"] is True and res_ro["count"] == 2 and res_ro["oldest_id"] == "wj_ancien01"
    conn.close()


# ── 4. Gate SSoT ─────────────────────────────────────────────────────────────

def test_gate_ssot_signale_veille_ingere_non_digere(tmp_path, monkeypatch):
    db = tmp_path / "ssot.db"
    conn = _init_db(db)
    conn.execute(
        "INSERT INTO watch_jobs(id, theme, status, created_at, updated_at) "
        "VALUES ('wj_brut001', 'Veille brute', 'ingere_non_digere', '2026-11-24T00:00:00Z', '2026-11-24T00:00:00Z')"
    )
    conn.commit()
    ok, msg = SSOT.verifier_citation_veille("wj_brut001", conn=conn)
    assert ok is False and "ingere_non_digere" in msg

    monkeypatch.setattr(
        SSOT,
        "consult_ssot",
        lambda d, query="": {
            "domain": d,
            "kind": "structured",
            "artifact": {"decision": "Source wj_brut001"},
            "schema": {},
            "source": "fixture",
            "stale_s": 0,
        },
    )
    res = SSOT.point("point sur roadmap wj_brut001", watch_conn=conn)
    assert res is not None and "alerte_digestion" in res and "ingere_non_digere" in res["alerte_digestion"]
    conn.close()
