"""NR 06/12 (5e critique ChatGPT, item 4 : « besoin_ref durable dans agent_chain_context.global_vars + job_id a
debuter_enquete »).

_veille_par_organe connaissait la cle de la lacune mais ne la passait pas a create_job : le lien besoin -> veille ne
vivait que dans le journal de la soif et l'historique de la lacune, jamais dans la chaine que le worker execute.
debuter_enquete ne recevait pas le job : la lacune EN_ENQUETE ne disait pas QUELLE veille l'instruisait.
"""
from __future__ import annotations

import json

from nokido_agent.app import forge_epistemic_veille as ev
from nokido_agent.app import forge_watch_agent as W
from nokido_agent.tools import forge_epistemic_daemon as d


def test_create_job_seme_besoin_ref_dans_le_contexte(monkeypatch):
    ecrits = []

    class _Conn:
        def execute(self, sql, params=()):
            ecrits.append((sql, params))

    import nokido_agent.app.forge_db_path as dbp
    monkeypatch.setattr(dbp, "write_retry", lambda fn: fn(_Conn()))
    monkeypatch.setattr(W, "verifier_gate_digestion", lambda *a, **k: (True, ""))
    monkeypatch.setattr(W, "_reveiller_consommateur", lambda: None)
    monkeypatch.setattr(W, "_broadcast", lambda evt: None, raising=False)
    W.create_job("torpeur", urls=["https://pmc.example/torpeur"], besoin_ref="lacune:65c1558194da06de")
    ctx = [json.loads(p[1]) for s, p in ecrits if "agent_chain_context" in s]
    assert ctx and ctx[0].get("besoin_ref") == "lacune:65c1558194da06de", ctx


def test_veille_par_organe_relie_besoin_et_job(monkeypatch):
    appels, enquetes = [], []
    monkeypatch.setattr(W, "create_job", lambda **kw: appels.append(kw) or "wj_nr_besoin")
    monkeypatch.setattr(d.ev, "debuter_enquete", lambda cle, trait, job_id=None: enquetes.append((cle, trait, job_id)))
    r = d._veille_par_organe("torpeur metabolisme", cle="65c1558194da06de")
    assert r["ok"] and r["job_id"] == "wj_nr_besoin", r
    assert appels and appels[0].get("besoin_ref") == "lacune:65c1558194da06de", appels
    assert enquetes == [("65c1558194da06de", "veille", "wj_nr_besoin")], enquetes


def test_debuter_enquete_garde_le_job(monkeypatch):
    registre = {"k1": {"etat": "OUVERTE", "historique": []}}
    monkeypatch.setattr(ev, "lire_lacunes", lambda: registre)
    monkeypatch.setattr(ev, "_ecrire_lacunes", lambda dd: None)
    r = ev.debuter_enquete("k1", "veille", job_id="wj_42")
    assert r["ok"] and registre["k1"].get("job_id") == "wj_42", registre
