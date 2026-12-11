"""NR 15/11 : boucle repli -> limite -> repli (65 min, job_c86f8847 / job_8553c9d8, 1683 lignes de journal).

Le principal hors quota au CENSUS (`_principal_hors_quota`) n'etait pas vu par la rotation par modele
(`_modele_opencode_epuise` ne lisait que le registre par modele) : le chemin « principal SAUTE » reprenait
le repli FIXE de l'instance, deja marque, a chaque relance. Les deux registres disent desormais la meme chose.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _chemin in (ROOT, ROOT / "tools", ROOT / "app"):
    if str(_chemin) not in sys.path:
        sys.path.insert(0, str(_chemin))

import forge_task_executor as T  # noqa: E402

LIMITE = "Free usage limit reached. Connect a provider or switch models."
PRINCIPAL = "opencode/crouton-alpha-free"
REPLI = "opencode/longcat-2.5-free"
CFG = {"modele": PRINCIPAL, "repli_modele": REPLI}
_GRATUITS_REEL = T._gratuits_opencode   # la vraie fonction, avant que le fixture ne la remplace


@pytest.fixture
def registre(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "_FICHIER_INDISPO", tmp_path / "indispo.json")
    monkeypatch.setattr(T, "_SURFACES_INDISPONIBLES", {})
    monkeypatch.setattr(T, "_instances_opencode", lambda: {"OPENCODE_GLM": CFG})
    monkeypatch.setattr(T, "_gratuits_opencode", lambda: [PRINCIPAL, REPLI, "opencode/beam-free"])
    # le principal est hors quota AU CENSUS (second registre), pas dans le registre par modele
    monkeypatch.setattr(T, "_couple_du_modele", lambda m: ("opencode", str(m)) if str(m) == PRINCIPAL else None)
    monkeypatch.setattr(T, "_modele_hors_quota", lambda *c: "quota epuise jusqu'a 2026-11-16T00:21:15")
    monkeypatch.delenv("LAFORGE_OPENCODE_REPLI_LOCAL_AUTORISE", raising=False)
    return tmp_path


@pytest.mark.timeout(30)
def test_principal_hors_quota_au_census_est_epuise_pour_la_rotation(registre):
    assert T._modele_opencode_epuise(PRINCIPAL), "le census hors quota doit compter comme epuise pour la rotation"


@pytest.mark.timeout(30)
def test_repli_marque_et_principal_hors_quota_la_rotation_sort_de_la_boucle(registre):
    T._noter_indisponibilite("OPENCODE_GLM", LIMITE, LIMITE, modele=REPLI)
    suivant = T._gratuit_suivant(PRINCIPAL, CFG)
    assert suivant not in (PRINCIPAL, REPLI), suivant
    assert suivant == "opencode/beam-free"


AUTH = ("erreur ACP OpenCode (RuntimeError): session/prompt -> {'code': -32000, 'message': "
        "'Authentication required: provider authentication required', 'data': {}}")


@pytest.mark.timeout(30)
def test_modele_du_pool_exigeant_une_auth_est_marque_et_fait_tourner(registre):
    """22 h 16 (job_c2bebe09, job_d1d0e90a) : inkling-2-small-free, pris dans la liste statique de secours, exige
    une authentification fournisseur ; la tache s'arretait en ERR_INTERNAL au lieu de tourner."""
    inkling = "opencode/inkling-2-small-free"
    exige = getattr(T, "_exige_rotation", lambda texte: bool(T._RE_LIMITE_MODELE.search(str(texte))))
    assert exige(AUTH), "un modele qui exige une auth fournisseur doit faire tourner, pas clore la tache"
    assert T._noter_indisponibilite("OPENCODE_GLM", AUTH, AUTH, modele=inkling)
    assert T._modele_opencode_epuise(inkling)
    assert not T.surface_est_indisponible("OPENCODE_GLM"), "le MODELE est marque, jamais la surface"


@pytest.mark.timeout(30)
def test_catalogue_zen_demande_avec_un_user_agent_nomme(monkeypatch):
    """22 h 49 (job_6c03013767cb) : sans User-Agent nomme, Zen rend 403 -> catalogue illisible a chaque tour."""
    import io
    import json as _json
    import urllib.error
    import urllib.request

    vus = []

    def faux_urlopen(req, timeout=None):
        ua = req.get_header("User-agent") if isinstance(req, urllib.request.Request) else None
        vus.append(ua)
        if not ua or ua.startswith("Python-urllib"):
            raise urllib.error.HTTPError(T._ZEN_CATALOGUE_URL, 403, "Forbidden", {}, None)
        return io.BytesIO(_json.dumps({"data": [{"id": "beam-free"}, {"id": "gpt-payant"}]}).encode())

    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.setattr(urllib.request, "urlopen", faux_urlopen)
    assert T._telecharger_catalogue_zen() == ["beam-free"], vus


