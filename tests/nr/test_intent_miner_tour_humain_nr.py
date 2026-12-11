# -*- coding: utf-8 -*-
"""NR 06/12 : le mineur d'intentions ignorait les tours owner de ChatGPT.

Les morceaux conv_chatgpt etiquettent l'owner `[humain]` et la reponse `[assistant]`
(mesure job_b276cce5e9cf : {'humain': 1, 'assistant': 5} sur 6 morceaux). `_RE_TOUR_OWNER`
ne connaissait que user|human|user_explicit : 1 180 fils ChatGPT (12/2022 -> 11/2026)
rendaient ZERO intention, sans que rien ne le signale.
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "tools"))
sys.path.insert(0, str(RACINE / "app"))
sys.path.insert(0, str(RACINE))

import forge_intent_miner as M  # noqa: E402


def test_le_tour_humain_de_chatgpt_est_un_tour_owner():
    m = M._RE_TOUR_OWNER.match("[humain] lance une veille sur les superoptimiseurs")
    assert m is not None
    assert m.group(2) == "lance une veille sur les superoptimiseurs"


def test_le_tour_humain_en_titre_markdown_est_reconnu():
    assert M._RE_TOUR_OWNER.match("## [humain]") is not None


def test_le_tour_assistant_ferme_le_bloc_owner():
    assert M._RE_AUTRE_ROLE.match("[assistant] voici") is not None
    assert M._RE_TOUR_OWNER.match("[assistant] voici") is None


def test_les_etiquettes_existantes_restent_reconnues():
    for e in ("[user] x", "[human] x", "[USER_EXPLICIT] x", "## [user]"):
        assert M._RE_TOUR_OWNER.match(e) is not None, e


def test_la_famille_chatgpt_est_dans_les_plages_lues():
    s = "conv_chatgpt/fil/0001"
    assert any(lo <= s < hi for lo, hi in M._PLAGES_CONV), M._PLAGES_CONV
