# -*- coding: utf-8 -*-
"""NR — Gate de digestion de veille BLOQUANT pour toutes les surfaces (owner 23/11 + 25/11).

Consignes :
  - consigne:gate_digestion_toutes_surfaces_20261125.md@4404a961751b
  - base : consigne:gate_digestion_veille_20261123.md@408cbfa075bb

Contrat verrouille par ces tests (100 % hermetiques : 0 reseau, 0 ecriture %NOKIDO_DATA%\embeddings.db) :
  1. Le controle vit COTE HUB (`forge_hub_gate.resolve` -> check gouverne `digestion` fail-closed,
     `forge_watch_agent.create_job`, route `/api/watch/create`, plus parite `forge_tool_gate.decide`) :
     toute surface (CLAUDE, ANTIGRAVITY/AGY, OPENCODE, MISTRAL, MAMMOUTH, HEADLESS) passe par lui.
  2. Une digestion/synthese de veille lancee HORS de l'organe (consigne manuelle, script maison,
     appel direct `digest()`, contournement SQL `UPDATE watch_jobs SET status='completed'`, theme T10)
     est REFUSEE avec le chemin de l'organe (`app/forge_watch_agent.py`) dans le message.
  3. `create_job` ajoute le 8e noeud `digest` (`DigestAgent`) apres `store`, y compris pour les
     chaines a URL et a termes ; il refuse toute surface non repertoriee (`ingere_non_digere`) et T10.
  4. `_step_digest` lit uniquement les fragments de la chaine (jamais de balayage global), produit un
     brouillon Pipeline B sous `docs/veilles/brouillons/` avec `NOKIDO_EXISTING` marque `A VERIFIER`,
     et laisse le verdict a `ingere_non_digere`.
  5. Une veille ayant ingere (`n_stored > 0` OU `n_ingested > 0`) sans fiche Pipeline B validee sous
     `docs/veilles/fiche_*.md` finit `ingere_non_digere` (jamais `completed`) ; elle ne passe
     `completed` qu'une fois la fiche conforme au modele `fiche_v4_execution_durable_2026-09-23.md`
     et citant son `wj_*`.
  6. La dette `ingere_non_digere` apparait en UNE ligne sur toutes les surfaces (`ligne_dette_digestion`,
     `claude_session_start.alerte_dette_digestion`, `forge_introspect._dette_digestion`) uniquement
     quand elle est non nulle (vide sinon).
  7. Gate SSoT (`forge_ssot.point` / `verifier_citation_veille`) : aucune veille `ingere_non_digere`
     ne peut fonder une decision sans alerte explicite.
  8. Arrieree : `ARRIERE_ORDRE_FICHES` respecte l'ordre §3 de `PLAN_ARRIERE_DIGESTION_2026-11-23.md`
     et exclut T10 (« ne pas refaire »).
  9. Retrocompatibilite : les chaines historiques 7 noeuds sans `digest` gardent leur verdict intact.
"""
from __future__ import annotations

import asyncio
import sqlite3
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.timeout(120)

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_chain_executor as CE  # noqa: E402
from nokido_agent.app import forge_hub_gate as HG  # noqa: E402
from nokido_agent.app import forge_introspect as INTRO  # noqa: E402
from nokido_agent.app import forge_ssot as SSOT  # noqa: E402
from nokido_agent.app import forge_watch_agent as W  # noqa: E402
from nokido_agent.tools import claude_session_start as CSS  # noqa: E402
from nokido_agent.tools import forge_tool_gate as TG  # noqa: E402


# ── Helpers de fixtures hermetiques ──────────────────────────────────────────

def _allow_stub(ok: bool = True):
    async def _c(name, args, agent, ring, token):
        return (ok, "stub")
    return _c


def _hub_checks_avec_digestion_reelle() -> dict:
    """Stubs allow pour rbac/ring/switches/firewall/author/portee, mais VRAI `_check_digestion`."""
    return {k: _allow_stub(True) for k in HG._ORDER if k != "digestion"}


def _chaine_8(**surcharges) -> list[tuple[str, str]]:
    base = [
        ("keywords", "completed"),
        ("verify_kw", "completed"),
        ("search", "completed"),
        ("refine", "completed"),
        ("crawl", "completed"),
        ("ingest", "completed"),
        ("store", "completed"),
        ("digest", "completed"),
    ]
    return [(n, surcharges.get(n, st)) for n, st in base]


