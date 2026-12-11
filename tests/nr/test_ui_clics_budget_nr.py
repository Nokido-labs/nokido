"""NR lot 3 : la passe de clics tient dans son budget (fausses pages, sans navigateur)."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_ui_campaign as U  # noqa: E402


class FausseHorloge:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    async def dormir(self, s):
        self.t += s


def _attendre(sonde, plafond, calme=0.3):
    h = FausseHorloge()
    return asyncio.run(U.attendre_stable(sonde, plafond, calme, 0.1, horloge=h, dormir=h.dormir))


def test_page_calme_rend_la_main_bien_avant_le_plafond():
    async def sonde():
        return ("fixe", 0)
    r = _attendre(sonde, 1.2)
    assert r["stable"] is True and r["plafond_atteint"] is False
    assert r["attendu_s"] < 0.6


def test_condition_jamais_remplie_plafond_respecte():
    n = [0]

    async def sonde():
        n[0] += 1
        return n[0]  # change a chaque sonde : jamais stable
    r = _attendre(sonde, 1.2)
    assert r["stable"] is False and r["plafond_atteint"] is True
    assert r["attendu_s"] <= 1.2 + 1e-9


def test_sonde_en_erreur_tient_le_plafond_sans_exception():
    async def sonde():
        raise RuntimeError("page fermee")
    r = _attendre(sonde, 1.0)
    assert r["attendu_s"] <= 1.0 + 1e-9


def test_requete_emise_tient_le_plafond_entier():
    calme = {"stable": True, "attendu_s": 0.3, "plafond_atteint": False}
    assert U.reste_a_attendre(calme, [{"method": "GET", "path": "/api/lente"}], 1.2) == 0.9
    assert U.reste_a_attendre(calme, [], 1.2) == 0.0                                   # aucun appel : le calme suffit
    assert U.reste_a_attendre({"attendu_s": 1.3}, [{"method": "GET"}], 1.2) == 0.0      # plafond deja tenu


def test_reponses_toutes_recues_et_page_calme_rendent_la_main():
    calme = {"stable": True, "attendu_s": 0.3}
    emises = [{"method": "GET", "path": "/a"}, {"method": "GET", "path": "/b"}]
    assert U.reste_a_attendre(calme, emises, 1.2, reponses=2) == 0.0
    # Negatifs : une reponse manque, page encore instable, ou nombre de reponses non fourni -> plafond entier.
    assert U.reste_a_attendre(calme, emises, 1.2, reponses=1) == 0.9
    assert U.reste_a_attendre({"stable": False, "attendu_s": 0.3}, emises, 1.2, reponses=2) == 0.9
    assert U.reste_a_attendre(calme, emises, 1.2) == 0.9


def test_preparation_du_graphe_existe_dans_la_page_reelle():
    """11/12 : la campagne demandait `karate`, la page offre `karate_club`. Defaut reel mais PAS la cause des 137 s :
    /graph/ sert une page d'attente tant que le service :7420 dort, et aucune liste n'y existe."""
    from app import forge_graph_explorer as G
    page = G.index().body.decode("utf-8")                  # la page SERVIE, pas le texte du module
    for etape in U.PREPARATIONS["/graph/"]:
        if etape["action"] == "select":
            bloc = page.split('id="%s"' % etape["selector"].lstrip("#"), 1)[1].split("</select>", 1)[0]
            assert 'value="%s"' % etape["value"] in bloc
        elif etape["action"] == "click_text":
            assert etape["text"] in page


def test_etape_de_preparation_bornee_et_echec_dit():
    vus = {}

    class _Page:
        async def select_option(self, sel, val, timeout=30000):
            vus["timeout"] = timeout
            raise TimeoutError("valeur absente")

    table = {"/x": [{"action": "select", "selector": "#s", "value": "v"}]}
    erreurs = asyncio.run(U._jouer_preparation(_Page(), "/x", table))
    assert vus["timeout"] <= 5000 and len(erreurs) == 1 and "TimeoutError" in erreurs[0]


class _Navigateur:
    def __init__(self, erreurs):
        self.erreurs, self.appels = list(erreurs), 0

    async def goto(self, url, attente):
        self.appels += 1
        if self.erreurs:
            raise RuntimeError(self.erreurs.pop(0))


def test_navigation_interrompue_par_la_page_precedente_est_reprise_une_fois():
    """11/12 16:02 : l'ecran d'erreur de @7430/ (service eteint) a annule l'ouverture de /graph/."""
    course = 'Navigation to "x" is interrupted by another navigation to "chrome-error://chromewebdata/"'
    br = _Navigateur([course])
    asyncio.run(U.goto_sans_course(br, "http://x", pause_s=0))
    assert br.appels == 2
    for erreurs, appels in (([course, course], 2), (["net::ERR_CONNECTION_REFUSED"], 1)):   # negatifs : l'echec reste dit
        br = _Navigateur(erreurs)
        try:
            asyncio.run(U.goto_sans_course(br, "http://x", pause_s=0))
        except RuntimeError:
            pass
        else:
            raise AssertionError("echec avale")
        assert br.appels == appels


