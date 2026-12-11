"""NR 04/12 (choix owner « Étendre l'organe : adopter l'ingéré ») : l'organe de veille DIGÈRE un savoir déjà ingéré
hors de ses propres veilles (dépôt Nod `github:n8n-io/nod/`, doc n8n `watch:n8n_docs:`) sans le relire ni le
réingérer, et sans voie parallèle de digestion.

Contrat :
- `adopter_ingere` crée une veille `ingere_non_digere` qui POINTE vers des préfixes de source (jamais de copie) ;
  un préfixe sans terminaison `/` ou `:` est refusé (« github:n8n-io/nod » attraperait « github:n8n-io/nodx/ »).
- `_step_digest` d'une veille adoptée ne lit que ses préfixes, seulement les fragments ACTIFS, en lecture BORNÉE :
  liste des sources par l'index couvrant `idx_rag_source`, puis au plus 3 fragments par source -- jamais de SCAN.
- Les termes donnés passent en premier : une source dont le chemin porte un terme figure dans l'échantillon même
  si l'ordre alphabétique la relègue au fond d'un gros corpus.
- Aucune promotion, aucun `completed` : le brouillon reste un brouillon (doctrine du 30/11).
"""
import json
import sqlite3

import pytest

from nokido_agent.app import forge_watch_agent as wa


def _base():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, text TEXT, source TEXT, domain TEXT, role_hint TEXT, "
              "active INTEGER DEFAULT 1)")
    c.execute("CREATE INDEX idx_domain ON rag_chunks(domain)")
    c.execute("CREATE INDEX idx_rag_chunks_role_hint ON rag_chunks(role_hint)")
    c.execute("CREATE INDEX idx_rag_source ON rag_chunks(source)")
    c.execute("CREATE TABLE watch_jobs (id TEXT PRIMARY KEY, theme TEXT, idea_id TEXT, step TEXT, status TEXT, "
              "agent TEXT, n_ingested INT, n_stored INT, error TEXT, created_at TEXT, updated_at TEXT, "
              "refined_json TEXT)")
    prose = (" explains how the agent reserves a preparation allowance before proactive work and how usage is"
             " priced per model with a known positive estimate.")
    for i in range(60):  # gros corpus : 60 pages, la page « metrics » est au fond de l'ordre alphabétique
        src = "github:n8n-io/nod/docs/page_%02d.md" % i
        c.execute("INSERT INTO rag_chunks VALUES (?,?,?,?,?,1)", ("n%02d" % i, "PAGE_%02d" % i + prose, src,
                                                                   "ext_repo", None))
    c.execute("INSERT INTO rag_chunks VALUES (?,?,?,?,?,1)",
              ("met", "METRICS_PAGE exposes prometheus metrics for queue depth and workflow executions" + prose,
               "github:n8n-io/nod/docs/zz_metrics.md", "ext_repo", None))
    c.execute("INSERT INTO rag_chunks VALUES (?,?,?,?,?,0)",
              ("old", "PERIME_INACTIF" + prose, "github:n8n-io/nod/docs/page_00.md", "ext_repo", None))
    c.execute("INSERT INTO rag_chunks VALUES (?,?,?,?,?,1)",
              ("voisin", "VOISIN_NODX" + prose, "github:n8n-io/nodx/README.md", "ext_repo", None))
    c.commit()
    return c


def test_adopter_cree_une_veille_qui_pointe_sans_copier():
    c = _base()
    jid = wa.adopter_ingere("Nod agent autonome", ["github:n8n-io/nod/"], termes=["metrics"], agent="SYSTEM",
                            conn=c)
    st, ref = c.execute("SELECT status, refined_json FROM watch_jobs WHERE id=?", (jid,)).fetchone()
    assert st == "ingere_non_digere"
    assert json.loads(ref)["adopte"] == {"prefixes": ["github:n8n-io/nod/"], "termes": ["metrics"]}
    assert c.execute("SELECT COUNT(*) FROM rag_chunks").fetchone()[0] == 63  # rien de recopié


@pytest.mark.parametrize("mauvais", ["github:n8n-io/nod", "", "x/", "watch:n8n_docs"])
def test_prefixe_sans_terminaison_refuse(mauvais):
    with pytest.raises(ValueError):
        wa.adopter_ingere("t", [mauvais], agent="SYSTEM", conn=_base())