def _fiche_pipeline_b_valide(job_id: str, theme: str = "Memoire agents") -> str:
    return (
        f"# Fiche de sortie — {theme} (2026-11-25)\n\n"
        f"Source : veille `{job_id}` (`watch:memoire:%`).\n"
        f"Contrat : PATTERNS -> NOKIDO_EXISTING -> EVIDENCE -> GAPS -> MINIMAL_EXPERIMENT -> NR -> DECISION.\n\n"
        f"## 1. PATTERNS\n\n"
        f"| Pattern | Source |\n|---|---|\n| Memoire bi-temporelle | `{job_id}` |\n\n"
        f"## 2. NOKIDO_EXISTING\n\n"
        f"- `app/forge_memoire_active.py:187` (`dettes_ouvertes`, importe par 5 modules, VIVANT).\n\n"
        f"## 3. EVIDENCE\n\n"
        f"| Element | Niveau |\n|---|---|\n| `dettes_ouvertes` | **VERIFIED** (NR) |\n\n"
        f"## 4. GAPS\n\n"
        f"1. Aucun delta critique hors perimetre.\n\n"
        f"## 5. MINIMAL_EXPERIMENT\n\n"
        f"Verifier la projection sur fixture locale sans ecrivain RAG.\n\n"
        f"## 6. NR\n\n"
        f"`test_memoire_active_nr` (fixture hermetique, 0 reseau).\n\n"
        f"## 7. DECISION\n\n"
        f"- ADOPTER l'existant (`app/forge_memoire_active.py`), ne rien dupliquer.\n"
    )


def _init_fixture_db(db_path: Path) -> sqlite3.Connection:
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


# ── 1. Gate BLOQUANT cote HUB pour TOUTES les surfaces ───────────────────────

@pytest.mark.parametrize("surface", [
    "CLAUDE",
    "ANTIGRAVITY",
    "AGY",
    "OPENCODE",
    "MISTRAL",
    "MAMMOUTH",
    "HEADLESS",
])
def test_hub_gate_refuse_consigne_manuelle_digestion_toutes_surfaces(surface, monkeypatch):
    """Refus bloquant cote hub pour TOUTES les surfaces d'une consigne manuelle de digestion hors organe."""
    monkeypatch.setattr(HG, "_AUDITED_TOOLS", ())
    v = asyncio.run(
        HG.resolve(
            "task",
            {
                "action": "assign",
                "agent": "OPENCODE",
                "description": "Digere la veille wj_4273388fcd et ecris la synthese Pipeline B manuellement.",
            },
            agent=surface,
            ring=1,
            token="",
            checks=_hub_checks_avec_digestion_reelle(),
        )
    )
    assert v.allow is False, f"{surface} aurait du etre bloque"
    motif = v.deny_reason()
    assert "GATE_DIGESTION_REFUSE" in motif
    assert W.ORGANE_DIGESTION in motif
    assert surface in motif


@pytest.mark.parametrize("surface,tool,args", [
    ("ANTIGRAVITY", "run", {"action": "run_job", "script": "C:/tmp/digest_veille_maison.py"}),
    ("OPENCODE", "run", {"action": "python", "code": "def digest(x): pass\ndigest('wj_1234abcd veille')"}),
    ("MISTRAL", "governed_edit", {"path": "tools/mon_digest_veille.py", "content": "print('hors organe')"}),
    ("MAMMOUTH", "run", {"action": "shell", "code": "python synthese_veille_maison.py"}),
    ("HEADLESS", "oracle_python_repl", {"code": "digest_veille('wj_abcdef12')"}),
    ("CLAUDE", "run", {"action": "python", "code": "c.execute(\"UPDATE watch_jobs SET status='completed' WHERE id='wj_abcdef12'\")"}),
])
def test_hub_gate_refuse_scripts_maison_et_bypass_sql_multi_surfaces(surface, tool, args, monkeypatch):
    """Scripts maison, appel direct digest() et contournement SQL watch_jobs sont bloques cote hub."""
    monkeypatch.setattr(HG, "_AUDITED_TOOLS", ())
    v = asyncio.run(
        HG.resolve(
            tool,
            args,
            agent=surface,
            ring=1,
            token="",
            checks=_hub_checks_avec_digestion_reelle(),
        )
    )
    assert v.allow is False, f"{surface}/{tool} aurait du etre refuse"
    motif = v.deny_reason()
    assert W.ORGANE_DIGESTION in motif
    assert ("GATE_DIGESTION_REFUSE" in motif) or ("ingere_non_digere" in motif)


