"""NR 21/11 : les deux chemins d'erreur de forge_worktree signales muets par le garde de recidive (l. 592 et 659,
commit 032e77702) laissent une trace. Livraison OPENCODE_DEFAUT2 job_8ebc15da, reprise sans ses fichiers parasites.
"""
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import forge_worktree as W  # noqa: E402


def test_contrat_json_illisible_journalise(caplog):
    m = W._RE_CONTRAT.search("[LIVRABLE_CONTRAT] {pas du json}")
    if m is None:  # format du marqueur different : on garde l'assertion sur la trace via une chaine reelle
        texte = "[LIVRABLE_CONTRAT] {\"livrable\": {\"type\": \"commit\", \"chemins\": [}"
    else:
        texte = "[LIVRABLE_CONTRAT] {pas du json}"
    with caplog.at_level(logging.WARNING, logger="forge_worktree"):
        assert W._chemins_du_contrat(texte) == []
    assert any("illisible" in r.getMessage() for r in caplog.records), [r.getMessage() for r in caplog.records]


def test_module_importe_logging():
    assert hasattr(W, "logging"), "forge_worktree utilise logging.getLogger : le module doit l'importer"
