"""LOT 5 : admission par slot. L'inconnu ne fabrique ni admission ni refus ; le 2e slot AGY exige une mesure."""
from nokido_agent.app import forge_quota_tracker as qt


def _conso(ok=True, appels=3):
    return lambda *a, **k: {"ok": ok, "appels": appels, "cout_usd": "UNKNOWN"}


def test_quota_atteint_refuse(monkeypatch):
    monkeypatch.setattr(qt, "consommation_slot", _conso())
    r = qt.admission_slot("AGY", etat_quota="quota_reached", plafond_appels=10)
    assert r["etat"] == "REFUSE" and r["second_slot_soutenable"] is False


def test_inconnu_n_est_pas_admis(monkeypatch):
    monkeypatch.setattr(qt, "consommation_slot", _conso())
    r = qt.admission_slot("AGY", etat_quota="inconnu", plafond_appels=10)
    assert r["etat"] == "INCONNU" and r["second_slot_soutenable"] == "UNKNOWN"


def test_conso_illisible_inconnu(monkeypatch):
    monkeypatch.setattr(qt, "consommation_slot", _conso(ok=False))
    r = qt.admission_slot("AGY", etat_quota="ok", plafond_appels=10)
    assert r["etat"] == "INCONNU"


def test_sans_plafond_second_slot_inconnu(monkeypatch):
    monkeypatch.setattr(qt, "consommation_slot", _conso())
    r = qt.admission_slot("AGY", etat_quota="ok")
    assert r["etat"] == "ADMIS" and r["second_slot_soutenable"] == "UNKNOWN"


def test_second_slot_mesure(monkeypatch):
    monkeypatch.setattr(qt, "consommation_slot", _conso(appels=3))
    assert qt.admission_slot("AGY", etat_quota="ok", plafond_appels=10)["second_slot_soutenable"] is True
    monkeypatch.setattr(qt, "consommation_slot", _conso(appels=9))
    assert qt.admission_slot("AGY", etat_quota="ok", plafond_appels=10)["second_slot_soutenable"] is False
