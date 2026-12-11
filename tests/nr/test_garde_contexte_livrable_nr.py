"""NR 18/11 (job_08145f4e, AGY) : livraison REFUSEE a tort en CONTEXTE_NON_SERVI. Le seul « document cite » etait le
LIVRABLE lui-meme (docs/rapports/x.md) : absent a l'envoi (rien a servir), present au jugement (l'agent l'a cree)
-> `_documents_cites_existants` le prenait pour du contexte non servi. Tout delegue livrant un fichier nomme dans sa
consigne echouait. Les chemins du [LIVRABLE_CONTRAT] ne sont jamais du contexte a servir ; tout AUTRE document
cite et existant reste exige (le garde mord toujours).
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_task_executor as T  # noqa: E402

LIV = "docs/rapports/livrable_nr.md"
CTX = "docs/contexte_nr.md"


def _monde(tmp_path, monkeypatch):
    for rel in (LIV, CTX):
        f = tmp_path / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("x", encoding="utf-8")
    monkeypatch.setattr(T, "ROOT", tmp_path)


def _desc(*cites):
    return ("taille: S. PRODUIRE : %s.\n[LIVRABLE_CONTRAT] %s"
            % (" ; ".join(cites), json.dumps({"livrable": {"type": "fichier", "chemins": [LIV]}})))


def test_le_livrable_du_contrat_n_est_pas_du_contexte(tmp_path, monkeypatch):
    _monde(tmp_path, monkeypatch)
    assert T._documents_cites_existants(_desc(LIV)) == []
    assert T.garde_livraison_contexte(_desc(LIV), "consigne sans contexte", "rendu", None) == (True, "")


def test_un_autre_document_cite_reste_exige(tmp_path, monkeypatch):
    _monde(tmp_path, monkeypatch)
    assert T._documents_cites_existants(_desc(LIV, CTX)) == [CTX]
    assert T.garde_livraison_contexte(_desc(LIV, CTX), "consigne sans contexte", "rendu", None) == (
        False, "CONTEXTE_NON_SERVI")


def test_le_livrable_cree_n_est_jamais_servi_comme_contexte(tmp_path, monkeypatch):
    """job_3914deca : le livrable servi comme contexte faisait mesurer une RECOPIE de 0.99 sur un vrai rapport."""
    _monde(tmp_path, monkeypatch)
    (tmp_path / LIV).write_text("RAPPORT-UNIQUE " * 50, encoding="utf-8")
    servie, _ = T.servir_documents_cites(_desc(LIV), workdir=tmp_path, racines_autorisees=[tmp_path],
                                         ledger_db=tmp_path / "ledger.db")
    assert "RAPPORT-UNIQUE" not in servie


def test_contrat_illisible_ne_dispense_de_rien(tmp_path, monkeypatch):
    _monde(tmp_path, monkeypatch)
    desc = "PRODUIRE : %s.\n[LIVRABLE_CONTRAT] {pas du json" % LIV
    assert T._documents_cites_existants(desc) == [LIV]