@pytest.mark.timeout(30)
def test_zen_epuise_la_rotation_passe_aux_gratuits_google(registre, monkeypatch):
    """23 h 45 : Zen epuise au compte (CLI owner, 11 gratuits « Free usage limit »), Google AI Studio prouve avec
    outils (census job_a15863d94330, 5 modeles). La rotation doit sortir de Zen, la cle partir sous le nom lu par
    le SDK Google, et un sujet prive ne jamais y aller."""
    monkeypatch.setattr(T, "_gratuits_opencode", _GRATUITS_REEL)
    monkeypatch.setattr(T, "_catalogue_zen_gratuits", lambda: ["opencode/beam-free"], raising=False)
    T._noter_indisponibilite("OPENCODE_GLM", LIMITE, LIMITE, modele=REPLI)
    T._noter_indisponibilite("OPENCODE_GLM", LIMITE, LIMITE, modele="opencode/beam-free")
    pool = getattr(T, "_GRATUITS_TIERS", ())
    assert any(str(m).startswith("google/") for m in pool), "aucun gratuit tiers prouve dans le pool"
    suivant = T._gratuit_suivant(PRINCIPAL, CFG)
    assert str(suivant).startswith("google/"), suivant
    assert T._env_cle_fournisseur(suivant) == "GOOGLE_GENERATIVE_AI_API_KEY"
    assert "GEMINI_API_KEY" in T._NOMS_COFFRE.get("GOOGLE_GENERATIVE_AI_API_KEY", ())
    assert not str(T._gratuit_suivant(PRINCIPAL, CFG, True) or "").startswith("google/"), "prive : jamais Google"
    # small_model : sinon OpenCode appelle en tache de fond le petit modele du fournisseur `opencode` (Zen epuise)
    cfg = T._config_opencode_instance("OPENCODE_GLM", suivant)
    assert cfg.get("small_model") == suivant, cfg.get("small_model")
    assert cfg.get("enabled_providers") == ["google"], cfg.get("enabled_providers")
    # limite gratuite Google : le MODELE est marque et la rotation continue
    quota_g = "erreur ACP OpenCode : 429 RESOURCE_EXHAUSTED You exceeded your current quota"
    assert T._exige_rotation(quota_g)
    assert T._noter_indisponibilite("OPENCODE_GLM", quota_g, quota_g, modele=suivant)
    assert T._modele_opencode_epuise(suivant)
    assert T._gratuit_suivant(PRINCIPAL, CFG) not in (suivant, PRINCIPAL, REPLI)


@pytest.mark.timeout(30)
def test_marque_levee_au_registre_partage_n_est_plus_vue_en_memoire(registre):
    """16/11 00 h 13 : registre rebascule (marques de surface levees), mais les executeurs vivants gardaient leur
    copie MEMOIRE « tous les gratuits epuises » et laissaient 4 taches pending. Le registre LISIBLE fait foi."""
    import json as _json
    import time as _time

    T._SURFACES_INDISPONIBLES["OPENCODE_GLM"] = (_time.time(), "tous les gratuits OpenCode epuises", _time.time() + 3600)
    (registre / "indispo.json").write_text(_json.dumps({}), encoding="utf-8")
    assert T.surface_est_indisponible("OPENCODE_GLM") is None, "marque levee au registre encore vue en memoire"
    # registre ILLISIBLE : la memoire reste (jamais lever sur un doute)
    T._SURFACES_INDISPONIBLES["OPENCODE_GLM"] = (_time.time(), "tous les gratuits OpenCode epuises", _time.time() + 3600)
    (registre / "indispo.json").write_text("{illisible", encoding="utf-8")
    assert T.surface_est_indisponible("OPENCODE_GLM")


@pytest.mark.timeout(30)
def test_limite_par_minute_refroidit_court_quota_jour_long(registre):
    """16/11 00 h 16 : les 5 gratuits Google marques des heures sur « exceeded your current quota » alors que Google
    repondait 3 min plus tard (census job_f1e1fc24f2dc). Classement a la OmniRoute (errorClassifier /
    antigravity 429) : rate_limited = refroidissement COURT ; quota_exhausted (PerDay) = long."""
    import time as _time

    minute = "429 RESOURCE_EXHAUSTED You exceeded your current quota (GenerateContentInputTokensPerModelPerMinute-FreeTier)"
    jour = "429 RESOURCE_EXHAUSTED You exceeded your current quota (GenerateRequestsPerDayPerProjectPerModel-FreeTier)"
    a, b = "google/gemini-3.5-flash", "google/gemini-2.5-flash"
    assert T._noter_indisponibilite("OPENCODE_GLM", minute, minute, modele=a)
    assert T._noter_indisponibilite("OPENCODE_GLM", jour, jour, modele=b)
    dans_5_min = _time.time() + 300
    assert not T.surface_est_indisponible(T._cle_modele_opencode(a), maintenant=dans_5_min), "par minute : court"
    assert T.surface_est_indisponible(T._cle_modele_opencode(b), maintenant=dans_5_min), "par jour : long"