@pytest.mark.parametrize("surface", ["CLAUDE", "MAMMOUTH", "OPENCODE"])
def test_hub_gate_refuse_fiche_pipeline_b_non_conforme_a_l_ecriture(surface, monkeypatch):
    """Ecrire une fiche sous docs/veilles/fiche_*.md sans les 7 sections Pipeline B est refuse -> ingere_non_digere."""
    monkeypatch.setattr(HG, "_AUDITED_TOOLS", ())
    v = asyncio.run(
        HG.resolve(
            "governed_edit",
            {
                "path": "docs/veilles/fiche_v15_memoire_agents_contexte_2026-11-23.md",
                "content": "# Notes rapides\nResume libre sans sections Pipeline B.\n",
            },
            agent=surface,
            ring=1,
            token="",
            checks=_hub_checks_avec_digestion_reelle(),
        )
    )
    assert v.allow is False
    motif = v.deny_reason()
    assert "ingere_non_digere" in motif
    assert W.ORGANE_DIGESTION in motif
    assert W.MODELE_FICHE_PIPELINE_B in motif


def test_hub_gate_autorise_fiche_pipeline_b_conforme_et_tache_canonique(monkeypatch):
    """Zero faux positif : une tache passant par l'organe passe. Doctrine option 3 (owner 30/11) : une fiche Pipeline B,
    meme CONFORME, n'est plus publiee par une surface -- elle l'est par l'organe seul (promouvoir_candidat)."""
    monkeypatch.setattr(HG, "_AUDITED_TOOLS", ())
    v_fiche = asyncio.run(
        HG.resolve(
            "governed_edit",
            {
                "path": "docs/veilles/fiche_v15_memoire_agents_contexte_2026-11-23.md",
                "content": _fiche_pipeline_b_valide("wj_4273388fcd"),
            },
            agent="CLAUDE",
            ring=1,
            token="",
            checks=_hub_checks_avec_digestion_reelle(),
        )
    )
    assert v_fiche.allow is False, "doctrine option 3 : une surface ne publie jamais une fiche"
    assert "reserve a l'organe" in v_fiche.deny_reason()

    v_organe = asyncio.run(
        HG.resolve(
            "task",
            {
                "action": "assign",
                "description": (
                    "Valider le brouillon docs/veilles/brouillons/brouillon_wj_4273388fcd.md "
                    "produit par forge_watch_agent et appeler revalider_verdict_veille."
                ),
            },
            agent="ANTIGRAVITY",
            ring=1,
            token="",
            checks=_hub_checks_avec_digestion_reelle(),
        )
    )
    assert v_organe.allow is True, v_organe.deny_reason()


def test_hub_gate_refuse_theme_t10_ne_pas_refaire(monkeypatch):
    """Plan arriere : T10 (CI/CD, deja V10-V14) est refuse sur toutes les surfaces."""
    monkeypatch.setattr(HG, "_AUDITED_TOOLS", ())
    for surface in ("CLAUDE", "MISTRAL"):
        v = asyncio.run(
            HG.resolve(
                "task",
                {"action": "assign", "description": "Digerer le theme T10 CI/CD de l'arriere de veilles."},
                agent=surface,
                ring=1,
                token="",
                checks=_hub_checks_avec_digestion_reelle(),
            )
        )
        assert v.allow is False
        assert "T10" in v.deny_reason()
        assert W.PLAN_ARRIERE_DIGESTION in v.deny_reason()


def test_tool_gate_parite_cross_cli_refuse_script_digestion_hors_organe():
    """Parite thin-client : `forge_tool_gate.decide` delegue au meme coeur unique et bloque."""
    dec_claude = TG.decide(
        "claude",
        "CLAUDE",
        "write_file",
        {"path": "C:/tmp/digest_veille_custom.py", "content": "print('bypass')"},
        ring=1,
    )
    dec_gemini = TG.decide(
        "gemini",
        "ANTIGRAVITY",
        "bash",
        {"command": "python C:/tmp/synthese_veille_maison.py"},
        ring=1,
    )
    assert dec_claude["action"] == "block" and W.ORGANE_DIGESTION in dec_claude["reason"]
    assert dec_gemini["action"] == "block" and W.ORGANE_DIGESTION in dec_gemini["reason"]


