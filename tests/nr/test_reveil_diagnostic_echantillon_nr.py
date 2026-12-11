"""NR 11/12 : reveil journalise, `--routes` de diagnostic, echantillon declare de /docs.

Sans service, sans navigateur, sans reseau.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from app.web_hub.service_intention import ServiceIntentionManager  # noqa: E402
import forge_ui_campaign as U  # noqa: E402


class _H:
    t = 1000.0

    def __call__(self):
        return self.t


def _mgr(tmp_path, wake):
    return ServiceIntentionManager(
        services_toml_path=ROOT / "proxy_deno" / "core" / "services.toml",
        sandbox_dir=tmp_path / "sb", now_fn=_H(), probe_fn=lambda s: False,
        wake_fn=wake, sleep_fn=lambda s: {"ok": True},
        external_holders_fn=lambda s: [], async_wake=False)


def test_refus_journalise_efface_et_retente(tmp_path, caplog):
    appels = []

    def wake(s):
        appels.append(s)
        return {"ok": False, "error": "ensure_refuse"}

    m = _mgr(tmp_path, wake)
    with caplog.at_level(logging.INFO, logger="nokido.hub.service_intention"):
        m.declare_intention("graph", "page")
        assert "graph" not in m._last_wake_ts  # efface : la coalescence ne bloque pas
        m.heartbeat_intention("graph", "page")  # meme instant : retente
    assert len(appels) == 2
    avert = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert avert and "ensure_refuse" in avert[0].getMessage() and "graph" in avert[0].getMessage()
    assert m.get_service_state("graph")["last_wake_error"] == "ensure_refuse"


def test_exception_et_succes(tmp_path, caplog):
    def boom(s):
        raise KeyError("x")

    m = _mgr(tmp_path, boom)
    m.declare_intention("graph", "page")
    assert m.get_service_state("graph")["last_wake_error"] == "exception:KeyError"
    m._wake = lambda s: {"ok": True}
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="nokido.hub.service_intention"):
        m._run_wake_safe("graph")
    assert m.get_service_state("graph")["last_wake_error"] is None
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert any("ok" in r.getMessage() for r in caplog.records)


def test_intention_non_interceptee_close_reste_interceptee():
    assert U.est_ecriture_sure("POST", "/api/services/intention/open")
    assert U.est_ecriture_sure("POST", "/api/services/intention/heartbeat")
    assert not U.est_ecriture_sure("POST", "/api/services/intention/close")


def test_routes_diagnostic():
    connues = ["/graph/", "/docs", "/x"]
    assert U.lire_routes_diagnostic(["--routes", "/graph/,/docs"], connues) == ["/graph/", "/docs"]
    assert U.lire_routes_diagnostic(["--clicks"], connues) is None
    try:
        U.lire_routes_diagnostic(["--routes=/graph/,/nope"], connues)
    except ValueError as e:
        assert "/nope" in str(e)
    else:
        raise AssertionError("route inconnue acceptee")


def test_diagnostic_n_ecrit_jamais_le_rapport_officiel_et_jamais_vert():
    out = Path("/x/ui_campaign")
    assert U.sortie_campagne(out, True) == out / "diagnostic"
    assert U.sortie_campagne(out, False) == out
    v = U.verdict_diagnostic()
    assert v["verdict"] == "DIAGNOSTIC" and v["rc"] == 2 and v["verdict"] != "CONFORME"


def _docs(n_copier, n_deplier, n_autres):
    b = [{"text": "", "classes": "copy-to-clipboard"} for _ in range(n_copier)]
    b += [{"text": "", "classes": "opblock-summary-control"} for _ in range(n_deplier)]
    b += [{"text": "Authorize", "classes": "btn"} for _ in range(n_autres)]
    return b


def test_echantillon_reparti_compte_et_dit():
    btns = _docs(50, 100, 3)
    hors, resume = U.plan_echantillon("/docs", btns)
    par = {r["type"]: r for r in resume}
    assert par["copier le chemin"]["sur"] == 50 and par["copier le chemin"]["cliques_max"] == 20
    assert par["deplier"]["sur"] == 100 and par["deplier"]["cliques_max"] == 20
    assert par["autres"]["sur"] == 3 and par["autres"]["cliques_max"] == 3
    assert par["deplier"]["dit"] == "/docs : 20 sur 100 (deplier)"
    gardes_dep = [p for p in range(50, 150) if p not in hors]
    assert len(gardes_dep) == 20 and gardes_dep[0] == 50 and gardes_dep[-1] == 149  # debut ET fin
    assert gardes_dep != list(range(50, 70))
    assert len(hors) == 30 + 80
    assert U.MOTIF_HORS_ECHANTILLON == "hors echantillon declare"


def test_route_hors_table_tous_cliques():
    hors, resume = U.plan_echantillon("/graph/", _docs(50, 100, 3))
    assert hors == set() and resume == []
    assert list(U.ECHANTILLONS_DECLARES) == ["/docs"]
