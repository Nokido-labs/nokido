"""NR 16/11 : `forge_crawl4ai_jeton.py --jeton --recreer` n'executait que --jeton et ignorait --recreer EN SILENCE.

Mesure : commande au tray cmd-b2e155385f5d apres la bascule Docker VMM (VM neuve, conteneur crawl4ai absent) -> sortie
{"etat": "DEJA_PRESENT"} et aucun conteneur cree. Les deux drapeaux s'enchainent : jeton d'abord, puis recreation.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import forge_crawl4ai_jeton as cj  # noqa: E402


def test_les_deux_drapeaux_s_executent(monkeypatch):
    appels = []
    monkeypatch.setattr(cj, "creer_jeton", lambda: appels.append("jeton") or {"etat": "DEJA_PRESENT"})
    monkeypatch.setattr(cj, "recreer", lambda: appels.append("recreer") or {"verdict": "RECREE"})
    monkeypatch.setattr(sys, "argv", ["forge_crawl4ai_jeton.py", "--jeton", "--recreer"])
    rc = cj.main()
    assert appels == ["jeton", "recreer"], "drapeau ignore en silence : %s" % appels
    assert rc == 0
