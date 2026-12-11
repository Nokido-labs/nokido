# -*- coding: utf-8 -*-
"""NR 06/12 (redaction v22 par claude_cli palier L, job_b2eb9b88aed6) : Claude opus-5-5 a redige 5 315 car. ;
forge_agent_proxy.ask coupait toute reponse a MAX_RESPONSE_CHARS (4000) -- la fiche perdait NR et DECISION et le
candidat sortait INCOMPLET deux fois. La borne vise les reponses de specialiste relayees dans un contexte d'agent ;
la sortie d'une TACHE d'organe (ask(consigne_systeme=...), drapeau tache_organe) est l'artefact lui-meme : entiere."""
import inspect

from nokido_agent.app import forge_agent_proxy as fap

LONG = "## PATTERNS\n" + "x" * 5000 + "\n## DECISION\nvaleur: NOUVEAU"


class _P:
    name = "claude_cli"


def test_reponse_de_tache_organe_rendue_entiere(monkeypatch):
    monkeypatch.setattr(fap, "_archive_response", lambda t, n, tid: "ccr_test")
    p = _P()
    coupe = fap._borner_reponse(LONG, p, "claude_cli", "t1")
    assert len(coupe) < len(LONG) and "ccr_test" in coupe  # temoin : hors tache, borne + archive
    p.tache_organe = True
    assert fap._borner_reponse(LONG, p, "claude_cli", "t1") == LONG


def test_ask_passe_par_la_borne():
    assert "_borner_reponse(text, provider, provider_name, tid)" in inspect.getsource(fap.ask)
