# -*- coding: utf-8 -*-
"""NR 16/11 (score a 100) : le hook post-commit lance le mainteneur SSoT sous le compte du COMMITTEUR ; sous un
compte de bac a sable (executants delegues) les 5 domaines echouaient (PermissionError docs/) et
sandbox/logs/ssot_maintainer.log se remplissait de JSON SANS date. Contrat : sans droit d'ecriture sur docs/, on ne
tente rien et on le DIT ; toute sortie porte "ts" ISO."""
import re

from app import forge_ssot_maintainer as m


def test_sans_droit_ne_tente_rien_et_le_dit(monkeypatch):
    appels = []
    monkeypatch.setattr(m, "_docs_inscriptible", lambda: False)
    monkeypatch.setattr(m, "refresh_all", lambda: appels.append(1) or [])
    r = m.rafraichir_une_fois()
    assert r["etat"] == "SAUTE_SANS_DROIT" and appels == []
    assert re.match(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", r["ts"])


def test_avec_droit_rafraichit_et_date(monkeypatch):
    monkeypatch.setattr(m, "_docs_inscriptible", lambda: True)
    monkeypatch.setattr(m, "refresh_all", lambda: [{"domain": "roadmap", "ok": True}])
    r = m.rafraichir_une_fois()
    assert r["etat"] == "FAIT" and r["resultats"] == [{"domain": "roadmap", "ok": True}]
    assert re.match(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", r["ts"])
