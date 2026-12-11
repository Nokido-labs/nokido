"""NR — Plancher de salience par gravite sur la voie haute de l'amygdale."""

from unittest.mock import patch

from nokido_agent.app import forge_amygdala as am
from nokido_agent.app import forge_critical_events as ce


def test_plancher_high_salience_brute_nulle(monkeypatch):
    monkeypatch.setattr(am, "_HABITUATION", {})
    publies = []
    monkeypatch.setattr(am, "publish", lambda v, floor=0.4, source="amygdala": publies.append((v, floor)) or True)

    v, released = am.appraise_and_publish(
        "algedonic:delivery_integrity high {}",
        floor=0.6,
        source="critical_events",
        plancher_salience=ce._plancher_par_gravite("high"),
    )
    assert released is True
    assert v.salience == 0.6
    assert publies[0][0].salience == 0.6


def test_plancher_critical_a_un(monkeypatch):
    monkeypatch.setattr(am, "_HABITUATION", {})
    monkeypatch.setattr(am, "publish", lambda v, floor=0.4, source="amygdala": True)

    for grav in ("critical", "fatal", "emergency"):
        v, released = am.appraise_and_publish(
            f"incident {grav} {{}}",
            floor=0.6,
            source="critical_events",
            plancher_salience=ce._plancher_par_gravite(grav),
        )
        assert released is True
        assert v.salience == 1.0


def test_warning_reste_a_salience_brute(monkeypatch):
    monkeypatch.setattr(am, "_HABITUATION", {})
    monkeypatch.setattr(am, "publish", lambda v, floor=0.4, source="amygdala": v.salience >= floor)

    plancher = ce._plancher_par_gravite("warning")
    assert plancher is None

    brut = am.appraise("cli_present warning {}")
    v, released = am.appraise_and_publish(
        "cli_present warning {}",
        floor=0.6,
        source="critical_events",
        plancher_salience=plancher,
    )
    assert v.salience == brut.salience
    assert released is (brut.salience >= 0.6)


def test_habituation_apres_plancher_sur_high_repete(monkeypatch):
    monkeypatch.setattr(am, "_HABITUATION", {})
    monkeypatch.setattr(am, "publish", lambda v, floor=0.4, source="amygdala": v.salience >= floor)

    plancher = ce._plancher_par_gravite("high")
    v1, r1 = am.appraise_and_publish(
        "algedonic:delivery_integrity high {}",
        floor=0.6,
        source="critical_events",
        habituation="algedonic:delivery_integrity|high",
        plancher_salience=plancher,
    )
    v2, r2 = am.appraise_and_publish(
        "algedonic:delivery_integrity high {}",
        floor=0.6,
        source="critical_events",
        habituation="algedonic:delivery_integrity|high",
        plancher_salience=plancher,
    )
    assert v1.salience == 0.6 and r1 is True
    assert v2.salience == 0.3 and r2 is False


def test_voie_haute_passe_plancher_selon_gravite():
    with patch("nokido_agent.app.forge_amygdala.appraise_and_publish") as mock_ap, \
         patch.object(ce, "_cle_habituation", return_value="k|high"):
        ce._voie_haute_amygdale("k", "high", {"a": 1}, row_id=42)
        mock_ap.assert_called_once()
        assert mock_ap.call_args.kwargs["plancher_salience"] == 0.6
        assert mock_ap.call_args.kwargs["floor"] == 0.6
