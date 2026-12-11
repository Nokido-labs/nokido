"""NR -- une page qui ne rend jamais ne fige plus la campagne UI.

Mesure : au rejeu, une page a bloque la recette 25 min (pilote a 0 % CPU) malgre un budget
de 10 min, `_BUDGET_S` n'etant lu qu'en tete de la boucle des routes. Contrat verrouille ici,
sur `run()` lui-meme (navigateur, reseau et coffre factices) : chaque attente est bornee, une
page figee est NON JUGEE (ni CONFORME ni VIOLE), le rapport partiel nomme la route et la phase.
"""
from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import time
import types
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from tools import forge_ui_campaign as campagne  # noqa: E402

# Le module que la campagne importe VRAIMENT (`from forge_ui_attentes import ...`).
attentes = sys.modules["forge_ui_attentes"]


async def _jamais():
    await asyncio.Event().wait()


class _Page:
    def __init__(self, fige):
        self.url = ""
        self.fige = fige  # (route, nature) : nature = "corps" | "empreinte"

    def on(self, *_a):
        pass

    async def add_init_script(self, *_a):
        pass

    async def wait_for_load_state(self, *_a, **_k):
        pass

    async def wait_for_function(self, *_a, **_k):
        pass

    async def route(self, *_a):
        pass

    async def unroute(self, *_a):
        pass

    async def evaluate(self, expr, *_a):
        route, nature = self.fige
        if self.url.endswith(route):
            if nature == "corps" and "cloneNode" in expr:
                await _jamais()
            if nature == "empreinte" and expr == campagne._EMPREINTE_JS:
                await _jamais()
        if ".map((b,i)" in expr:
            return [{"i": 0, "text": "Rafraichir", "classes": ""}]
        return {} if expr == campagne._NAV_JS else "x"


def _navigateur(fige, fermeture_figee=False):
    class _Nav:
        lancement = {"moteur": "factice", "motif": "test"}

        def __init__(self, **_k):
            self.page = _Page(fige)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_e):
            if fermeture_figee:
                await _jamais()

        async def goto(self, url, *_a):
            self.page.url = url

        async def wait(self, *_a):
            pass

        async def url(self):
            return self.page.url

        async def screenshot(self, *_a):
            pass

        async def dom_text(self):
            return "contenu de page suffisamment long pour ne pas etre vide " * 2

        async def get_interactive_elements(self):
            return []

        async def count_interactive_document(self):
            return 0

        async def fill(self, *_a):
            pass

        async def click(self, *_a):
            pass

        async def eval_js(self, *_a):
            pass

    return _Nav


@pytest.fixture
def jouer(monkeypatch, tmp_path):
    """Joue `run()` sur trois routes, sans navigateur, socket ni etat du poste."""

    class _Pw:
        async def __aenter__(self):
            return types.SimpleNamespace(chromium=types.SimpleNamespace(executable_path="factice"))

        async def __aexit__(self, *_e):
            pass

    faux = types.ModuleType("playwright.async_api")
    faux.async_playwright = _Pw
    monkeypatch.setitem(sys.modules, "playwright.async_api", faux)
    import urllib.request

    sain = types.SimpleNamespace(open=lambda *a, **k: types.SimpleNamespace(status=200))
    monkeypatch.setattr(urllib.request, "build_opener", lambda *a: sain)
    for nom, valeur in {
        "OUT": tmp_path,
        "ROUTES": [("/a", "A"), ("/b", "B"), ("/c", "C")],
        "CONTRACTS": {},
        "LIVE_MODE": False,
        "_BUDGET_S": 0.4,
        "inventaire_magasin": lambda *a: (set(), "factice"),
        "candidats_lancement": lambda *a: [("chromium", None, "test", "test")],
        "_credential_du_coffre": lambda: "",
        "_couche_observee": lambda _jeton: "factice",
        "charger_navigation": lambda: ([], {}),
        "_lire_registre": lambda: {},
        "_ecrire_registre": lambda r: None,
        "_service_repond": lambda *a: True,
    }.items():
        monkeypatch.setattr(campagne, nom, valeur)
    monkeypatch.setattr(campagne.AuthConfig, "from_env",
                        classmethod(lambda cls: types.SimpleNamespace(enabled=False, admin_token="")))
    monkeypatch.delenv("LAFORGE_UI_CLICKS", raising=False)
    # Fausse page : la fenetre de calme est reelle en production, nulle ici (sinon le run
    # depasse le wait_for de 1,5 s du test sans rien prouver).
    monkeypatch.setattr(campagne, "CALME_S", 0.0)
    monkeypatch.setattr(campagne, "PAS_SONDE_S", 0.0)

    def _jouer(fige, clics=False, **nav):
        if clics:
            monkeypatch.setenv("LAFORGE_UI_CLICKS", "1")
        monkeypatch.setattr(campagne, "PlaywrightBrowser", _navigateur(fige, **nav))
        rc = asyncio.run(asyncio.wait_for(campagne.run(), 1.5))
        return rc, json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))

    return _jouer


def test_page_figee_dans_la_passe_des_routes(jouer):
    rc, rapport = jouer(("/b", "corps"))
    assert (rc, rapport["verdict"]) == (2, "INDISPONIBLE")
    assert (rapport["interruption"]["phase"], rapport["interruption"]["route"]) == ("routes", "/b")
    assert rapport["routes_non_jugees"] == ["/b", "/c"]
    assert [p["route"] for p in rapport["pages"]] == ["/a"]
    assert rapport["route_en_cause"] == []


