"""NR 26/11 : forge_econome ne lit JAMAIS une mesure illisible comme un calme (constitution UNKNOWN != NO).

Avant : `_daily_cost` rendait 0.0 si forge_token_monitor etait illisible, `_quota_pressure` 0.0 si
forge_provider_quota ne s'importait pas, et un fournisseur dont `should_skip` levait comptait « non epuise ».
Symetrie : l'inconnu ne fabrique pas non plus de cortisol.
"""
import importlib
import sys
import types


def _econome():
    return importlib.import_module("forge_econome")


def test_cout_illisible_est_inconnu_pas_zero(monkeypatch):
    e = _econome()
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_token_monitor", None)
    assert e._daily_cost() is None


def test_quota_illisible_est_inconnu_pas_zero(monkeypatch):
    e = _econome()
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_provider_quota", None)
    pression, illisibles = e._quota_pressure()
    assert pression is None and illisibles == len(e.CLOUD_TIER0)


def test_fournisseur_illisible_ne_dilue_pas_la_pression(monkeypatch):
    e = _econome()
    tier = list(e.CLOUD_TIER0)
    faux = types.ModuleType("forge_provider_quota")

    def should_skip(p):
        if p == tier[0]:
            return True
        if p == tier[1]:
            raise RuntimeError("illisible")
        return False

    faux.should_skip = should_skip
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_provider_quota", faux)
    monkeypatch.setattr(e, "SURFACES_REELLES", ())  # LOT 2 : ce test mesure les seuls fournisseurs API
    pression, illisibles = e._quota_pressure()
    assert illisibles == 1
    assert abs(pression - 1 / (len(tier) - 1)) < 1e-9


def test_gouverneur_dit_incertain_et_n_emet_rien(monkeypatch):
    e = _econome()
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_token_monitor", None)
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_provider_quota", None)
    r = e.govern_budget(daily_budget=5.0, emit=True)
    assert r["cost_usd_today"] is None and r["quota_pressure"] is None
    assert r["recommendation"] == "INCERTAIN"
    assert r["cortisol_emitted"] is False
    assert r["mesure"] == {"cout": "ILLISIBLE", "quota": "ILLISIBLE", "fournisseurs_illisibles": len(e.CLOUD_TIER0)}
