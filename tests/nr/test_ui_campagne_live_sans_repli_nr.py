"""NR 23/11 (relecture N6) : un selecteur live qui se rabat sur `main` ou `body` voit TOUJOURS la page changer (une
horloge suffit) et rend VIVANT a tort. Un element live se designe precisement, sinon il est ILLISIBLE."""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "tools"), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_ui_campaign as m  # noqa: E402

GENERIQUES = {"main", "body", "html", "*"}


def test_aucun_selecteur_live_ne_se_rabat_sur_la_page_entiere():
    fautifs = {route: spec["selector"] for route, spec in m.LIVE.items()
               if GENERIQUES & {s.strip().lower() for s in spec["selector"].split(",")}}
    assert not fautifs, fautifs
