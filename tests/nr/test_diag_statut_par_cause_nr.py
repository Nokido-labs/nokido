# -*- coding: utf-8 -*-
"""NR (owner 08/12) : /dashboard/diag donne un statut par CAUSE, et seul l'inexplique alerte le corps.

Defaut : STATUS classait par age du pouls seul ; 33 lignes DEAD dont une majorite d'arrets voulus ou de
sommeils. Faits FACTICES, aucun service reel sonde.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tests" / "nr")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app.web_hub import diag_causes as dc  # noqa: E402

JOUR = 90_000


def _hb(age, **extra):
    return {"age_s": age, "status": "DEAD" if age >= 86400 else "STALE", **extra}


def _fait(**extra):
    return {"service": "NokidoX", "disabled": False, **extra}


def _statut(nom, age, faits, **extra):
    return dc.classer_statut(nom, _hb(age, **extra), faits)


def test_a_disabled_est_desactive_pas_rouge():
    s = _statut("x", JOUR, {"x": _fait(disabled=True)})
    assert (s["statut"], s["rouge"], s["escalade"]) == ("DÉSACTIVÉ", False, False), s


def test_sommeil_prime_sur_code_de_sortie_et_dependance_eteinte():
    s = _statut("x", JOUR, {"x": _fait(statut="sleeping", crash="last_exit_code=1", dep_bloquee="port 1")})
    assert s["statut"] == "ENDORMI", s


def test_panne_d_organe_alerte_l_owner_sans_cortisol(monkeypatch, tmp_path):
    from nokido_agent.app import forge_critical_events as ce
    from nokido_agent.app import forge_endocrine as endo
    from tools import forge_organ_pulse as op

    hormones, alertes = [], []
    monkeypatch.setattr(op, "PULSE_LOG", tmp_path / "pulse.jsonl")
    monkeypatch.setattr(op, "ESCALADE_ETAT", tmp_path / "escalade.json")
    monkeypatch.setattr(endo, "release", lambda *a, **k: hormones.append(a))
    monkeypatch.setattr(ce, "persist", lambda *a, **k: 1)
    monkeypatch.setattr(ce, "alerter_owner", lambda *a, **k: alertes.append(a) or "ok")
    op._alert({"verdict": op.EMBOLIE, "embolies": ["organes_en_panne"], "warns": [], "points": {}})
    assert alertes and not hormones, (alertes, hormones)


def test_b_sleeping_est_endormi():
    s = _statut("x", JOUR, {"x": _fait(statut="sleeping")})
    assert (s["statut"], s["rouge"], s["escalade"]) == ("ENDORMI", False, False), s


def test_c_pouls_sans_service_est_orphelin_et_nomme_son_emetteur():
    info = _hb(JOUR, content_preview='{"pid": 18944, "agent": "*"}')
    s = dc.classer_statut("essai", info, {"autre": _fait()})
    assert s["statut"] == "ORPHELIN" and not s["rouge"], s
    texte = dc.formater_cause(s["cause"])
    assert "sandbox/essai.heartbeat" in texte and "18944" in texte, texte


def test_c_bis_registre_illisible_n_affirme_pas_orphelin():
    s = _statut("essai", JOUR, {})
    assert s["statut"] == "PÉRIMÉ" and s["rouge"], s


def test_d_stale_23h_a_une_cause_jamais_vivant():
    s = _statut("x", 23 * 3600, {"x": _fait(statut="stopped")})
    assert s["statut"] == "PÉRIMÉ" and s["escalade"], s
    assert "vivant" not in dc.formater_cause(s["cause"]), s
    assert "cadence INCONNUE" in dc.formater_cause(s["cause"]), s


def test_e_cyclique_dans_sa_cadence_vivant_hors_cadence_escalade():
    faits = {"x": _fait(cycle_s=43200, statut="running")}
    dedans = _statut("x", 23 * 3600, faits)
    assert (dedans["statut"], dedans["escalade"]) == ("VIVANT", False), dedans
    dehors = _statut("x", 3 * 43200 + 60, faits)
    assert dehors["statut"] == "PÉRIMÉ" and dehors["escalade"], dehors
    assert "en retard" in dehors["cause"]["detail"], dehors


def test_crash_et_dependance_un_pouls_frais_n_est_pas_accuse_d_un_vieux_code():
    assert _statut("x", 10, {"x": _fait(crash="last_exit_code=1", statut="running")})["statut"] == "VIVANT"
    assert _statut("x", 10, {"x": _fait(crash="last_exit_code=1", statut="stopped")})["statut"] == "MORT"
    assert _statut("x", JOUR, {"x": _fait(crash="last_exit_code=1")})["statut"] == "MORT"
    assert _statut("x", JOUR, {"x": _fait(dep_bloquee="port 1")})["statut"] == "BLOQUÉ"


def test_f_page_stale_critical_ne_compte_que_l_inexplique(monkeypatch):
    from app.web_hub import dashboard_diag_htmx as diag

    hbs = {n: _hb(23 * 3600, critical=True) for n in ("embed_auto_trigger", "dort", "inexplique")}
    monkeypatch.setattr(diag, "_diagnose", lambda: {
        "total": 3, "counts": {}, "critical_dead": [], "stale_critical": list(hbs),
        "heartbeats": hbs, "timestamp": "t"})
    monkeypatch.setattr(diag, "_faits", lambda: {
        "embedautotrigger": _fait(disabled=True),
        "dort": _fait(statut="sleeping"),
        "inexplique": _fait(statut="stopped")})
    html = diag._diag_partial()
    assert "STALE CRITICAL: inexplique" in html
    assert "STALE CRITICAL: embed_auto_trigger" not in html
    assert "STALE CRITICAL: dort" not in html
    lignes = html.split("<tr")
    for nom, statut in (("embed_auto_trigger", "DÉSACTIVÉ"), ("dort", "ENDORMI"), ("inexplique", "PÉRIMÉ")):
        ligne = [x for x in lignes if f">{nom}<" in x]
        assert len(ligne) == 1 and f">{statut}<" in ligne[0], (nom, ligne)
    assert "vivant :" not in html


def test_un_port_n_est_sonde_qu_une_fois_par_passage(monkeypatch):
    """23/12 : 1 sonde par service ET par alias, port muet a chaque fois : /diag depassait le delai de la Suite pure."""
    def service(nom, deps):
        return {"service": nom, "deps": deps, "source_dep": "services.toml:1"}

    a, b = service("A", [7001, 7002]), service("B", [7001])
    monkeypatch.setattr(dc, "_lire_services", lambda: {"a": a, "aliasa": a, "b": b, "c": service("C", [7003])})
    monkeypatch.setattr(dc, "_statuts_superviseur", dict)
    monkeypatch.setattr(dc, "_intention_fraiche", lambda port: False)
    vus = []
    monkeypatch.setattr(dc, "_port_ouvert", lambda port: vus.append(port) or port == 7003)
    faits = dc.collecter_faits()
    assert sorted(vus) == [7001, 7003]
    assert all("7001" in faits[cle]["dep_bloquee"] for cle in ("a", "aliasa", "b"))
    assert "dep_bloquee" not in faits["c"]
    dc.collecter_faits()  # passage suivant : re-mesure, aucun etat perime garde
    assert sorted(vus) == [7001, 7001, 7003, 7003]


def test_pouls_illisible_n_est_pas_vivant():
    s = dc.classer_statut("x", {"error": "acces refuse"}, {"x": _fait()})
    assert s["statut"] == "PÉRIMÉ" and "acces refuse" in s["cause"]["detail"], s


def test_g_seul_l_inexplique_produit_un_signe_escalade():
    from tools import forge_organ_pulse as op

    faits = {"off": _fait(disabled=True), "dort": _fait(statut="sleeping"),
             "mort": _fait(crash="last_exit_code=1")}
    calmes = {"off": _hb(JOUR), "dort": _hb(JOUR)}
    assert dc.pannes(calmes, faits) == []
    liste = dc.pannes({**calmes, "mort": _hb(JOUR)}, faits)
    assert [p["organe"] for p in liste] == ["mort"] and "last_exit_code=1" in liste[0]["preuve"], liste

    assert op.signe_organes_en_panne(calmes, faits)[0] == op.CLEAR
    statut, detail = op.signe_organes_en_panne({"mort": _hb(JOUR)}, faits)
    assert statut == op.EMBOLIE and "mort" in detail and "last_exit_code=1" in detail
    assert "organes_en_panne" in dict(op.CHECKS)
    assert op.doit_escalader(["organes_en_panne"], None, 0.0)[0] is True


def test_g_bis_perime_sans_service_ni_registre_ne_passe_pas_pour_sain():
    from tools import forge_organ_pulse as op

    assert op.signe_organes_en_panne({"x": _hb(JOUR)}, {})[0] == op.WARN


def test_demon_epistemique_ne_dit_pas_cense_tourner_un_endormi(monkeypatch):
    import forge_health_diagnostic as hd
    from test_keeper_organe_nr import _audit

    monkeypatch.setattr(dc, "collecter_faits", lambda: {
        "chainexecutor": _fait(statut="sleeping"), "vraimuet": _fait(statut="stopped")})
    muet = {"present": True, "alive": False, "age_s": JOUR, "declare": False, "eteint_par_decision": None}
    _s, gaps = hd.compute_score_and_gaps(_audit({"chain_executor": dict(muet), "vrai_muet": dict(muet)}))
    censes = [g for g in gaps if "CENSES TOURNER" in g]
    assert censes and "vrai_muet" in censes[0] and "chain_executor" not in censes[0], gaps
