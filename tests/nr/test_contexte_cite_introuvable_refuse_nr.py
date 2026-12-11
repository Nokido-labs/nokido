"""NR 30/11 : un document CITÉ dans une consigne mais introuvable disparaissait en silence du contexte servi.

Mesure : journal de l'exécuteur AGY `[contexte] job_5b7a53a2 : 0 document(s) servi(s), 0 refuse(s)` ;
`servir_documents_cites` faisait `if not cand_real.is_file(): continue` — ni servi, ni refusé — contre sa propre règle
« un document ne doit JAMAIS disparaître en silence ». Cas réel : une consigne cite un .md sous `sandbox/workspace`
(ignoré par git, donc absent du worktree du délégué). Contrat : cité + introuvable = REFUSÉ avec motif ; un LIVRABLE du
contrat (pas encore créé) n'est jamais refusé ; un document présent reste servi."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT / "tools", ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import forge_task_executor as fte  # noqa: E402


def test_document_cite_introuvable_est_refuse_avec_motif(tmp_path):
    consigne = "Lire docs/inexistant_xyz_20261130.md avant de commencer."
    _, manifeste = fte.servir_documents_cites(consigne, workdir=tmp_path, racines_autorisees=[tmp_path],
                                              ledger_db=tmp_path / "ledger.db")
    refuses = " | ".join(manifeste.get("refuses") or [])
    assert "inexistant_xyz_20261130.md" in refuses, "document cite introuvable disparu en silence : %r" % manifeste
    assert "introuvable" in refuses


def test_livrable_du_contrat_jamais_refuse(tmp_path):
    consigne = ("Produire docs/rapport_livrable_20261130.md.\n"
                "[LIVRABLE_CONTRAT] {\"livrable\": {\"type\": \"fichier\", "
                "\"chemins\": [\"docs/rapport_livrable_20261130.md\"]}}")
    _, manifeste = fte.servir_documents_cites(consigne, workdir=tmp_path, racines_autorisees=[tmp_path],
                                              ledger_db=tmp_path / "ledger.db")
    assert "rapport_livrable_20261130.md" not in " | ".join(manifeste.get("refuses") or [])