def test_registre_ne_fait_revisiter_que_les_pages_encore_au_programme(capsys):
    """11/12 16:48 : @7420/, retiree le 23/11 au profit de /graph/, rendait la campagne INTERMITTENTE depuis le registre."""
    perimetre = [r for r, _l in U.ROUTES]
    assert "@7420/" not in perimetre and "/graph/" in perimetre and "/anatomy" in perimetre
    vues = U.routes_a_rejouer(["/rag"], {"@7420/": 1, "/anatomy": 2}, perimetre)
    assert vues == ["/rag", "/anatomy"]                       # une page au programme reste revisitee
    assert "@7420/" in capsys.readouterr().out                # l'ecart est DIT, jamais muet
    assert U.routes_a_rejouer(["@7420/"], {}, perimetre) == ["@7420/"]   # un defaut vu aujourd'hui n'est jamais ecarte


def test_route_jamais_ouverte_pendant_les_clics_interdit_le_vert():
    clics = [{"route": "/graph/", "FAIL": "x"}, {"route": "@7500/", "FAIL": "refuse"}, {"route": "/rag", "text": "ok"}]
    non_juge = U.routes_clics_non_ouvertes(clics)
    assert non_juge == ["/graph/"]                         # un port annexe eteint garde son statut « infra »
    v = U.decider_verdict(False, (), False, non_juge=non_juge)
    assert v["verdict"] == "INDISPONIBLE" and not v["livrable"]
    assert U.routes_clics_non_ouvertes([{"route": "/rag", "text": "Compter", "clicked": True, "FAIL": "clic"}]) == []


def test_menu_commun_jamais_dedoublonne_sans_demande_explicite():
    assert U.dedup_menu_demande({}) is False
    assert U.dedup_menu_demande({"LAFORGE_UI_MENU_DEDUP": "0"}) is False
    assert U.dedup_menu_demande({"LAFORGE_UI_MENU_DEDUP": "1"}) is True


def test_clic_sans_effet_pas_de_rechargement():
    pollue = U.clic_a_pollue_la_page(False, [], [], [])
    assert pollue is False
    assert U.doit_recharger(pollue, a_preparation=False) is False


def test_clic_avec_effet_requete_erreur_exception_rechargent():
    assert U.clic_a_pollue_la_page(True, [], [], []) is True
    assert U.clic_a_pollue_la_page(False, [{"method": "GET"}], [], []) is True
    assert U.clic_a_pollue_la_page(False, [], ["TypeError"], []) is True
    assert U.clic_a_pollue_la_page(False, [], [], ["500 /api/x"]) is True
    assert U.clic_a_pollue_la_page(False, [], [], [], exception=True) is True
    assert U.doit_recharger(True, a_preparation=False) is True


def test_page_non_fraiche_ou_preparation_rechargent_toujours():
    assert U.doit_recharger(None, a_preparation=False) is True
    assert U.doit_recharger(False, a_preparation=True) is True


def test_sequence_de_clics_compte_les_rechargements():
    effets = [False, False, True, False]  # le 3e clic change la page
    pollue, recharges = False, 0  # page fraiche apres l'enumeration
    for e in effets:
        if U.doit_recharger(pollue, False):
            recharges += 1
        pollue = U.clic_a_pollue_la_page(e, [], [], [])
    assert recharges == 1  # seul le clic qui suit le 3e recharge


def test_menu_commun_doublon_compte_et_dit():
    m = U.MenuCommun(actif=True)
    assert m.a_ecarter("Taches", "/hub#a") is None
    assert m.a_ecarter("Memoire", "/hub#a") is None
    motif = m.a_ecarter("Taches", "/hub#b")
    assert motif and "/hub#a" in motif
    rap = m.rapport()
    assert rap["entrees_eprouvees"] == 2 and rap["doublons_ecartes"] == 1
    assert rap["detail"][0]["entree"] == "Taches"


def test_menu_commun_inactif_clique_tout_mais_compte():
    m = U.MenuCommun(actif=False)
    m.a_ecarter("Taches", "/hub#a")
    assert m.a_ecarter("Taches", "/hub#b") is None
    rap = m.rapport()
    assert rap["doublons_vus"] == 1 and rap["doublons_ecartes"] == 0


def test_chrono_durees_et_top5():
    c = U.Chrono()
    for i in range(7):
        c.ajouter("/r%d" % i, "pages", float(i))
        c.ajouter("/r%d" % i, "clics", 1.0)
    top = c.plus_couteuses(5)
    assert len(top) == 5 and top[0][0] == "/r6" and top[0][1] == 7.0
    assert c.rapport()["/r3"]["clics_s"] == 1.0


def test_message_lot1_ne_pretend_plus_que_le_service_repondait():
    import ci_local as C
    rap = {"verdict": "INDISPONIBLE",
           "interruption": {"phase": "clics", "route": "/reports/", "motif": "budget"},
           "routes_non_jugees": ["/a"], "pages": [{"route": "/x"}]}
    msg = C._message_unknown_ui(rap)
    assert "repondait" not in msg and "n'est pas mesure" in msg
    assert "bloquant" in msg and "NON JUGE" in msg
