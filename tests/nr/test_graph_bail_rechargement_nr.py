"""NR 11/12 : recharger une page de service a la demande n'eteint plus le service.

Horloge injectee, aucun service reel, aucun reseau.
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from app.web_hub.service_intention import RELEASE_GRACE_S, ServiceIntentionManager  # noqa: E402
import forge_ui_campaign as U  # noqa: E402


class _H:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def _mgr(tmp_path, externals=None):
    h = _H()
    sleeps: list[str] = []
    m = ServiceIntentionManager(
        services_toml_path=ROOT / "proxy_deno" / "core" / "services.toml",
        sandbox_dir=tmp_path / "sb",
        now_fn=h,
        probe_fn=lambda s: True,
        wake_fn=lambda s: {"ok": True},
        sleep_fn=lambda s: (sleeps.append(s), {"ok": True})[1],
        external_holders_fn=lambda s: list((externals or {}).get(s, [])),
        async_wake=False,
    )
    return m, h, sleeps


def test_delai_de_grace_nomme():
    assert RELEASE_GRACE_S == 45.0


def test_fermeture_puis_nouveau_bail_dans_le_delai_jamais_endormi(tmp_path):
    m, h, sleeps = _mgr(tmp_path)
    m.declare_intention("graph", "p1", ttl_s=5.0)
    r = m.release_intention("graph", "p1")
    assert r["slept"] is False and sleeps == []
    h.t += 10
    m.declare_intention("graph", "p2", ttl_s=120.0)
    h.t += 60  # bien au-dela du delai initial
    m.expire_intentions()
    assert sleeps == []


def test_bail_orphelin_expire_respecte_la_fermeture_recente(tmp_path):
    """11/12 16:16:57 : service eteint 5 s apres la derniere page, par l'expiration d'un bail laisse par une page morte."""
    m, h, sleeps = _mgr(tmp_path)
    m.declare_intention("graph", "orpheline", ttl_s=15.0)
    h.t += 10
    m.declare_intention("graph", "page", ttl_s=15.0)
    m.release_intention("graph", "page")
    h.t += 6                                        # l'orpheline expire, la fermeture date de 6 s
    m.expire_intentions()
    assert sleeps == []
    h.t += RELEASE_GRACE_S - 5                      # 46 s apres la fermeture : plus personne, il s'endort
    m.expire_intentions()
    assert sleeps == ["graph"]


def test_bail_expire_sans_fermeture_recente_endort_aussitot(tmp_path):
    m, h, sleeps = _mgr(tmp_path)
    m.declare_intention("graph", "p1", ttl_s=5.0)
    h.t += 6
    m.expire_intentions()
    assert sleeps == ["graph"]


def test_reveil_reussi_rendu_par_ensure_n_est_pas_compte_en_echec(tmp_path):
    """`ensure` rend `success`, jamais `ok` : chaque reveil reussi etait note comme un refus."""
    m, _h, _s = _mgr(tmp_path)
    m._wake = lambda s: {"service": s, "success": True}
    m._run_wake_safe("graph")
    assert "graph" not in m._last_wake_error
    m._wake = lambda s: {"service": s, "success": False, "refus": "refractaire", "detail": "x"}
    m._run_wake_safe("graph")
    assert m._last_wake_error["graph"].startswith("refractaire")


def test_sommeil_volontaire_clot_la_refractaire_du_service_seul(tmp_path, monkeypatch):
    from tools import forge_ensure_service as E
    monkeypatch.setattr(E, "_REVEILS", tmp_path / "reveils.json")
    monkeypatch.setattr(E, "_ram_pct", lambda: 10.0)
    assert E._admission("graph", "running") is None
    assert E._admission("embed", "running") is None
    assert E._admission("graph", "running")["refus"] == "refractaire"   # la garde tient sans sommeil
    E.clore_reveil("graph")
    assert E._admission("graph", "running") is None
    assert E._admission("embed", "running")["refus"] == "refractaire"   # les autres restent proteges


def test_fermeture_sans_retour_endormi_apres_le_delai_pas_avant(tmp_path):
    m, h, sleeps = _mgr(tmp_path)
    m.declare_intention("graph", "p1", ttl_s=5.0)
    m.release_intention("graph", "p1")
    h.t += RELEASE_GRACE_S - 1
    assert m.expire_intentions() == [] and sleeps == []
    h.t += 2
    res = m.expire_intentions()
    assert sleeps == ["graph"]
    assert res and res[0]["service_id"] == "graph" and res[0]["slept"] is True


def test_porteur_externe_jamais_endormi(tmp_path):
    m, h, sleeps = _mgr(tmp_path, externals={"graph": ["wanted:x"]})
    m.declare_intention("graph", "p1", ttl_s=5.0)
    m.release_intention("graph", "p1")
    h.t += 500
    m.expire_intentions()
    assert sleeps == []


def test_service_essentiel_jamais_endormi(tmp_path):
    m, h, sleeps = _mgr(tmp_path)
    m.is_essential = lambda s: True  # type: ignore[method-assign]
    m.declare_intention("graph", "p1", ttl_s=5.0)
    r = m.release_intention("graph", "p1")
    h.t += 500
    m.expire_intentions()
    assert sleeps == [] and r["reason"] == "essential"


# ── campagne : page d'attente ───────────────────────────────────────────────────────────────

def _jouer(etats, plafond=30.0):
    t = {"v": 0.0}
    suite = list(etats)

    async def sonde():
        return suite.pop(0) if len(suite) > 1 else suite[0]

    async def dormir(s):
        t["v"] += s

    return asyncio.run(U.attendre_service_a_la_demande(
        sonde, plafond_s=plafond, pas_s=1.0, horloge=lambda: t["v"], dormir=dormir))


def test_page_d_attente_remplacee_route_jugee():
    r = _jouer([{"available": True}, {"available": True}, None])
    assert r["etat"] == "pret" and r["attendu_s"] > 0


def test_page_d_attente_jamais_remplacee_non_jugee():
    r = _jouer([{"available": True}])
    assert r["etat"] == "non_pret" and r["attendu_s"] <= 30.0
    assert U.MOTIF_SERVICE_PAS_PRET == "service a la demande pas pret"


def test_option_non_installee_pas_d_attente():
    r = _jouer([{"available": False}])
    assert r == {"etat": "non_installe", "attendu_s": 0.0}


def test_pas_de_page_d_attente():
    assert _jouer([None])["etat"] == "absente"
