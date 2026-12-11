"""NR 26/11 lot 3 : should_skip lit capacite_observee FRAICHE d'abord, puis l'usage compte ; PERIMEE/INCONNU nommes."""
import importlib
import sys
import types


def _pq():
    return importlib.import_module("forge_provider_quota")


def _faux_tracker(monkeypatch, etat, restant=None):
    m = types.ModuleType("forge_quota_tracker")

    def capacite_observee(p, maintenant=None):
        c = {"etat": "INCONNU"} if restant is None else {"etat": "CONNU", "valeur": restant}
        return {"provider": p, "etat": etat, "compteurs": {"restant_requetes": c}}

    m.capacite_observee = capacite_observee
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_quota_tracker", m)


def _compte(monkeypatch, pq, pct):
    monkeypatch.setattr(pq, "quota_status", lambda p: {
        "ok": pct < 1, "etat": "DISPONIBLE" if pct < 1 else "EPUISE", "pct_max": pct})


def test_fraiche_epuisee_prime_sur_le_compte(monkeypatch):
    pq = _pq()
    _faux_tracker(monkeypatch, "FRAICHE", 0)
    _compte(monkeypatch, pq, 0.0)
    assert pq.should_skip("x") is True and pq.etat_quota("x") == "EPUISE"


def test_fraiche_disponible_prime_sur_le_compte(monkeypatch):
    pq = _pq()
    _faux_tracker(monkeypatch, "FRAICHE", 50)
    _compte(monkeypatch, pq, 1.5)
    assert pq.should_skip("x") is False and pq.etat_quota("x") == "DISPONIBLE"


def test_perimee_retombe_sur_le_compte_et_se_nomme(monkeypatch):
    pq = _pq()
    _faux_tracker(monkeypatch, "PERIMEE", 0)
    _compte(monkeypatch, pq, 1.2)
    assert pq.should_skip("x") is True
    assert pq.lecteur_capacite("x")["capacite"] == "PERIMEE"


def test_inconnu_retombe_sur_le_compte_et_se_nomme(monkeypatch):
    pq = _pq()
    _faux_tracker(monkeypatch, "INCONNU")
    _compte(monkeypatch, pq, 0.1)
    r = pq.lecteur_capacite("x")
    assert r["capacite"] == "INCONNU" and r["source"] == "comptee" and pq.should_skip("x") is False


def test_econome_pression_passe_par_etat_quota(monkeypatch):
    e = importlib.import_module("forge_econome")
    faux = types.ModuleType("forge_provider_quota")
    tier = list(e.CLOUD_TIER0)
    faux.etat_quota = lambda p: {tier[0]: "EPUISE", tier[1]: "INCONNU"}.get(p, "DISPONIBLE")
    faux.should_skip = lambda p: False
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_provider_quota", faux)
    # Reconciliation LOT 2 : ce test isole la lecture des fournisseurs API via etat_quota ; les surfaces
    # reelles (sans mesure => INCONNU, comptees illisibles) sont couvertes par test_econome_surfaces_reelles_nr.
    monkeypatch.setattr(e, "SURFACES_REELLES", ())
    pression, ill = e._quota_pressure()
    assert ill == 1 and abs(pression - 1 / (len(tier) - 1)) < 1e-9
