"""NR N4 : la campagne UI garde la navigation propre (fonctions pures, SANS navigateur).

Consigne owner 23/11 : doublons, culs-de-sac, sauts multiples, deux onglets vers la meme
page -- aucun instrument ne les voyait. Chaque controle doit DETECTER son cas et NE PAS
declencher sur une page propre ; /auth/logout n'est JAMAIS resolu (visiter « Verrouiller »
deconnecte la session de la campagne, mesure 23/11).
"""
from __future__ import annotations

from tools.forge_ui_campaign import (
    GESTIONNAIRES_ONGLETS_LUS,
    charger_navigation,
    classer_onglet,
    controle_navigation,
    enumere_onglets,
    est_destination_exclue,
    resous_destination,
    verdict_navigation,
)

REDIR = {"/dashboard": "/hub", "/": "/hub", "/diag": "/dashboard/diag",
         "/a": "/b", "/b": "/c", "/x": "/y", "/y": "/x",
         "/vers-sortie": "/auth/logout"}
MENU = [("Accueil", "/hub"), ("RAG", "/rag"), ("Swarm", "/swarm")]


def _page(route="/rag", a_menu=True, liens=(), onglets=(), accueil=False):
    return {"route": route, "a_menu": a_menu, "liens": list(liens),
            "onglets": list(onglets), "est_accueil": accueil}


def _onglet(texte, gest="", role="", classes="tab", href=""):
    return {"text": texte, "role": role, "classes": classes,
            "gestionnaire": gest, "href": href}


# --- resolution -------------------------------------------------------------------

def test_resolution_suit_la_chaine_de_redirections():
    r = resous_destination("/a", REDIR)
    assert r["finale"] == "/c" and r["sauts"] == ["/b", "/c"] and not r["exclu"]


def test_resolution_ignore_query_fragment_et_externe():
    assert resous_destination("/dashboard?x=1#top", REDIR)["finale"] == "/hub"
    assert resous_destination("https://example.org/", REDIR) is None
    assert resous_destination("javascript:void(0)", REDIR) is None
    assert resous_destination("#", REDIR) is None


def test_resolution_borne_les_boucles():
    r = resous_destination("/x", REDIR)
    assert r["boucle"] is True


def test_logout_est_exclu_de_la_resolution():
    assert est_destination_exclue("/auth/logout")
    r = resous_destination("/auth/logout", REDIR)
    assert r["exclu"] is True and r["finale"] is None and r["sauts"] == []


def test_chaine_qui_aboutit_a_logout_coupe_court():
    r = resous_destination("/vers-sortie", REDIR)
    assert r["exclu"] is True and r["finale"] is None
    assert "/auth/logout" not in r["sauts"]


def test_absolue_meme_origine_est_interne():
    r = resous_destination("http://127.0.0.1:7400/diag", REDIR,
                           origine="http://127.0.0.1:7400")
    assert r["finale"] == "/dashboard/diag"


# --- onglets ----------------------------------------------------------------------

def test_enumere_onglets_role_tab_et_classe_tab_a_gestionnaire():
    elems = [
        _onglet("Network", gest="st('network',this)"),
        _onglet("Lien", classes="tab", gest="", href=""),          # .tab sans gestionnaire : pas un onglet
        _onglet("Chat", role="tab", classes=""),
        {"text": "Bouton", "role": "", "classes": "btn", "gestionnaire": "go()", "href": ""},
    ]
    noms = [o["text"] for o in enumere_onglets(elems)]
    assert noms == ["Network", "Chat"]


def test_onglet_a_gestionnaire_lu_est_navigation_sure():
    assert "st" in GESTIONNAIRES_ONGLETS_LUS and ":" in GESTIONNAIRES_ONGLETS_LUS["st"]
    kind, motif = classer_onglet(_onglet("Audit Log", gest="st('logs',this)"))
    assert kind == "safe" and GESTIONNAIRES_ONGLETS_LUS["st"] in motif


def test_onglet_a_gestionnaire_non_lu_reste_inconnu():
    kind, _ = classer_onglet(_onglet("Purge", gest="purgeAll()"))
    assert kind == "unknown"


def test_onglet_vers_logout_est_exclu():
    kind, motif = classer_onglet(_onglet("Sortir", role="tab", href="/auth/logout"))
    assert kind == "destructive" and "exclu" in motif


# --- controles --------------------------------------------------------------------

