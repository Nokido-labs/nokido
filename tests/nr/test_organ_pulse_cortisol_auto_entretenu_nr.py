"""NR 08/12 -- le pouls ne relache plus CORTISOL_FRUSTRATION sur sa PROPRE embolie « cortisol ».

Mesure (logs/organ_pulse.log, 12 derniers verdicts du 07-08/12) : embolies=['cortisol'] seule, verdict apres verdict ;
forge_endocrine.read_full : CORTISOL_FRUSTRATION source=organ_pulse, renew_count=17 depuis 21:20, fresh 1.0.
Boucle : le point « cortisol » (max FRUSTRATION, QUOTA_CLOUD >= 0.9) est une embolie, `_alert` relache alors
FRUSTRATION 0.9, qui maintient le point au-dessus de 0.9 : le capteur mesure l'effet de son propre effecteur (meme
famille que l'auto-empoisonnement du 25-07 et de l'embolie d'absence). Ressenti du corps : valence -0.92 sans blocage.
Un blocage REEL (ram, event_loop, disk...) mele a « cortisol » relache toujours.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))  # 08/12 : rouge SEUL (import nu, garde-pure)
import forge_organ_pulse as op  # noqa: E402


@pytest.fixture
def appels(tmp_path, monkeypatch):
    import nokido_agent.app.forge_critical_events as ce
    import nokido_agent.app.forge_endocrine as en

    vus = {"owner": [], "persist": [], "cortisol": []}
    monkeypatch.setattr(op, "PULSE_LOG", tmp_path / "pulse.jsonl")
    monkeypatch.setattr(op, "ESCALADE_ETAT", tmp_path / "escalade.json")
    monkeypatch.setattr(ce, "alerter_owner", lambda *a, **k: vus["owner"].append(a) or "nouvelle")
    monkeypatch.setattr(ce, "persist", lambda *a, **k: vus["persist"].append(a))
    monkeypatch.setattr(en, "release", lambda *a, **k: vus["cortisol"].append(a))
    return vus


def _pouls(*embolies):
    return {"verdict": op.EMBOLIE, "embolies": list(embolies), "warns": [], "points": {}}


def test_embolie_cortisol_seule_ne_relache_pas_le_cortisol(appels):
    op._alert(_pouls("cortisol"))
    assert appels["cortisol"] == []


def test_cortisol_mele_d_absence_ne_relache_pas(appels):
    op._alert(_pouls("cortisol", "phantom_services"))
    assert appels["cortisol"] == []


def test_blocage_reel_mele_au_cortisol_relache_toujours(appels):
    op._alert(_pouls("cortisol", "ram"))
    assert len(appels["cortisol"]) == 1


# Owner 08/12 : « en dehors du remede il faudra connaitre le symptome ». Retenir le cortisol ne doit pas le rendre
# muet : le point nomme l'hormone dominante, son EMETTEUR et sa RAISON, et la note du pouls les porte.
class _Lecture:
    def __init__(self, source, reason):
        self.source, self.reason = source, reason


def test_le_point_cortisol_nomme_le_symptome(monkeypatch):
    import nokido_agent.app.forge_endocrine as en

    niveaux = {"CORTISOL_FRUSTRATION": 0.5, "CORTISOL_QUOTA_CLOUD": 0.95}
    monkeypatch.setattr(en, "read", lambda h, *a, **k: niveaux.get(h, 0.0))
    monkeypatch.setattr(en, "read_full", lambda h, *a, **k: _Lecture("health_diagnostic", "daily_cost $0.80 / $1.0"))
    statut, detail = op._check_cortisol()
    assert statut == op.EMBOLIE
    assert "CORTISOL_QUOTA_CLOUD" in detail and "health_diagnostic" in detail and "daily_cost" in detail


def test_la_note_du_pouls_porte_le_symptome_quand_le_cortisol_est_retenu(appels):
    p = _pouls("cortisol")
    p["points"] = {"cortisol": {"status": "embolie", "detail": "cortisol=0.95 CORTISOL_QUOTA_CLOUD <- emetteur_x : raison_y"}}
    op._alert(p)
    assert appels["cortisol"] == []
    assert "emetteur_x : raison_y" in op.PULSE_LOG.read_text(encoding="utf-8")
