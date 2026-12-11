"""NR soif 3 axes (decision owner 02/12) : perimetre, couverture et nouveaute sont trois verdicts INDEPENDANTS.

Defaut corrige : `gap True` (le RAG ne couvre pas) etait lu comme hors domaine. Aucun reseau ni base : embedder
factice en 2D, mesures factices ; le NR appelle les fonctions du module."""
try:
    from nokido_agent.tools import forge_soif_pertinence as S
except ImportError:  # pragma: no cover
    from tools import forge_soif_pertinence as S

ANCRES = {"ancres_nokido": ["ANCRE_N"], "ancres_hors_domaine": ["ANCRE_H"]}
VEC = {"ANCRE_N": [1.0, 0.0], "ANCRE_H": [0.0, 1.0],
       "routage des agents": [0.9, 0.1],      # proche Nokido : marge haute
       "recette de cuisine": [0.1, 0.9],      # proche hors domaine : marge basse
       "zone grise": [0.7, 0.7]}              # marge ~0


def _embed(texte):
    return VEC.get(texte)


def _rapport(questions, mesures):
    lignes = [S._ligne_question(q, m, S.classer(m), S.predire_off_manifold(m)) for q, m in zip(questions, mesures)]
    return {"questions": lignes}


def _axes(questions, mesures, **kw):
    return S.trois_axes(_rapport(questions, mesures), questions, embed=_embed, ancres=ANCRES, **kw)


def test_gap_true_et_marge_haute_restent_dans_le_perimetre():
    q = [{"id": "a", "label": "RELEVANT", "texte": "routage des agents"}]
    r = _axes(q, [{"ok": True, "gap": True, "off_manifold": False}])
    l = r["questions"][0]
    assert l["verdict"] == "OUT_OF_DOMAIN"                      # ancien verdict inchange (champ existant)
    assert l["perimetre"] == "IN_SCOPE" and l["couverture"] == "KNOWLEDGE_GAP"
    assert l["marge_perimetre"] > 0.05


def test_marge_basse_hors_perimetre():
    q = [{"id": "b", "label": "OUT_OF_DOMAIN", "texte": "recette de cuisine"}]
    assert _axes(q, [{"ok": True, "gap": True}])["questions"][0]["perimetre"] == "OUT_OF_SCOPE"


def test_provenance_interne_prime_sur_la_marge():
    q = [{"id": "c", "label": "RELEVANT", "texte": "recette de cuisine", "provenance": "tache"}]
    assert _axes(q, [{"ok": True, "gap": False}])["questions"][0]["perimetre"] == "IN_SCOPE"


def test_zone_grise_abstention():
    q = [{"id": "d", "label": "RELEVANT", "texte": "zone grise"}]
    r = _axes(q, [{"ok": True, "gap": None}])
    assert r["questions"][0]["perimetre"] == "UNKNOWN" and r["questions"][0]["couverture"] == "UNKNOWN"
    assert r["taux_abstention_perimetre"] == 1.0


def test_embedder_muet_jamais_hors_perimetre():
    q = [{"id": "e", "label": "RELEVANT", "texte": "texte inconnu de l'embedder factice"}]
    l = _axes(q, [{"ok": True, "gap": True}])["questions"][0]
    assert l["perimetre"] == "UNKNOWN" and l["marge_perimetre"] is None


def test_ancres_muettes_abstention_sans_planter():
    q = [{"id": "f", "label": "RELEVANT", "texte": "routage des agents"}]
    r = S.trois_axes(_rapport(q, [{"ok": True}]), q, embed=lambda t: None, ancres=ANCRES)
    assert r["questions"][0]["perimetre"] == "UNKNOWN"


def test_off_manifold_ne_change_pas_le_perimetre():
    q = [{"id": "g", "label": "RELEVANT", "texte": "routage des agents"}]
    l = _axes(q, [{"ok": True, "gap": False, "off_manifold": True}])["questions"][0]
    assert l["perimetre"] == "IN_SCOPE" and l["nouveaute"] == "NOVEL" and l["couverture"] == "COVERED"


def test_matrice_perimetre_contre_le_label():
    q = [{"id": "a", "label": "RELEVANT", "texte": "routage des agents"},
         {"id": "b", "label": "OUT_OF_DOMAIN", "texte": "recette de cuisine"}]
    m = _axes(q, [{"ok": True}, {"ok": True}])["matrice_perimetre"]
    assert m["RELEVANT"]["IN_SCOPE"] == 1 and m["OUT_OF_DOMAIN"]["OUT_OF_SCOPE"] == 1


def test_calibrer_rejoue_la_marge_sans_reembedder():
    q = [{"id": "a", "label": "RELEVANT", "texte": "routage des agents"},
         {"id": "b", "label": "OUT_OF_DOMAIN", "texte": "recette de cuisine"},
         {"id": "d", "label": "RELEVANT", "texte": "zone grise"}]
    r = _axes(q, [{"ok": True}] * 3)
    grille = S.calibrer(r["questions"], [(-0.05, 0.05), (-0.9, 0.9)])
    assert grille[0]["justes"] == 2 and grille[0]["abstentions"] == 1 and grille[0]["fausses"] == 0
    assert grille[1]["abstentions"] == 3                      # seuils larges : tout en zone grise
