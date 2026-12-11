"""NR 20/11 : le délestage sur lag de l'event loop (I-bis, 2f5a1fafe) est un EFFECTEUR NEUF ; il observe par défaut le
temps de mesurer son bruit (RULES_SHARED, réflexes dev) et n'agit que sur NOKIDO_REGULATION_LAG=agir. Avant ce NR, il
agissait dès que la variable était absente (`!= "observer"`)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT), str(ROOT / "app")):
    if p not in sys.path:
        sys.path.insert(0, p)

import nokido_agent.app.forge_loop_sentinel as LS  # noqa: E402
import nokido_agent.app.forge_resource_manager as RM  # noqa: E402


def _armer(monkeypatch):
    ordres = []
    monkeypatch.setattr(LS, "stats", lambda: {"lag_pics_60s": 5})
    monkeypatch.setattr(RM, "regulation_lag", lambda *a, **k: {"delester": [{"service": "svc_diff"}], "verdict": "LAG"})
    monkeypatch.setattr(RM, "_services_du_toml", lambda: {})
    monkeypatch.setattr(RM, "_registre_corps", lambda: {})
    monkeypatch.setattr(RM, "_ordre_superviseur", lambda svc, ordre: ordres.append((svc, ordre)))
    return ordres


def test_sans_variable_aucun_ordre(monkeypatch):
    monkeypatch.delenv("NOKIDO_REGULATION_LAG", raising=False)
    ordres = _armer(monkeypatch)
    r = RM._regulation_lag_tick()
    assert ordres == [] and r["delester"] == [{"service": "svc_diff"}]


def test_agir_ordonne_le_sommeil(monkeypatch):
    monkeypatch.setenv("NOKIDO_REGULATION_LAG", "agir")
    ordres = _armer(monkeypatch)
    RM._regulation_lag_tick()
    assert ordres == [("svc_diff", "sleep")]


def test_valeur_inconnue_observe(monkeypatch):
    monkeypatch.setenv("NOKIDO_REGULATION_LAG", "oui")
    ordres = _armer(monkeypatch)
    RM._regulation_lag_tick()
    assert ordres == []
