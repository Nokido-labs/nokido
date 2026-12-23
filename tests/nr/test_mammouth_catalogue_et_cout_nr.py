"""NR 20/11 -- catalogue Mammouth (/public/model/info), choix du modele et garde de cout (budget 2 $ en tout).
Catalogue servi par un FAUX : aucun appel reseau, aucun appel payant."""
import asyncio
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

FC = pytest.importorskip("nokido_agent.tools.forge_free_tier_census")
AP = pytest.importorskip("nokido_agent.app.forge_agent_proxy")

BRUT = {"data": [
    {"model_name": "gpt-4.1-mini",
     "litellm_params": {"custom_llm_provider": "openai"},
     "model_info": {"input_cost_per_token": 4e-7, "output_cost_per_token": 1.6e-6, "max_input_tokens": 128000}},
    {"model_name": "mystere-1", "model_info": {}},
    {"model_name": "mammouth-recommended",
     "model_info": {"input_cost_per_token": 1e-6, "output_cost_per_token": 4e-6}},
    {"model_name": "gros-modele",
     "model_info": {"input_cost_per_token": 1e-4, "output_cost_per_token": 4e-4}},
]}


# Lent par nature : depasser les 30 s de la CI tue le bloc entier (22/12, job_565e3d862ae7).
pytestmark = pytest.mark.timeout(120)


def _faux(url, cle, timeout):
    _faux.appels.append((url, cle, timeout))
    return BRUT


_faux.appels = []


def _globals_census():
    # Hermetique : patcher le seul attribut de FC ne suffit pas si le module importe est un alias : une fonction
    # lit ses noms dans ses PROPRES globals (f.__globals__). On retient donc le dict de FC ET celui de chaque
    # fonction utilisee par le NR (verifier_appel_mammouth, lire_catalogue_mammouth_cache, lire_etat_depense).
    dicts = [vars(FC)]
    for f in (FC.verifier_appel_mammouth, FC.lire_catalogue_mammouth_cache, FC.lire_etat_depense):
        if all(f.__globals__ is not d for d in dicts):
            dicts.append(f.__globals__)
    return dicts


@pytest.fixture(autouse=True)
def _etat_depense_fixe(monkeypatch, tmp_path):
    # Hermetique : aucun test ne lit l'etat de depense REEL ni le catalogue cache REEL (sandbox/...).
    # Etat fixe = aucune depense, aucune quarantaine ; chemins par defaut rediriges vers un dossier vide.
    for g in _globals_census():
        monkeypatch.setitem(g, "lire_etat_depense", lambda chemin=None: {})
        monkeypatch.setitem(g, "MAMMOUTH_ETAT_DEPENSE", tmp_path / "absent_depense.json")
        monkeypatch.setitem(g, "MAMMOUTH_CATALOGUE_CACHE", tmp_path / "absent_catalogue.json")


@pytest.fixture
def cat(tmp_path):
    _faux.appels.clear()
    return FC.lire_catalogue_mammouth(lecteur=_faux, cache=tmp_path / "mammouth_catalogue.json")


def test_lecture_catalogue(cat, tmp_path):
    assert _faux.appels[0][0].endswith("/public/model/info")
    assert _faux.appels[0][2] <= 15, "delai court"
    m = cat["modeles"]["gpt-4.1-mini"]
    assert m["fournisseur"] == "openai"
    assert m["prix_entree_usd_mtok"] == pytest.approx(0.4)
    assert m["prix_sortie_usd_mtok"] == pytest.approx(1.6)
    assert m["contexte"] == 128000
    assert cat["horodatage"]
    disque = json.loads((tmp_path / "mammouth_catalogue.json").read_text(encoding="utf-8"))
    assert "gpt-4.1-mini" in disque["modeles"] and disque["horodatage"]


def test_champ_absent_est_inconnu_jamais_zero(cat):
    m = cat["modeles"]["mystere-1"]
    for k in ("fournisseur", "prix_entree_usd_mtok", "prix_sortie_usd_mtok", "contexte"):
        assert m[k] == "INCONNU", k


def test_modele_inconnu_refuse(cat):
    ok, raison, _ = FC.verifier_appel_mammouth("n-existe-pas", 100, 100, cat)
    assert not ok and "catalogue" in raison


def test_depassement_plafond_refuse(cat):
    assert FC.MAMMOUTH_PLAFOND_APPEL_USD == pytest.approx(0.05)
    ok, raison, cout = FC.verifier_appel_mammouth("gros-modele", 4000, 2000, cat)
    assert not ok and cout > FC.MAMMOUTH_PLAFOND_APPEL_USD and "plafond" in raison


def test_sous_plafond_autorise(cat):
    ok, _, cout = FC.verifier_appel_mammouth("gpt-4.1-mini", 400, 500, cat)
    assert ok and 0 < cout < FC.MAMMOUTH_PLAFOND_APPEL_USD


def test_prix_inconnu_refuse_sauf_recommended(cat):
    ok, raison, _ = FC.verifier_appel_mammouth("mystere-1", 10, 10, cat)
    assert not ok and "INCONNU" in raison
    ok2, _, _ = FC.verifier_appel_mammouth("mammouth-recommended", 10, 10, {"modeles": {}})
    assert ok2, "recommended passe meme sans prix"


