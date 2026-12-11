"""09/12 (revue d'integration de 31dddbbb, 58a295105). `_deja_couvert_prouve` acceptait comme « commit » toute suite de
7+ chiffres : une date (20261209) ou un horodatage (1796848389) cites pres d'un DEJA_COUVERT suffisaient a clore la
tache en `done` -- un faux vert. Un sha abrege porte au moins une lettre a-f ; un nombre pur n'est pas une preuve.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_task_executor as T  # noqa: E402


def test_date_ou_horodatage_ne_prouvent_rien():
    for detail in ("DEJA_COUVERT depuis le 20261209", "SANS_OBJET, vu a 1796848389"):
        assert T._deja_couvert_prouve(detail) is None, detail


def test_vrai_sha_abrege_prouve():
    assert T._deja_couvert_prouve("DEJA_COUVERT par 58a295105") == "58a295105"


def test_hexa_sans_chiffre_ne_prouve_rien():
    assert T._deja_couvert_prouve("DEJA_COUVERT : deadbeef") is None
