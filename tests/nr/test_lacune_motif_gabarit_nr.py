# -*- coding: utf-8 -*-
"""NR rejeu v22 06/12 (job_814cb6ea6dc3) : le redacteur recopiait l'EXEMPLE de la consigne -- `(recherche: motif dans
app/,tools/)` -- et l'organe cherchait le mot « motif » (4 182 occurrences, recherche tronquee). Un motif de GABARIT
(motif, m1, m2, mot, terme...) n'est pas une recherche declaree : la lacune est dite non instrumentee, sans balayage ;
la consigne demande des identifiants techniques PRECIS."""
from nokido_agent.app import forge_watch_agent as W

CORPS = ("## GAPS\n- [UNKNOWN] pas de moteur OPTO (recherche: motif dans app/,tools/)\n"
         "- [UNKNOWN] pas de PIE (recherche: m1; m2 dans app/)\n## MINIMAL_EXPERIMENT\n- x\n")


def test_motif_de_gabarit_non_recherche(tmp_path, monkeypatch):
    appels = []
    monkeypatch.setattr(W, "_rechercher_lacune", lambda *a, **k: appels.append(a) or {"occurrences": [], "fichiers": 0})
    v = W.verifier_lacunes(CORPS, racine=tmp_path, juge_fn=lambda p, meta=None: "[]", code_head="abc")
    assert appels == [] and v["gardees"] == 0, v
    assert v["corps"].count("motif de gabarit") == 2, v["corps"]


def test_consigne_sans_terme_recherchable():
    # rejeu v22 (job_1a3eb4351230) : lacune « optoprime; trace_autodiff » GARDEE sur 2 occurrences... celles de
    # l'EXEMPLE de cette consigne (a6c4c27f0) : l'organe lisait son propre vocabulaire. L'exemple n'a que des
    # identifiants de gabarit, eux-memes ecartes de toute recherche.
    import inspect
    import re
    src = inspect.getsource(W.candidat_depuis_brouillon)
    ex = re.search(r"par ex\. `([^`]+)`", src)
    assert ex, "exemple de recherche absent"
    assert all(t.strip().lower() in W._MOTIFS_GABARIT for t in ex.group(1).split(";")), ex.group(1)


def test_consigne_exige_identifiants_precis():
    import inspect
    src = inspect.getsource(W.candidat_depuis_brouillon)
    assert "recherche: motif dans" not in src and "identifiants techniques" in src
