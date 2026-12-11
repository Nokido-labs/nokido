"""21/11 (lot J, docs/rapports/moisson_intentions_owner_plan_20261121.md, M1 ; choix owner « garde immediate ») :
`forge_intent_verifier._enonces()` lisait les conversations par `WHERE source LIKE 'conv_%' OR source LIKE 'agy%'` --
plan `SCAN rag_chunks`, 47,5 Go lus, CHAQUE NUIT (mode --registre lance par supervisor.ts). Regle owner : jamais de
balayage massif du RAG. Meme garde que `_lignes_memoire` : le plan est verifie AVANT l'execution ; un SCAN est REFUSE
et DIT (exception), jamais rendu comme une liste vide (« 0 demande » serait une fausse absence).
"""
# pylint: disable=wrong-import-position,protected-access,import-error
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_intent_verifier as V  # noqa: E402
from nokido_agent.tools import forge_intent_miner as M  # noqa: E402


def test_enonces_refuse_un_plan_qui_balaie_rag_chunks(tmp_path, monkeypatch):
    """La requete LIKE balaie la table : refus nomme, aucune ligne lue."""
    db = tmp_path / "embeddings.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, source TEXT, text TEXT, created_at INTEGER)")
    con.execute("INSERT INTO rag_chunks VALUES ('a', 'conv_claude/x', '[humain] fais X', 1)")
    con.commit()
    con.close()
    monkeypatch.setattr(M, "RAG_DB", str(db))
    with pytest.raises(RuntimeError) as e:
        V._enonces()
    assert "SCAN" in str(e.value)


def _base_indexee(tmp_path, lignes):
    db = tmp_path / "embeddings.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, source TEXT, text TEXT, created_at INTEGER, "
                "active INTEGER DEFAULT 1)")
    con.execute("CREATE INDEX idx_rag_source ON rag_chunks(source)")
    con.executemany("INSERT INTO rag_chunks (id, source, text, created_at) VALUES (?, ?, ?, ?)", lignes)
    con.commit()
    con.close()
    return db


def test_enonces_portent_leur_surface(tmp_path, monkeypatch):
    """22/11 (chantier roadmap v2, etape 0) : `_enonces` perdait la FAMILLE de la source (conv_claude_m, conv_agy...) :
    9 775 enonces sans `surfaces`, impossible de dire de quelle surface vient une intention ni de croiser les
    historiques par surface. La famille (avant le premier '/') doit suivre l'enonce."""
    phrase = "[user] il faut reconstruire l'organisation des roadmaps avec les dependances"
    db = _base_indexee(tmp_path, [
        ("a", "conv_claude_m/s1/abc", phrase, 1795380000),
        ("b", "conv_agy/s2/0", phrase, 1795390000),
    ])
    monkeypatch.setattr(M, "RAG_DB", str(db))
    ens = V._enonces()
    assert ens, "fixture : aucun enonce extrait (le NR ne prouverait rien)"
    surfaces = set()
    for e in ens:
        surfaces |= set(e.get("surfaces") or ())
    assert {"conv_claude_m", "conv_agy"} <= surfaces


def test_ecriture_docs_refusee_replie_sur_sandbox(tmp_path, monkeypatch):
    """22/11 job_265c3df7c6a4 : sous run_job (compte bac) `docs/demandes_graph.mmd` leve PermissionError, le job
    meurt rc=1 et `_graphe_universel` (PPR, communautes) n'est JAMAIS joue. Une sortie refusee dans docs/ se replie
    sur sandbox/ et le dit ; elle ne tue pas la suite."""
    monkeypatch.setattr(V, "ROOT", tmp_path)
    (tmp_path / "docs").mkdir()
    (tmp_path / "sandbox").mkdir()

    def ecrire(chemin):
        if Path(chemin).parent.name == "docs":
            raise PermissionError(13, "Permission denied", str(chemin))
        Path(chemin).write_text("graph", encoding="utf-8")

    chemin = V._ecrire_sortie("demandes_graph.mmd", ecrire)
    assert Path(chemin) == tmp_path / "sandbox" / "demandes_graph.mmd"
    assert Path(chemin).read_text(encoding="utf-8") == "graph"