@pytest.mark.timeout(30)
def test_pool_epuise_mais_reouverture_proche_attend_au_lieu_d_echouer(registre, monkeypatch):
    """OmniRoute ne fait pas echouer une requete quand un refroidissement COURT va finir : la tache est remise en
    file (attente), jamais close « tous les gratuits epuises »."""
    monkeypatch.setattr(T, "_gratuits_opencode", lambda: [PRINCIPAL, REPLI])
    minute = "429 RESOURCE_EXHAUSTED You exceeded your current quota (PerMinute-FreeTier)"
    T._noter_indisponibilite("OPENCODE_GLM", LIMITE, LIMITE, modele=REPLI)
    T._noter_indisponibilite("OPENCODE_GLM", minute, minute, modele="google/gemini-3.5-flash")
    monkeypatch.setattr(T, "_gratuits_opencode", lambda: [PRINCIPAL, REPLI, "google/gemini-3.5-flash"])
    attente = getattr(T, "_attente_reouverture_pool", lambda cfg, prive=False: None)(CFG)
    assert attente is not None and 0 < attente <= 600, attente


@pytest.mark.timeout(30)
def test_verrou_d_essai_half_open_d_un_processus_mort_est_repris(tmp_path, monkeypatch):
    """16/11 00 h 23-00 h 33 : apres le restart des executeurs, les 4 coupe-circuits restaient HALF_OPEN « essai en
    cours (verrouille) » -- verrou pose par un processus TUE, garde 30 min (_ESSAI_TTL_S) : 4 taches pending a vide
    (owner « ca tourne dans le vide »). Un verrou dont le detenteur est mort est perime tout de suite."""
    import json as _json
    import time as _time

    f = tmp_path / "cc.json"
    monkeypatch.setenv("LAFORGE_OPENCODE_COUPE_CIRCUIT_FILE", str(f))
    mort = 2 ** 22 + 12345   # pid qui n'existe pas
    f.write_text(_json.dumps({"OPENCODE_DEFAUT2": {"etat": "HALF_OPEN", "trial_active": True,
                                                   "essai_depuis": _time.time() - 60, "essai_pid": mort}}),
                 encoding="utf-8")
    monkeypatch.setattr(T, "statut_coupe_circuit", lambda nom, maintenant=None: ("HALF_OPEN", "essai"))
    ok, raison = T.autoriser_essai_half_open("OPENCODE_DEFAUT2")
    assert ok, raison
    # verrou tenu par un processus VIVANT (celui-ci) : il reste
    f.write_text(_json.dumps({"OPENCODE_DEFAUT2": {"etat": "HALF_OPEN", "trial_active": True,
                                                   "essai_depuis": _time.time() - 60,
                                                   "essai_pid": __import__("os").getpid()}}), encoding="utf-8")
    ok2, _ = T.autoriser_essai_half_open("OPENCODE_DEFAUT2")
    assert not ok2


@pytest.mark.timeout(30)
def test_un_gratuit_zen_fixe_son_small_model_jamais_le_defaut_payant():
    """16/11 00 h 37 : DEFAUT3 « Insufficient balance. This request is pay-as-you-go, billed to OpenCode Models
    credits » -- sans small_model, OpenCode appelle en tache de fond son petit modele PAR DEFAUT (payant)."""
    for m in ("opencode/glm-5.3-flash-free", "opencode/big-pickle"):
        cfg = T._config_opencode_instance("OPENCODE_DEFAUT3", m)
        assert cfg.get("small_model") == m, (m, cfg.get("small_model"))


@pytest.mark.timeout(30)
def test_une_limite_de_quota_n_ouvre_pas_le_coupe_circuit():
    """16/11 : les echecs « limite gratuite » ouvraient le coupe-circuit des executeurs (OPEN puis HALF_OPEN
    verrouille) ; a la OmniRoute, une limite vise le MODELE (marque + rotation), jamais l'executeur."""
    compte = getattr(T, "_compte_au_coupe_circuit", lambda detail: True)
    assert not compte("erreur ACP OpenCode : Free usage limit reached. Connect a provider or switch models.")
    assert not compte("erreur ACP OpenCode : 429 RESOURCE_EXHAUSTED You exceeded your current quota")
    assert compte("[RIEN PRODUIT] sortie vide de l'agent")   # une vraie defaillance compte toujours


@pytest.mark.timeout(30)
def test_refus_prive_nomme_son_declencheur_sans_recopier_la_valeur(monkeypatch):
    import app.forge_git_egress as E
    monkeypatch.setattr(E, "sujets_exposition", lambda *a, **k: {"mots": ["autre", "projetsecret"], "chemins": []})
    nommer = getattr(T, "_declencheur_sujet_prive", lambda texte: None)
    decl = nommer("corriger le module du projetsecret")
    assert decl == "mot #2 de sujets_prives", decl
    assert "projetsecret" not in str(decl)
    assert nommer("tache publique ordinaire") is None