# ── 2. Point d'entree create_job : 8e noeud digest + filtre surfaces + T10 ──

def test_create_job_cree_8_noeuds_dont_digest_et_url_4_noeuds(tmp_path, monkeypatch):
    """`create_job` ajoute le 8e noeud `digest` (`DigestAgent`) apres `store`, chaines URL incluses."""
    db = tmp_path / "watch.db"
    conn = _init_fixture_db(db)
    conn.close()

    def _fake_write_retry(fn):
        c = sqlite3.connect(str(db), isolation_level=None)
        try:
            return fn(c)
        finally:
            c.close()

    import nokido_agent.app.forge_db_path as fdp
    monkeypatch.setattr(fdp, "write_retry", _fake_write_retry)
    monkeypatch.setattr(W, "_reveiller_consommateur", lambda: "TEST")

    cid_std = W.create_job("Memoire agents 2026", idea_id="T7", agent="CLAUDE")
    cid_url = W.create_job(
        "Doc specifique",
        idea_id="T6",
        agent="ANTIGRAVITY",
        urls=["https://example.org/spec"],
    )
    cid_termes = W.create_job(
        "Isolation worktrees",
        idea_id="T5",
        agent="OPENCODE",
        termes=["git worktree isolation"],
    )

    c = sqlite3.connect(str(db))
    nodes_std = [
        (r[0], r[1])
        for r in c.execute(
            "SELECT step_name, agent_role FROM agent_chain_nodes WHERE chain_id=? ORDER BY step_index",
            (cid_std,),
        ).fetchall()
    ]
    nodes_url = [
        (r[0], r[1])
        for r in c.execute(
            "SELECT step_name, agent_role FROM agent_chain_nodes WHERE chain_id=? ORDER BY step_index",
            (cid_url,),
        ).fetchall()
    ]
    nodes_termes = [
        r[0]
        for r in c.execute(
            "SELECT step_name FROM agent_chain_nodes WHERE chain_id=? ORDER BY step_index",
            (cid_termes,),
        ).fetchall()
    ]
    c.close()

    assert len(nodes_std) == 8
    assert nodes_std[-1] == ("digest", "DigestAgent")
    assert nodes_url == [
        ("crawl", "CrawlAgent"),
        ("ingest", "IngestAgent"),
        ("store", "StoreAgent"),
        ("digest", "DigestAgent"),
    ]
    assert nodes_termes == ["search", "refine", "crawl", "ingest", "store", "digest"]


def test_create_job_refuse_surface_non_repertoriee_et_t10():
    """Surface inconnue ou T10 -> refuse des `create_job` avec `ingere_non_digere` / chemin organe."""
    with pytest.raises(ValueError) as exc_surf:
        W.create_job("Veille pirate", agent="surface_non_repertoriee")
    assert "ingere_non_digere" in str(exc_surf.value)
    assert W.ORGANE_DIGESTION in str(exc_surf.value)

    with pytest.raises(ValueError) as exc_inconnue:
        W.create_job("Veille anonyme", agent="INCONNU")
    assert "ingere_non_digere" in str(exc_inconnue.value)

    with pytest.raises(ValueError) as exc_t10:
        W.create_job("CI/CD tests", idea_id="T10", agent="CLAUDE")
    assert "T10" in str(exc_t10.value)


# ── 3. Verdict `ingere_non_digere` vs `completed` + DigestAgent + ChainExecutor

def test_veille_sans_fiche_vaut_ingere_non_digere_jamais_completed():
    """Toute veille ayant ingere (n_stored > 0 OU n_ingested > 0) sans fiche Pipeline B = `ingere_non_digere`."""
    assert W.verdict_chaine(_chaine_8(), 5) == "ingere_non_digere"
    assert W.verdict_chaine(_chaine_8(), 5, fiche_valide=False) == "ingere_non_digere"
    # Cas mesure des 15 `completed_empty` ayant ingere (n_stored=0, n_ingested>0)
    assert W.verdict_chaine(_chaine_8(), 0, n_ingested=42, fiche_valide=False) == "ingere_non_digere"
    # Avec fiche validee -> completed
    assert W.verdict_chaine(_chaine_8(), 5, fiche_valide=True) == "completed"
    assert W.verdict_chaine(_chaine_8(), 0, n_ingested=42, fiche_valide=True) == "completed"
    # Vide reel (0 stocke, 0 ingere) -> reste completed_empty
    assert W.verdict_chaine(_chaine_8(), 0, n_ingested=0, fiche_valide=False) == "completed_empty"
    # Retrocompatibilite stricte des chaines 7 noeuds sans digest ni fiche_valide ni n_ingested
    chaine_7 = _chaine_8()[:-1]
    assert W.verdict_chaine(chaine_7, 5) == "completed"