def test_page_propre_ne_declenche_rien():
    p = _page(liens=[{"texte": "Swarm", "href": "/swarm", "dans_menu": False}],
              onglets=[_onglet("Network", gest="st('network',this)"),
                       _onglet("Logs", gest="st('logs',this)")])
    nav = controle_navigation([p], MENU, REDIR)
    for cle in ("sans_menu", "destinations_multiples", "sauts", "onglets_meme_cible"):
        assert nav[cle] == [], cle
    assert verdict_navigation(nav)["constats"] == 0


def test_sans_menu_detecte():
    nav = controle_navigation([_page(route="/maison", a_menu=False)], MENU, REDIR)
    assert nav["sans_menu"] == ["/maison"]


def test_sans_menu_non_mesure_ne_declenche_pas():
    nav = controle_navigation([_page(route="@8766/", a_menu=None)], MENU, REDIR)
    assert nav["sans_menu"] == []


def test_destinations_multiples_menu():
    menu = MENU + [("Tableau de bord", "/dashboard")]        # /dashboard -> /hub
    nav = controle_navigation([], menu, REDIR)
    d = nav["destinations_multiples"]
    assert len(d) == 1 and d[0]["destination"] == "/hub" and d[0]["source"] == "menu"
    assert set(d[0]["libelles"]) == {"Accueil", "Tableau de bord"}


def test_destinations_multiples_accueil_hors_menu_commun():
    liens = [{"texte": "Accueil", "href": "/hub", "dans_menu": True},     # menu commun : pas l'accueil
             {"texte": "Diagnostic", "href": "/dashboard/diag", "dans_menu": False},
             {"texte": "Diag hub", "href": "/diag", "dans_menu": False}]
    nav = controle_navigation([_page(route="/dashboard", liens=liens, accueil=True)], MENU, REDIR)
    d = nav["destinations_multiples"]
    assert len(d) == 1 and d[0]["destination"] == "/dashboard/diag"
    assert d[0]["source"] == "/dashboard"


def test_meme_libelle_meme_cible_repete_nest_pas_un_doublon():
    liens = [{"texte": "RAG", "href": "/rag", "dans_menu": False}] * 2
    nav = controle_navigation([_page(route="/hub", liens=liens, accueil=True)], MENU, REDIR)
    assert nav["destinations_multiples"] == []


def test_sauts_detectes_avec_cible_et_finale():
    p = _page(liens=[{"texte": "Diag", "href": "/diag", "dans_menu": False}])
    nav = controle_navigation([p], MENU, REDIR)
    assert nav["sauts"] == [{"route": "/rag", "texte": "Diag", "cible": "/diag",
                             "finale": "/dashboard/diag", "n_sauts": 1}]


def test_lien_vers_logout_nest_pas_resolu_mais_compte():
    p = _page(liens=[{"texte": "Sortie", "href": "/vers-sortie", "dans_menu": False},
                     {"texte": "Logout", "href": "/auth/logout", "dans_menu": False}])
    nav = controle_navigation([p], MENU, REDIR)
    assert nav["sauts"] == []
    assert len(nav["exclus"]) == 2


def test_onglets_meme_cible_detectes():
    p = _page(onglets=[_onglet("Flux", gest="st('commgraph',this)"),
                       _onglet("Graphe", gest="st( 'commgraph' , this )"),
                       _onglet("Logs", gest="st('logs',this)")])
    nav = controle_navigation([p], MENU, REDIR)
    o = nav["onglets_meme_cible"]
    assert len(o) == 1 and set(o[0]["onglets"]) == {"Flux", "Graphe"}


def test_onglets_liens_compares_apres_redirection():
    p = _page(onglets=[_onglet("A", role="tab", href="/dashboard"),
                       _onglet("B", role="tab", href="/hub")])
    nav = controle_navigation([p], MENU, REDIR)
    assert len(nav["onglets_meme_cible"]) == 1


# --- verdict ----------------------------------------------------------------------

def test_verdict_non_bloquant_par_defaut_mais_compte():
    nav = controle_navigation([_page(route="/maison", a_menu=False)], MENU, REDIR)
    v = verdict_navigation(nav)
    assert v["constats"] == 1 and v["bloquant"] is False and v["bloque"] is False


def test_drapeau_rend_bloquant():
    nav = controle_navigation([_page(route="/maison", a_menu=False)], MENU, REDIR)
    assert verdict_navigation(nav, bloquant=True)["bloque"] is True
    propre = controle_navigation([_page()], MENU, REDIR)
    assert verdict_navigation(propre, bloquant=True)["bloque"] is False


# --- reference N1 -----------------------------------------------------------------

def test_reference_n1_chargee():
    menu, redirections = charger_navigation()
    assert ("Accueil", "/hub") in menu
    assert redirections.get("/dashboard") == "/hub"
    assert "/auth/logout" not in redirections.values()
