"""NR 18/11 (job_fd72ae50, AGY) : RECOPIE CONSIGNE 1.00 a tort, 3e variante. Dans le CORPS de la consigne, la voie AGY
absolutise le chemin du livrable (`C:\\...\\worktree\\docs\\rapports\\x.md`) ; le [LIVRABLE_CONTRAT] le garde RELATIF
(`docs/rapports/x.md`, ligne preservee depuis 1551f46ce) -> la comparaison ne les rapprochait pas -> le livrable etait
servi comme contexte. Un livrable se reconnait par son chemin RELATIF au depot, quelle que soit sa forme ecrite.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_task_executor as T  # noqa: E402

LIV = "docs/rapports/x_nr.md"


def _monde(tmp_path, monkeypatch):
    wt = tmp_path / "taches" / "antigravity_abc"
    (wt / "docs" / "rapports").mkdir(parents=True)
    (wt / LIV).write_text("LIVRABLE-UNIQUE " * 60, encoding="utf-8")
    monkeypatch.setattr(T, "ROOT", tmp_path)
    contrat = "[LIVRABLE_CONTRAT] " + json.dumps({"livrable": {"type": "fichier", "chemins": [LIV]}})
    desc = T._absolutiser_chemins("taille: S.\nPRODUIRE : %s\n%s" % (LIV, contrat), str(wt))
    return wt, desc


def test_livrable_absolutise_n_est_pas_exige_comme_contexte(tmp_path, monkeypatch):
    wt, desc = _monde(tmp_path, monkeypatch)
    assert str(wt) in desc
    assert T._documents_cites_existants(desc) == []


def test_livrable_absolutise_n_est_jamais_servi(tmp_path, monkeypatch):
    wt, desc = _monde(tmp_path, monkeypatch)
    servie, _ = T.servir_documents_cites(desc, workdir=wt, racines_autorisees=[wt], ledger_db=tmp_path / "l.db")
    assert "LIVRABLE-UNIQUE" not in servie
