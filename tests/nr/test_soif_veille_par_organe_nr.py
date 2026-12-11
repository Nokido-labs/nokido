# -*- coding: utf-8 -*-
"""06/12 (5e critique ChatGPT, ordre 1 ; mesure job_6743d5addb88) : AUTO_VEILLE arme depuis le 05/12 22:39, les voies
INTENTION et REPLI EXTERNE de la soif lancaient ev.veille_on_gap -> research_agent, HORS de l'organe de veille (19
« veille lancee » sans job). La voie des pistes passait deja par create_job (37 watch_jobs SOIF). Les trois voies
passent desormais par le workflow officiel ; l'issue dit DEPOSEE (REQUESTED), jamais REUSSIE."""
import inspect

from nokido_agent.tools import forge_epistemic_daemon as D


def test_veille_par_organe_passe_par_create_job_et_dit_le_besoin(monkeypatch):
    vus, enquetes = [], []
    monkeypatch.setattr(D, "_creer_veille_soif", lambda theme, urls=None, **kw: vus.append(theme) or "wj_test")
    monkeypatch.setattr(D.ev, "debuter_enquete", lambda cle, nature, job_id=None: enquetes.append((cle, nature)))
    spec = D._veille_par_organe("keep_alive ollama", "cle_lacune")
    assert vus == ["keep_alive ollama"] and enquetes == [("cle_lacune", "veille")]
    assert spec == {"ok": True, "job_id": "wj_test", "besoin_ref": "cle_lacune"}
    issue = D._issue_veille(spec)
    assert issue.startswith("DEPOSEE") and "wj_test" in issue and "cle_lacune" in issue and "REUSSIE" not in issue


def test_refus_de_create_job_dit_echec(monkeypatch):
    def refus(theme, urls=None):
        raise ValueError("ingere_non_digere")
    monkeypatch.setattr(D, "_creer_veille_soif", refus)
    spec = D._veille_par_organe("x", None)
    assert spec["ok"] is False and D._issue_veille(spec).startswith("ECHEC") and "ingere_non_digere" in spec["error"]


def test_cycle_ne_lance_plus_research_agent_hors_organe():
    src = inspect.getsource(D)
    assert "ev.veille_on_gap(" not in src, "une voie de la soif contourne encore l'organe de veille"
    assert src.count("_veille_par_organe(") >= 3  # definition + voie intention + repli externe
