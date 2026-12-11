"""NR 22/11 : regression de 88a7159e9 (noms nus resolus). `_documents_cites_existants` resolvait le nom nu de la
CONSIGNE elle-meme (sandbox/consignes/x.md), deja servie en clair sous « --- CONSIGNE RESOLUE (consigne:x.md) --- »,
sans le marqueur [CONTEXTE SERVI par Nokido] : toute delegation par pointeur finissait CONTEXTE_NON_SERVI
(job_21249894, job_5a64445d, job_10b9d511, job_f5b8eece). La consigne resolue compte comme servie ; un AUTRE
document cite et non servi reste refuse.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import forge_task_executor as M  # noqa: E402

_DESC = ("[consigne x_20261122.md servie a l'assignation, ci-dessous] - taille S\n"
         "--- CONSIGNE RESOLUE (consigne:x_20261122.md) ---\n# titre\ncorps\n")


def test_consigne_resolue_compte_comme_servie(monkeypatch):
    monkeypatch.setattr(M, "_documents_cites_existants", lambda desc: ["x_20261122.md"])
    ok, motif = M.garde_livraison_contexte(_DESC, _DESC, "rendu", None)
    assert ok, motif


def test_autre_document_non_servi_reste_refuse(monkeypatch):
    monkeypatch.setattr(M, "_documents_cites_existants", lambda desc: ["x_20261122.md", "docs/AUTRE.md"])
    ok, motif = M.garde_livraison_contexte(_DESC, _DESC, "rendu", None)
    assert not ok and motif == "CONTEXTE_NON_SERVI"


def test_marqueur_present_accepte(monkeypatch):
    monkeypatch.setattr(M, "_documents_cites_existants", lambda desc: ["docs/AUTRE.md"])
    ok, _ = M.garde_livraison_contexte(_DESC, _DESC + "\n[CONTEXTE SERVI par Nokido]\n", "rendu", None)
    assert ok
