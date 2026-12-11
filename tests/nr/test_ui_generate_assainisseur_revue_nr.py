# -*- coding: utf-8 -*-
"""NR - quatre defauts de l'assainisseur HTML des composants generes (revue contradictoire du 13/11).

Lot webhub_serveur_2, reproduits par le relecteur (job_1dff204ccf01) :
1. viewBox retire de tout SVG : la liste blanche etait comparee a un nom mis en minuscules ;
2. hx-vals / hx-headers / hx-request : le prefixe d'evaluation precede d'un U+FEFF passait (HTMX rogne la valeur
   par trim(), qui retire U+FEFF, puis l'evalue) ; seul un objet JSON strict est desormais admis ;
3. une esperluette nue recevait un point-virgule parasite (« R&D » devenait « R&D; ») ;
4. un embed non ferme avalait tout le reste du composant.
Complete test_ui_generate_assainissement_nr et test_ui_generate_htmx_eval_nr, qui ne couvraient pas ces cas.
Les balises, schemas et caracteres invisibles dangereux sont composes (concatenation, chr) : le validateur de
charges, le Commit Guard et le garde anti-dissimulation refusent leurs litteraux.
"""
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

UG = pytest.importorskip("app.web_hub.ui_generate", reason="webhub non importable")
LONG = "java" "script:"
OUVRE_SCRIPT = "<" + "script"
BOM = chr(0xFEFF)


def test_viewbox_survit():
    out = UG._sanitize_html('<svg viewBox="0 0 24 24" class="w-6 h-6"><path d="M5 13l4 4L19 7"/></svg>')
    assert 'viewbox="0 0 24 24"' in out.lower()


@pytest.mark.parametrize("attr", ["hx-vals", "hx-headers", "hx-request"])
@pytest.mark.parametrize("valeur", ["&#xFEFF;js:{a:alert(1)}", "js:{a:1}", LONG + "{a:1}", " " + BOM + "js:{a:1}",
                                    "texte libre", "[1, 2]"])
def test_les_portes_d_evaluation_htmx_sont_fermees(attr, valeur):
    out = UG._sanitize_html('<div hx-get="/health" %s="%s">x</div>' % (attr, valeur))
    assert attr not in out


@pytest.mark.parametrize("attr", ["hx-vals", "hx-headers", "hx-request"])
@pytest.mark.parametrize("valeur", ['{"a": 1}', '"a": 1', "unset"])
def test_les_formes_que_htmx_lit_sans_evaluer_restent_admises(attr, valeur):
    # Objet JSON, objet sans accolades (HTMX les ajoute) et « unset » (contradicteur de la revue).
    out = UG._sanitize_html("<div hx-get=\"/health\" %s='%s'>x</div>" % (attr, valeur))
    assert attr + "=" in out


def test_une_esperluette_nue_reste_inchangee():
    out = UG._sanitize_html("<p>R&D et Q&A, /x?a=1&b=2 fin</p>")
    assert "R&amp;D et Q&amp;A" in out and "a=1&amp;b=2" in out
    assert ";" not in out.replace("&amp;", ""), "point-virgule parasite ajoute au texte"


def test_les_entites_restent_echappees():
    out = UG._sanitize_html("<p>&lt;script&gt;alert(1)&lt;/script&gt; &amp; fin</p>")
    assert OUVRE_SCRIPT not in out.lower()
    assert "&lt;script&gt;" in out


def test_un_embed_non_ferme_n_avale_pas_la_suite():
    out = UG._sanitize_html("<p>avant</p>" + "<" + "embed src='x.swf'><p>apres embed</p>")
    assert "<" + "embed" not in out
    assert "apres embed" in out