def test_digest_adopte_ne_lit_que_ses_prefixes_actifs(tmp_path):
    c = _base()
    jid = wa.adopter_ingere("Nod preparation allowance", ["github:n8n-io/nod/"], termes=["metrics"],
                            agent="SYSTEM", conn=c)
    r = wa._step_digest(c, jid, "Nod preparation allowance", docs_dir=tmp_path)
    assert r["ok"], r
    txt = open(r["draft_path"], encoding="utf-8").read()
    assert "VOISIN_NODX" not in txt and "nodx" not in txt
    assert "PERIME_INACTIF" not in txt
    assert "zz_metrics.md" in txt  # le terme fait remonter la source reléguée par l'ordre alphabétique
    assert c.execute("SELECT status FROM watch_jobs WHERE id=?", (jid,)).fetchone()[0] != "completed"


def test_chaque_terme_a_sa_part_et_les_tests_passent_apres():
    """Mesure 04/12 (wj_57478256e5) : 43 sources `@n8n/task-runner` (ordre alphabetique) remplissaient les 40 places
    prioritaires ; `cli/src/metrics` (terme `metrics`) n'etait JAMAIS lu. Alternance par terme, tests relegues."""
    c = _base()
    for i in range(50):
        c.execute("INSERT INTO rag_chunks VALUES (?,?,?,?,?,1)", ("r%02d" % i, "runner %d" % i,
                  "github:n8n-io/n8n/packages/@n8n/task-runner/src/__tests__/t%02d.test.ts" % i, "ext_repo", None))
    c.execute("INSERT INTO rag_chunks VALUES (?,?,?,?,?,1)", ("prom", "prometheus metrics service",
              "github:n8n-io/n8n/packages/cli/src/metrics/prometheus-metrics.service.ts", "ext_repo", None))
    c.execute("INSERT INTO rag_chunks VALUES (?,?,?,?,?,1)", ("cfg", "runner config",
              "github:n8n-io/n8n/packages/@n8n/task-runner/src/config/base-runner-config.ts", "ext_repo", None))
    rows = wa._lire_prefixes_adoptes(c, {"prefixes": ["github:n8n-io/n8n/"], "termes": ["task-runner", "metrics"]})
    srcs = [r[1] for r in rows]
    assert "github:n8n-io/n8n/packages/cli/src/metrics/prometheus-metrics.service.ts" in srcs
    assert srcs.index("github:n8n-io/n8n/packages/@n8n/task-runner/src/config/base-runner-config.ts") < 2


_FICHE = """# Fiche
Veille {jid}.
## 1. PATTERNS
- motif
## 2. NOKIDO_EXISTING
- existant
## 3. EVIDENCE
- [OBSERVED] fait — source: x
## 4. GAPS
- manque
## 5. MINIMAL_EXPERIMENT
- essai
## 6. NR
- nr
## 7. DECISION
valeur: EXPERIENCE
"""


def test_veille_adoptee_digeree_n_est_pas_vide(tmp_path):
    """Mesure 04/12 : wj_57478256e5 et wj_0e16f79185, fiches PROMUES, sortaient `completed_empty` (n_stored=0 : la
    veille adoptee n'a rien stocke elle-meme). Fiche validee = completed ; sans fiche, jamais completed."""
    c = _base()
    jid = wa.adopter_ingere("Nod", ["github:n8n-io/nod/"], agent="SYSTEM", conn=c)
    assert wa.revalider_verdict_veille(jid, conn=c, docs_dir=tmp_path)["status"] != "completed"
    (tmp_path / "fiche_nod_test.md").write_text(_FICHE.format(jid=jid), encoding="utf-8")
    assert wa.revalider_verdict_veille(jid, conn=c, docs_dir=tmp_path)["status"] == "completed"


def test_lecture_adoptee_bornee_par_l_index():
    c = _base()
    plan = " ".join(str(r[-1]) for r in c.execute("EXPLAIN QUERY PLAN " + wa._SQL_ADOPTION_SOURCES, ("a/", "a/￿")))
    assert "idx_rag_source" in plan and "SCAN" not in plan
    plan2 = " ".join(str(r[-1]) for r in c.execute("EXPLAIN QUERY PLAN " + wa._SQL_ADOPTION_FRAGMENTS, ("a/x",)))
    assert "idx_rag_source" in plan2 and "SCAN" not in plan2
