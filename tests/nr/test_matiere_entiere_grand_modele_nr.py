# -*- coding: utf-8 -*-
"""NR rejeu v22 06/12 (job_814cb6ea6dc3) + owner 04/12 « digestion INTEGRALE, jamais d'extrait tronque » : 17
fragments sur 25 jamais montres au redacteur, plafond 12 000 car. herite des petits modeles locaux. La redaction et
les jurys sont des GRANDS modeles (128k a 1M de contexte) et la matiere est deja bornee par le tri : un brouillon de
40 000 car. de matiere est montre ENTIER."""
from nokido_agent.app import forge_watch_agent as W


def test_brouillon_de_40k_montre_entier():
    frag = "".join("[E%d 0123abcd https://a.org/%d] %s\n" % (i, i, "x" * 780) for i in range(1, 51))
    br = "# Brouillon pipeline B -- t\nveille wj_ab12cd34ef\n## 0. MATIERE\n" + frag + "## 1. PATTERNS\n- m\n"
    assert len(W._matiere_brouillon(br)) >= 40000
    c = W.couverture_matiere(br, "x (preuve: E1)")
    assert c["vus"] == 50 and not c["non_vus"] and not c["partiels"], c
