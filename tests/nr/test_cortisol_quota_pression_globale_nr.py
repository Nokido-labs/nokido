"""NR (08/12, choix owner « Pression globale ») : CORTISOL_QUOTA_CLOUD = pression GLOBALE, pas le pire fournisseur.

Mesure job_d53a91687e25 : CORTISOL_QUOTA_CLOUD 0,995 alors que l'econome (cout/budget) rendait 0,156 « normal ».
Emetteur : tools/forge_quota_alert_daemon.check_and_alert, level = max(pct_max) -- UN fournisseur a sec (gemini_cli,
exclu par decision jusqu'au 13/12) mettait tout le corps en stress cloud (routeur, gate, throttle des spawns >= 0,85)
et le flux phenomenal disait « tendu, en alerte » en boucle.
Instantane job_40ed0c3a961e : 3 fournisseurs mesures, 8 paid_api etat INCONNU sans pct_max (comptes 0 = sains).

Contrat :
- moyenne de min(pct_max, 1) sur les fournisseurs MESURES et NON EXCLUS ;
- INCONNU (pas de pct_max) n'est jamais compte sain (UNKNOWN != NO) ; aucun mesure -> level None, aucune emission ;
- exclusion datee (DISABLED_BY_POLICY) hors du calcul ;
- le pire fournisseur reste nomme dans le detail.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT.parent), str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

import forge_quota_alert_daemon as qad  # noqa: E402


def _mesure(nom, pct):
    return {"provider": nom, "tier": "subscription_quota", "etat": "EPUISE" if pct >= 1 else "DISPONIBLE",
            "pct_max": pct}


def _inconnu(nom):
    return {"provider": nom, "tier": "paid_api", "etat": "INCONNU", "pct_calls": 0.0, "reason": "no quota set"}


# (exclusion injectee par test : lambda provider -> date ISO ou None)


def test_un_fournisseur_a_sec_ne_sature_pas_le_corps():
    reps = [_mesure("claude_agent_sdk", 0.0), _mesure("claude_cli", 0.1), _mesure("autre", 1.8)]
    r = qad.pression_cloud_globale(reps, exclu=lambda _p: None)
    assert r["level"] == pytest.approx((0.0 + 0.1 + 1.0) / 3)
    assert r["level"] < 0.8
    assert r["pire"] == "autre"


def test_exclusion_datee_hors_calcul():
    reps = [_mesure("claude_agent_sdk", 0.0), _mesure("gemini_cli", 1.8)]
    r = qad.pression_cloud_globale(reps, exclu=lambda p: "2026-12-13" if p == "gemini_cli" else None)
    assert r["level"] == 0.0
    assert "gemini_cli" in r["exclus"]


def test_inconnu_jamais_compte_sain():
    reps = [_mesure("a", 0.9), _mesure("b", 0.9)] + [_inconnu(f"paid{i}") for i in range(8)]
    r = qad.pression_cloud_globale(reps, exclu=lambda _p: None)
    assert r["level"] == pytest.approx(0.9), "les INCONNU diluaient la pression vers le sain"
    assert len(r["inconnus"]) == 8


def test_rien_de_mesure_rend_unknown():
    r = qad.pression_cloud_globale([_inconnu("x"), _inconnu("y")], exclu=lambda _p: None)
    assert r["level"] is None


def _brancher(monkeypatch, reps):
    import nokido_agent.app.forge_provider_quota as fpq
    import nokido_agent.app.forge_endocrine as fe
    emis = []
    monkeypatch.setattr(fpq, "all_quota_report", lambda: reps)
    monkeypatch.setattr(fe, "release", lambda h, **kw: emis.append((h, kw)))
    monkeypatch.setattr(qad, "_send_mailbox", lambda _m: True)
    monkeypatch.setattr(qad, "_load_alerted", lambda: set())
    monkeypatch.setattr(qad, "_save_alerted", lambda _a: None)
    monkeypatch.setattr(qad, "_exclusion_datee", lambda _p: None)
    return emis


def test_check_and_alert_pas_de_cortisol_pour_un_seul_fournisseur(monkeypatch):
    emis = _brancher(monkeypatch, [_mesure("claude_agent_sdk", 0.0), _mesure("claude_cli", 6.5)]
                     + [_inconnu(f"paid{i}") for i in range(8)])
    qad.check_and_alert()
    assert not [e for e in emis if e[0] == "CORTISOL_QUOTA_CLOUD"], emis


def test_check_and_alert_cortisol_si_saturation_globale(monkeypatch):
    emis = _brancher(monkeypatch, [_mesure("a", 0.95), _mesure("b", 1.4)])
    qad.check_and_alert()
    c = [kw for h, kw in emis if h == "CORTISOL_QUOTA_CLOUD"]
    assert c and c[0]["level"] == pytest.approx((0.95 + 1.0) / 2)
    assert "b" in c[0]["reason"]
