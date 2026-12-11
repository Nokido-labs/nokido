"""NR 15/11 : une echeance ISO lue dans le motif (journal OpenCode : « quota epuise jusqu'a 2026-11-15T17:12:01 »)
borne l'indisponibilite. Mesure : OPENCODE_DEFAUT3 marque a 15:10 avec cette echeance, banni jusqu'a 21:10 (6 h)."""
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
os.environ.setdefault("LAFORGE_SURFACES_INDISPO_FICHIER", str(Path(__file__).resolve().parent / "_indispo_factice.json"))

import forge_task_executor as T  # noqa: E402

MOTIF = ("principal ET repli hors quota (opencode:glm-5.3-flash-free quota epuise jusqu'a 2026-11-15T17:12:01 "
         "(session/prompt -> {'code': -32603, 'message': 'Internal error: Free usage limit reached. Connect a ")


def test_echeance_iso_du_motif_est_retenue():
    t0 = datetime(2026, 11, 15, 15, 10, 29).timestamp()
    assert T.echeance_quota(MOTIF, maintenant=t0) == datetime(2026, 11, 15, 17, 12, 1).timestamp()


def test_echeance_iso_passee_ne_bannit_pas_six_heures():
    t0 = datetime(2026, 11, 15, 17, 20, 0).timestamp()
    assert T.echeance_quota(MOTIF, maintenant=t0) <= t0 + 60


def test_sans_echeance_la_borne_reste():
    t0 = 1_000_000.0
    assert T.echeance_quota("quota exceeded", maintenant=t0) == t0 + T.INDISPO_DEFAUT_S