def test_ask_refuse_avant_tout_appel_payant(monkeypatch, cat):
    # le proxy appelle lire_catalogue_mammouth_cache() (cache disque) : fixe dans tous les globals porteurs
    for g in _globals_census():
        monkeypatch.setitem(g, "lire_catalogue_mammouth_cache", lambda **kw: cat)
    appels = []

    class _Fake:
        def __init__(self, **kw):
            appels.append("client")

    import openai
    monkeypatch.setattr(openai, "AsyncOpenAI", _Fake)
    monkeypatch.setattr(AP, "_load_api_key", lambda k: "faux")
    # Le pare-feu d'emballage (fail-closed sans service, CI 681179b23 du 20/12) rendait un refus TEXTE avant la garde
    # de cout : celle-ci n'etait plus jouee. On l'isole : pare-feu et SecretGuard laissent passer, la garde doit LEVER.
    monkeypatch.setattr(AP, "_firewall_pre", lambda prov, msg, sp: (None, msg, None))
    monkeypatch.setattr(AP, "_secret_guard_pre", lambda prov, msg: None)
    import copy
    p = copy.copy(AP._PROVIDERS["mammouth"])
    p.model = "n-existe-pas"
    with pytest.raises(Exception, match="catalogue"):
        asyncio.run(p.ask("salut", [], "", 10, 5))
    p.model = "gros-modele"
    with pytest.raises(Exception, match="plafond"):
        asyncio.run(p.ask("x" * 4000, [], "", 2000, 5))
    assert appels == [], "aucun client cree : refus avant l'appel"


# ── RETOUCHES 20/11 : defauts 1 (modele par defaut non borne), 2 (telechargement a chaque appel), 3 (fournisseur)

REEL = {"data": [{"model_name": "gpt-4.1", "model_info": {
    "key": "azure/gpt-4.1", "max_tokens": 32768, "max_input_tokens": 1047576, "max_output_tokens": 32768,
    "input_cost_per_token": 2e-06, "output_cost_per_token": 8e-06}}]}


def test_a_defaut_prix_inconnu_entree_enorme_refuse():
    # (a) modele par defaut a prix inconnu : estime au prix le plus eleve du catalogue -> refus
    cat = {"modeles": {
        "mammouth-recommended": {"fournisseur": "x", "prix_entree_usd_mtok": "INCONNU",
                                 "prix_sortie_usd_mtok": "INCONNU", "contexte": "INCONNU"},
        "gros-modele": {"fournisseur": "x", "prix_entree_usd_mtok": 100.0,
                        "prix_sortie_usd_mtok": 400.0, "contexte": 1000}}}
    ok, raison, cout = FC.verifier_appel_mammouth("mammouth-recommended", 400_000, 1000, cat)
    assert not ok and "plafond" in raison and cout > FC.MAMMOUTH_PLAFOND_APPEL_USD


def test_a_bis_defaut_absent_du_catalogue_entree_enorme_refuse():
    cat = {"modeles": {"gros-modele": {"fournisseur": "x", "prix_entree_usd_mtok": 100.0,
                                       "prix_sortie_usd_mtok": 400.0, "contexte": 1000}}}
    ok, _, cout = FC.verifier_appel_mammouth(FC.MAMMOUTH_MODELE_DEFAUT, 400_000, 1000, cat)
    assert not ok and cout is not None and cout > FC.MAMMOUTH_PLAFOND_APPEL_USD


def test_b_catalogue_vide_plafond_en_jetons():
    # (b) catalogue vide -> plafond en jetons (entree estimee + max_tokens, defaut 4000)
    assert FC.MAMMOUTH_PLAFOND_JETONS_SANS_CATALOGUE == 4000
    ok, raison, _ = FC.verifier_appel_mammouth(FC.MAMMOUTH_MODELE_DEFAUT, 100_000, 2000, {"modeles": {}})
    assert not ok and "jetons" in raison
    ok2, _, _ = FC.verifier_appel_mammouth(FC.MAMMOUTH_MODELE_DEFAUT, 30, 10, {"modeles": {}})
    assert ok2


def _compteur(sortie):
    def _l(url, cle, timeout):
        _l.n += 1
        return sortie
    _l.n = 0
    return _l


def test_c_deux_appels_rapproches_un_seul_telechargement(tmp_path):
    # (c) cache frais -> pas de second telechargement
    lec = _compteur(BRUT)
    cache = tmp_path / "mammouth_catalogue.json"
    FC.lire_catalogue_mammouth_cache(lecteur=lec, cache=cache)
    FC.lire_catalogue_mammouth_cache(lecteur=lec, cache=cache)
    assert lec.n == 1


def test_d_cache_perime_nouveau_telechargement(tmp_path):
    # (d) cache plus vieux que la duree de vie -> nouveau telechargement
    cache = tmp_path / "mammouth_catalogue.json"
    cache.write_text(json.dumps({"horodatage": "2020-01-01T00:00:00+00:00", "source": "x",
                                 "modeles": {"vieux": {}}}), encoding="utf-8")
    lec = _compteur(BRUT)
    cat = FC.lire_catalogue_mammouth_cache(lecteur=lec, cache=cache)
    assert lec.n == 1 and "gpt-4.1-mini" in cat["modeles"]


def test_e_fournisseur_lu_dans_model_info_key(tmp_path):
    # (e) fournisseur d'origine lu dans model_info["key"] quand les autres champs manquent
    cat = FC.lire_catalogue_mammouth(lecteur=lambda u, c, t: REEL, cache=tmp_path / "c.json")
    assert cat["modeles"]["gpt-4.1"]["fournisseur"] == "azure"


def test_f_exemple_reel_prix_et_contexte(tmp_path):
    # (f) l'exemple reel mesure le 20/11
    cat = FC.lire_catalogue_mammouth(lecteur=lambda u, c, t: REEL, cache=tmp_path / "c.json")
    m = cat["modeles"]["gpt-4.1"]
    assert m["prix_entree_usd_mtok"] == pytest.approx(2.0)
    assert m["contexte"] == 1047576
