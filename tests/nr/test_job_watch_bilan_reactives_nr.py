"""NR 30/11 : le veilleur lisait « bilan VIDE(0) » sur une ingestion qui avait RÉACTIVÉ 89 chunks (job_4ca261a8c216,
`"inserted": 0` puis `"reactives": 89`, correctif 70bc063e9). Le bilan d'ingestion = inserted + reactives ; un
« reactives » à 0 n'efface jamais un « inserted » positif.
"""
import sys
from pathlib import Path

_R = Path(__file__).resolve().parents[2]
for _p in (str(_R / "tools"), str(_R)):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import forge_job_watch_cli as W  # noqa: E402

_RENDU = '{\n  "index": {\n    "chunks": 89,\n    "inserted": %d,\n    "skipped_dedup": 0,\n    "reactives": %d,\n    "quarantaine": 0\n  }\n}\n'


def test_reactivation_seule_n_est_pas_vide():
    b = W.lire_bilan(_RENDU % (0, 89), "0")
    assert b["etat"] == "DECLARE" and b["chunks"] == 89


def test_reactives_zero_n_efface_pas_les_inseres():
    b = W.lire_bilan(_RENDU % (5, 0), "0")
    assert b["etat"] == "DECLARE" and b["chunks"] == 5


def test_rien_insere_ni_reactive_reste_vide():
    assert W.lire_bilan(_RENDU % (0, 0), "0")["etat"] == "VIDE"