def test_step_digest_produit_brouillon_et_verdict_ingere_non_digere_puis_revalidation(tmp_path, monkeypatch):
    """Bout-en-bout sur fixture : DigestAgent -> brouillon -> `ingere_non_digere` -> fiche validee -> `completed`."""
    db = tmp_path / "veille_e2e.db"
    docs_dir = tmp_path / "docs_veilles"
    conn = _init_fixture_db(db)
    theme = "Orchestration durable multi-agents"
    cid = "wj_a1b2c3d4e5"

    conn.execute(
        "INSERT INTO watch_jobs(id, theme, idea_id, step, status, n_ingested, n_stored, agent, created_at, updated_at) "
        "VALUES (?, ?, 'T5', 'digest', 'running', 14, 3, 'CLAUDE', '2026-11-24T10:00:00Z', '2026-11-24T10:00:00Z')",
        (cid, theme),
    )
    for i, (name, st) in enumerate(_chaine_8(digest="completed")):
        conn.execute(
            "INSERT INTO agent_chain_nodes(id, chain_id, step_index, step_name, agent_role, status) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (f"n_{i}", cid, i, name, "DigestAgent" if name == "digest" else "Agent", st),
        )
    conn.execute(
        "INSERT INTO rag_chunks(id, source, text, domain, role_hint) VALUES (?, ?, ?, 'watch_veille', ?)",
        ("chk_1", "https://example.org/acp", "Protocole ACP et isolation worktree git.", f"veille:{theme[:30]}"),
    )
    conn.commit()

    # 1. Execution de DigestAgent (sans reseau, lecture ciblee par role_hint)
    res_dig = W._step_digest(conn, cid, theme, docs_dir=docs_dir)
    assert res_dig["ok"] is True
    assert res_dig["status"] == "ingere_non_digere"
    assert res_dig["n_chunks"] == 1
    draft = Path(res_dig["draft_path"])
    assert draft.is_file() and "brouillons" in draft.parts
    txt_draft = draft.read_text(encoding="utf-8")
    assert cid in txt_draft
    assert "À VÉRIFIER" in txt_draft
    for sec in W.SECTIONS_PIPELINE_B:
        assert sec in txt_draft

    # Un brouillon ne vaut JAMAIS fiche validee
    ok_brouillon, _ = W.valider_fiche_pipeline_b(draft, job_id=cid)
    assert ok_brouillon is False

    # 2. Cloture ChainExecutor sans fiche validee -> `ingere_non_digere` (JAMAIS `completed`)
    ex = object.__new__(CE.ChainExecutor)
    ex._get_conn = lambda: sqlite3.connect(str(db))
    ex._relaches = set()
    ex.docs_veilles_dir = docs_dir
    monkeypatch.setattr(W, "_relacher_docker", lambda _cid: None)

    v1 = ex._clore_job_si_chaine_terminee(cid)
    assert v1 == "ingere_non_digere"
    assert conn.execute("SELECT status FROM watch_jobs WHERE id=?", (cid,)).fetchone()[0] == "ingere_non_digere"

    # 3. Validation : fiche Pipeline B conforme commitee sous docs_veilles/ -> `completed`
    fiche_ok = docs_dir / "fiche_v17_orchestration_test_2026-11-25.md"
    fiche_ok.write_text(_fiche_pipeline_b_valide(cid, theme=theme), encoding="utf-8")

    reval = W.revalider_verdict_veille(cid, conn=conn, docs_dir=docs_dir)
    assert reval["ok"] is True
    assert reval["status"] == "completed"
    assert conn.execute("SELECT status FROM watch_jobs WHERE id=?", (cid,)).fetchone()[0] == "completed"
    conn.close()