@pytest.mark.parametrize("nature,clics", [("corps", False), ("empreinte", True)])
def test_une_page_figee_avec_du_budget_restant_ne_perd_que_sa_route(jouer, monkeypatch, nature, clics):
    """Coupee par le plafond PAR APPEL (budget restant) : /c est quand meme jugee, /b reste NON JUGEE."""
    monkeypatch.setattr(campagne, "_APPEL_S", 0.1)
    monkeypatch.setattr(campagne, "_BUDGET_S", 1.2)
    rc, rapport = jouer(("/b", nature), clics=clics)
    assert (rc, rapport["verdict"]) == (2, "INDISPONIBLE")
    assert rapport["routes_non_jugees"] == ["/b"]
    assert [f["route"] for f in rapport["pages_figees"]] == ["/b"]
    assert [p["route"] for p in rapport["pages"]] == (["/a", "/b", "/c"] if clics else ["/a", "/c"])
    if clics:
        assert "/c" in [c["route"] for c in rapport["clicks"]]


def test_page_figee_dans_la_passe_de_clic(jouer):
    rc, rapport = jouer(("/b", "empreinte"), clics=True)
    assert (rc, rapport["verdict"]) == (2, "INDISPONIBLE")
    assert (rapport["interruption"]["phase"], rapport["interruption"]["route"]) == ("clics", "/b")
    assert rapport["routes_non_jugees"] == ["/b", "/c"]
    assert len(rapport["pages"]) == 3


def test_fermeture_figee_tue_le_pilote_et_ecrit_le_rapport(jouer, monkeypatch):
    tues = []
    monkeypatch.setattr(campagne, "_FERMETURE_S", 0.1, raising=False)
    monkeypatch.setattr(campagne, "tuer_pilote", tues.append, raising=False)
    rc, rapport = jouer(("/aucune", ""), fermeture_figee=True)
    assert len(tues) == 1
    assert (rc, rapport["verdict"]) == (0, "CONFORME")  # toutes les routes ont ete jugees avant


def test_page_figee_puis_navigateur_muet_le_pilote_est_tue(jouer, monkeypatch):
    """Le delai atteint le processus bloquant : fermeture apres la page figee, pilote tue si elle ne repond pas."""
    tues = []
    monkeypatch.setattr(campagne, "_FERMETURE_S", 0.1)
    monkeypatch.setattr(campagne, "tuer_pilote", tues.append)
    rc, rapport = jouer(("/b", "corps"), fermeture_figee=True)
    assert len(tues) == 1 and rc == 2 and rapport["interruption"]["route"] == "/b"


def _garde(budget_s):
    g = attentes.Garde(time.time() + budget_s, 90.0)
    g.marquer("routes", "/z")
    return g


class _Muet:
    async def __aenter__(self):
        await _jamais()

    async def __aexit__(self, *_e):
        await _jamais()


def test_le_lancement_est_borne_par_le_budget_restant_et_nomme_la_route():
    tues = []
    nav = attentes.NavigateurBorne(_Muet(), _garde(0.2), 60.0, 15.0, tues.append)

    async def _lancer():
        await asyncio.wait_for(nav.__aenter__(), 3.0)

    with pytest.raises(RuntimeError, match="route=/z"):
        asyncio.run(_lancer())
    assert len(tues) == 1


def test_la_fermeture_est_bornee_par_le_budget_restant_et_nomme_la_route(monkeypatch, capsys):
    tues = []
    monkeypatch.setattr(attentes.NavigateurBorne, "GRACE_FERMETURE_S", 0.2)
    nav = attentes.NavigateurBorne(_Muet(), _garde(-1.0), 60.0, 15.0, tues.append)

    async def _fermer():
        await asyncio.wait_for(nav.__aexit__(None, None, None), 3.0)

    asyncio.run(_fermer())
    assert len(tues) == 1 and "route=/z" in capsys.readouterr().out


def test_tuer_pilote_tue_un_vrai_processus():
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        connexion = types.SimpleNamespace(_transport=types.SimpleNamespace(_proc=proc))
        pw = types.SimpleNamespace(_impl_obj=types.SimpleNamespace(_connection=connexion))
        attentes.tuer_pilote(types.SimpleNamespace(_pw=pw))
        assert proc.wait(timeout=10) is not None
    finally:
        if proc.poll() is None:
            proc.kill()


def test_le_preflight_sourd_a_l_annulation_ne_retient_pas_la_campagne(jouer, monkeypatch, tmp_path):
    """Un harnais qui avale l'annulation : `wait_for` l'attendrait, `attendre` rend la main."""

    class _Sourd:
        async def __aenter__(self):
            try:
                await asyncio.sleep(2.0)
            except asyncio.CancelledError:
                await asyncio.sleep(2.0)

        async def __aexit__(self, *_e):
            pass

    monkeypatch.setattr(sys.modules["playwright.async_api"], "async_playwright", _Sourd)
    monkeypatch.setattr(campagne, "_BUDGET_PREFLIGHT_S", 0.2)

    async def _mesurer():
        debut = time.monotonic()
        rc = await campagne.run()
        return rc, time.monotonic() - debut

    rc, duree = asyncio.run(_mesurer())
    assert rc == 2 and duree < 1.5, duree
    assert json.loads((tmp_path / "verdict.json").read_text(encoding="utf-8"))["verdict"] == "INDISPONIBLE"


def test_budget_epuise_n_est_jamais_conforme():
    d = campagne.decider_verdict(False, [], [], non_juge=["/z"])
    assert (d["verdict"], d["rc"], d["livrable"]) == ("INDISPONIBLE", 2, False)
    assert campagne.decider_verdict(True, [], [], non_juge=["/z"])["verdict"] == "VIOLÉ"
