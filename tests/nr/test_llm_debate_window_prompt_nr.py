# -*- coding: utf-8 -*-
"""NR - llm_debate.html demande le jeton par window.prompt, pas par le parametre `prompt` (revue du 13/11).

Dans askProvider(panelId, provider, prompt), le repli de saisie appelait `prompt(...)` : le parametre (la question,
une chaine) masquait la fonction. Onglet neuf sans jeton : TypeError avant tout appel, les trois panneaux en erreur
(contradicteur, job_0f65fee00eea). Test fourni par le contradicteur : rouge avant la correction, vert apres.
"""
import re
from pathlib import Path

PAGE = Path(__file__).resolve().parents[2] / "app" / "web_hub" / "llm_debate.html"


def test_llm_debate_la_saisie_du_jeton_appelle_window_prompt():
    src = PAGE.read_text(encoding="utf-8")
    corps = src[src.index("async function askProvider("):src.index("function lancerDebat(")]
    assert 'window.prompt("Jeton du hub' in corps
    assert not re.search(r"(?<![.\w])prompt\(", corps), "appel nu a prompt( : le parametre masque window.prompt"