def test_modele_officiel_fiche_v4_passe_validateur_et_plan_arriere_ordre():
    """Le modele `fiche_v4_execution_durable_2026-09-23.md` passe le validateur et T10 est exclu du plan."""
    modele = ROOT / W.MODELE_FICHE_PIPELINE_B
    ok, raison = W.valider_fiche_pipeline_b(modele)
    assert ok is True, raison
    assert W.ARRIERE_ORDRE_FICHES[0] == ("T7", "fiche_v15_memoire_agents_contexte_2026-11-23.md")
    themes_plan = {t for t, _ in W.ARRIERE_ORDRE_FICHES}
    assert "T10" not in themes_plan
    assert "T10" in W.ARRIERE_THEMES_NE_PAS_REFAIRE


# ── 4. Dette visible (toutes surfaces) + Gate SSoT ──────────────────────────

def test_dette_visible_une_ligne_si_non_nulle_absente_sinon(tmp_path):
    """Regle 'une ligne quand tout va bien' : vide si 0 dette, 1 ligne sur toutes les surfaces sinon."""
    db = tmp_path / "dette.db"
    conn = _init_fixture_db(db)

    # 0 dette -> chaine vide partout
    assert W.ligne_dette_digestion(conn=conn) == ""
    assert CSS.alerte_dette_digestion(conn=conn) == ""
    assert INTRO._dette_digestion(base=db) == ""

    # 2 veilles ingere_non_digere + 1 completed
    conn.executemany(
        "INSERT INTO watch_jobs(id, theme, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
        [
            ("wj_old00001", "Veille ancienne", "ingere_non_digere", "2026-10-15T08:00:00Z", "2026-10-15T08:00:00Z"),
            ("wj_new00002", "Veille recente", "ingere_non_digere", "2026-11-24T09:00:00Z", "2026-11-24T09:00:00Z"),
            ("wj_done0003", "Veille digeree", "completed", "2026-10-10T07:00:00Z", "2026-10-10T07:00:00Z"),
        ],
    )
    conn.commit()

    ligne_core = W.ligne_dette_digestion(conn=conn)
    ligne_claude = CSS.alerte_dette_digestion(conn=conn)
    ligne_intro = INTRO._dette_digestion(base=db)
    conn.close()

    for ligne in (ligne_core, ligne_claude, ligne_intro):
        assert ligne and "\n" not in ligne
        assert "2 veille(s) ingere_non_digere" in ligne
        assert "wj_old00001" in ligne
        assert "2026-10-15" in ligne


def test_ssot_gate_refuse_citation_veille_ingere_non_digere(tmp_path, monkeypatch):
    """`forge_ssot.point` et `verifier_citation_veille` bloquent toute decision fondee sur `ingere_non_digere`."""
    db = tmp_path / "ssot_watch.db"
    conn = _init_fixture_db(db)
    conn.executemany(
        "INSERT INTO watch_jobs(id, theme, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
        [
            ("wj_nondig01", "Sujet non digere", "ingere_non_digere", "2026-11-20T00:00:00Z", "2026-11-20T00:00:00Z"),
            ("wj_digere02", "Sujet digere", "completed", "2026-11-20T00:00:00Z", "2026-11-20T00:00:00Z"),
        ],
    )
    conn.commit()

    ok_bad, msg_bad = SSOT.verifier_citation_veille("wj_nondig01", conn=conn)
    assert ok_bad is False and "ingere_non_digere" in msg_bad

    ok_good, _ = SSOT.verifier_citation_veille("wj_digere02", conn=conn)
    assert ok_good is True

    # Test via forge_ssot.point sur un domaine de fixture
    monkeypatch.setattr(
        SSOT,
        "consult_ssot",
        lambda d, query="": {
            "domain": d,
            "kind": "structured",
            "artifact": {"decision": "S'appuyer sur wj_nondig01"},
            "schema": {},
            "source": "fixture",
            "stale_s": 0,
        },
    )
    res_bad = SSOT.point("point sur roadmap wj_nondig01", watch_conn=conn)
    assert res_bad is not None
    assert "alerte_digestion" in res_bad
    assert "ingere_non_digere" in res_bad["alerte_digestion"]
    assert [x["job_id"] for x in res_bad["veilles_non_digerees"]] == ["wj_nondig01"]

    monkeypatch.setattr(
        SSOT,
        "consult_ssot",
        lambda d, query="": {
            "domain": d,
            "kind": "structured",
            "artifact": {"decision": "S'appuyer sur wj_digere02"},
            "schema": {},
            "source": "fixture",
            "stale_s": 0,
        },
    )
    res_ok = SSOT.point("point sur roadmap wj_digere02", watch_conn=conn)
    assert res_ok is not None
    assert "alerte_digestion" not in res_ok
    conn.close()
