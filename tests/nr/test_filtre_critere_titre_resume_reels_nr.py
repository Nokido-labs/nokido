# -*- coding: utf-8 -*-
"""NR 06/12 (canari torpeur wj_e828bbb9a1, mesures job_bdfa15a15a15 et job_8b8c1d69a810) : le filtre « titre + resume »
(decision owner) lisait en realite l'URL (titre transmis par le crawl) + les 4000 premiers caracteres = 28 lignes de
bandeau NIH. Les 3 pages PMC ecartees etaient hors sujet (thyroide, festival BNA, pleine conscience) -- verdict juste
par accident : un VRAI article sur la torpeur l'aurait ete aussi. Contrat : titre = 1er en-tete `# ` quand le titre
transmis est une URL ; resume = section Abstract/Summary/Resume, sinon 1er bloc de prose apres la navigation."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_watch_agent as W  # noqa: E402

CRIT = {"termes": ["torpor", "metabolic", "depression"], "source": "lacune:test"}
NAV = "\n".join("[ Lien de navigation numero %d du site ](https://exemple.gov/nav/%d)" % (i, i) for i in range(80))
URL = "https://pmc.ncbi.nlm.nih.gov/articles/PMC0000001/"


def test_vrai_article_torpeur_derriere_un_bandeau_passe():
    contenu = (NAV + "\n# Metabolic depression during daily torpor in small mammals\n## Abstract\n"
               "Daily torpor is a controlled reduction of body temperature and metabolic rate that saves energy.\n"
               "## Introduction\n" + "texte " * 500)
    assert len(NAV) > W._CRITERE_FENETRE
    assert W._dans_critere_lacune(URL, contenu, CRIT)


def test_hors_sujet_aux_termes_disperses_reste_ecarte():
    contenu = (NAV + "\n# Thyroid allostasis and feedback control\n## Abstract\n"
               "Thyroid homeostasis adapts to strain; metabolic adaptation is discussed.\n## Body\n"
               + "texte " * 4000 + " depression " + "texte " * 4000 + " torpor ")
    assert not W._dans_critere_lacune(URL, contenu, CRIT)


def test_texte_sans_navigation_inchange():
    assert W._dans_critere_lacune("Torpor review", "Metabolic depression is the hallmark of torpor.", CRIT)
    assert not W._dans_critere_lacune("Autre sujet", "Rien a voir ici.", CRIT)
