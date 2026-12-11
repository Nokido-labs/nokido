"""NR 20/11 (decision owner « ok 1 ») : executeur MAMMOUTH_HEADLESS multi-providers sous garde de cout.

Mammouth Code = fork d'OpenCode, multi-providers (registre models.dev) ; SEUL le provider `mammouth` debite le quota
Starter paye. Gardes : couple `<provider>/<modele>` transmis en `-m` ; defaut NON-mammouth ; `mammouth` refuse sans
demande EXPLICITE (et passe alors sous verifier_appel_mammouth) ; couple sans tool_call declare refuse ; petit modele des
titres (small_model) non-mammouth dans la config gouvernee. AUCUN appel reel : registre et catalogue sont des doublures.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT), str(ROOT / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

import forge_task_executor as T  # noqa: E402

REGISTRE = {
    "groq": {"models": {"openai/gpt-oss-120b": {"tool_call": True},
                        "sans-outils-1": {"tool_call": False}}},
    "ollama": {"models": {"qwen3:8b": {"tool_call": True}}},
    "mammouth": {"models": {"gpt-4.1-mini": {"tool_call": True}}},
}
CATALOGUE = {"modeles": {"gpt-4.1-mini": {"prix_entree_usd_mtok": 0.4, "prix_sortie_usd_mtok": 1.6}}}


def test_commande_acp_sans_option_modele():
    cmd = T._commande_mammouth(Path("mammouth"))
    assert cmd == ["mammouth", "acp"]
    assert "-m" not in cmd


def test_couple_applique_par_la_session():
    appels = []

    class _FauxClient:
        def request(self, method, params, timeout=10):
            appels.append((method, params))

    session = {
        "configOptions": [
            {"id": "model", "category": "model", "options": [{"value": "groq/openai/gpt-oss-120b"}]}
        ]
    }
    modele_choisi, note = T._choisir_modele("groq/openai/gpt-oss-120b", session)
    assert modele_choisi == "groq/openai/gpt-oss-120b" and note == ""
    T._appliquer_modele(_FauxClient(), "sid-1", session, modele_choisi)
    assert appels == [
        ("session/set_config_option", {"sessionId": "sid-1", "configId": "model", "value": "groq/openai/gpt-oss-120b"})
    ]


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _profil_slot_autorise(monkeypatch, tmp_path):
    """Consigne P 21/11 : l'env vient du PROFIL DU SLOT ; ici un profil jetable, deja « autorise » (magasin factice)."""
    monkeypatch.setattr(T, "PROFILS_HEADLESS", tmp_path / "profils_headless")
    magasin = tmp_path / "profils_headless" / "mammouth_1" / "data" / "opencode" / "mcp-auth.json"
    magasin.parent.mkdir(parents=True)
    magasin.write_text("factice", encoding="utf-8")


def test_env_pointe_la_config_du_slot_derivee_de_la_gouvernee():
    env = T._env_mammouth()
    cfg_dir = Path(env["OPENCODE_CONFIG_DIR"])
    assert cfg_dir != ROOT / "config" / "clients" / "mammouth"   # la config interactive porte le client de l'owner
    cfg = json.loads((cfg_dir / "mammouth.jsonc").read_text(encoding="utf-8"))
    assert cfg["permission"] == T._config_mammouth()["permission"]


def test_enabled_providers_liste_blanche_avec_provider_du_defaut():
    cfg = T._config_mammouth()
    liste = cfg.get("enabled_providers")
    assert isinstance(liste, list) and liste
    assert cfg["model"].split("/", 1)[0] in liste
    assert cfg["small_model"].split("/", 1)[0] in liste
    assert "mammouth" in liste


def test_variable_de_config_mammouth_posee_avec_opencode():
    env = T._env_mammouth()
    cible = Path(env["OPENCODE_CONFIG_DIR"])
    assert Path(env["MAMMOUTH_CONFIG_DIR"]) == cible
    assert Path(env["OPENCODE_CONFIG_DIR"]) == cible


def test_cle_du_provider_transmise_par_env_jamais_en_clair(monkeypatch):
    monkeypatch.setattr(T, "_lire_cle_fournisseur", lambda nom: "cle-factice-xyz")
    env = T._env_mammouth("groq/openai/gpt-oss-120b")
    assert env.get("GROQ_API_KEY") == "cle-factice-xyz"
    # jamais ecrite dans la config gouvernee ; aucune cle du provider payant
    texte = (ROOT / "config" / "clients" / "mammouth" / "mammouth.jsonc").read_text(encoding="utf-8")
    assert "cle-factice-xyz" not in texte and "gsk_" not in texte
    assert "MAMMOUTH_API_TOKEN" not in T._env_mammouth("mammouth/gpt-4.1-mini")


def test_couple_de_la_tache_retenu():
    couple, motif = T.choisir_couple_mammouth({"modele": "groq/openai/gpt-oss-120b"}, "", registre=REGISTRE)
    assert (couple, motif) == ("groq/openai/gpt-oss-120b", None)


def test_defaut_non_mammouth():
    d = T._modele_defaut_mammouth()
    assert d and not d.lower().startswith("mammouth/")
    couple, motif = T.choisir_couple_mammouth({}, "sans marqueur", registre={
        d.split("/", 1)[0]: {"models": {d.split("/", 1)[1]: {"tool_call": True}}}})
    assert couple == d and motif is None


def test_defaut_mammouth_dans_la_config_est_ecarte():
    d = T._modele_defaut_mammouth({"model": "mammouth/gpt-4.1-mini"})
    assert not d.lower().startswith("mammouth/")


def test_mammouth_refuse_sans_demande_explicite():
    # un couple mammouth qui n'arrive pas par le champ modele de la tache n'est jamais retenu
    couple, motif = T.choisir_couple_mammouth({}, "", registre=REGISTRE, catalogue=CATALOGUE,
                                              defaut="mammouth/gpt-4.1-mini")
    assert couple is None and "MAMMOUTH_NON_EXPLICITE" in motif


def test_mammouth_explicite_passe_par_la_garde_de_cout(monkeypatch):
    import forge_free_tier_census as census
    vus = []
    orig = census.verifier_appel_mammouth

    def espion(modele, nb, mt, cat, *a, **kw):
        vus.append(modele)
        return orig(modele, nb, mt, cat, *a, **kw)

    monkeypatch.setattr(census, "verifier_appel_mammouth", espion)
    couple, motif = T.choisir_couple_mammouth({"modele": "mammouth/gpt-4.1-mini"}, "petite tache",
                                              registre=REGISTRE, catalogue=CATALOGUE)
    assert vus == ["gpt-4.1-mini"]
    assert couple == "mammouth/gpt-4.1-mini" and motif is None
    couple, motif = T.choisir_couple_mammouth({"modele": "mammouth/inconnu-x"}, "t", registre={
        "mammouth": {"models": {"inconnu-x": {"tool_call": True}}}}, catalogue=CATALOGUE)
    assert couple is None and "COUT_MAMMOUTH" in motif


def test_couple_sans_tool_call_refuse():
    couple, motif = T.choisir_couple_mammouth({"modele": "groq/sans-outils-1"}, "", registre=REGISTRE)
    assert couple is None and "TOOL_CALL_NON_DECLARE" in motif
    couple, motif = T.choisir_couple_mammouth({"modele": "groq/absent-du-registre"}, "", registre=REGISTRE)
    assert couple is None and "TOOL_CALL_NON_DECLARE" in motif


def test_registre_lu_sur_disque_jamais_telecharge(tmp_path, monkeypatch):
    f = tmp_path / "models_dev_api.json"
    f.write_text(json.dumps(REGISTRE), encoding="utf-8")
    import urllib.request

    def interdit(*a, **kw):
        raise AssertionError("telechargement interdit par tache")

    monkeypatch.setattr(urllib.request, "urlopen", interdit)
    assert T._registre_models_dev(f) == REGISTRE
    assert T._registre_models_dev(tmp_path / "absent.json") == {}


class _Reponse:
    def __init__(self, corps):
        self._corps = corps

    def read(self):
        return self._corps

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_rafraichir_models_dev_envoie_un_user_agent(tmp_path, monkeypatch):
    """Mesure 20/11 job_333ec95be8a5 : models.dev rend 403 au UA par defaut Python-urllib, 200 avec un UA explicite.
    Sans UA, le cache du garde tool_call n'est jamais ecrit et TOUTE tache MAMMOUTH part en repli (TOOL_CALL_NON_DECLARE)."""
    import urllib.request
    vus = []

    def faux_urlopen(req, timeout=None):
        vus.append(req)
        return _Reponse(json.dumps(REGISTRE).encode("utf-8"))

    monkeypatch.setattr(urllib.request, "urlopen", faux_urlopen)
    dest = tmp_path / "models_dev_api.json"
    assert T.rafraichir_registre_models_dev(chemin=dest) is True
    assert isinstance(vus[0], urllib.request.Request)
    ua = vus[0].get_header("User-agent") or ""
    assert ua and not ua.lower().startswith("python-urllib")
    assert json.loads(dest.read_text(encoding="utf-8")) == REGISTRE


def test_models_dev_rafraichi_si_absent_ou_perime(tmp_path):
    """Garde sans emetteur (20/11) : rafraichir_registre_models_dev n'avait AUCUN appelant ; le cache absent
    renvoyait toute tache MAMMOUTH en repli. Rafraichi hors tache si absent ou plus vieux que l'age max."""
    import os
    appels = []

    def lecteur(url):
        appels.append(url)
        return REGISTRE

    f = tmp_path / "models_dev_api.json"
    assert T.rafraichir_registre_models_dev_si_perime(lecteur=lecteur, chemin=f, maintenant=1000.0) == "RAFRAICHI"
    os.utime(f, (1000.0, 1000.0))
    assert T.rafraichir_registre_models_dev_si_perime(lecteur=lecteur, chemin=f, maintenant=1000.0 + 3600) == "FRAIS"
    assert T.rafraichir_registre_models_dev_si_perime(
        lecteur=lecteur, chemin=f, maintenant=1000.0 + 8 * 86400) == "RAFRAICHI"
    assert len(appels) == 2

    def casse(url):
        raise OSError("hors ligne")

    assert T.rafraichir_registre_models_dev_si_perime(lecteur=casse, chemin=tmp_path / "x.json", maintenant=1.0) == "ECHEC"


def test_demarrage_executeur_mammouth_rafraichit_models_dev(monkeypatch):
    """Par le chemin reel : main() --agent MAMMOUTH_HEADLESS rafraichit AVANT la boucle ; un autre agent, jamais."""
    vus = []
    monkeypatch.setattr(T, "_sans_fenetre_par_defaut", lambda: None)
    monkeypatch.setattr(T, "run_loop", lambda **kw: vus.append(("boucle", kw.get("agent_filter"))))
    monkeypatch.setattr(T, "rafraichir_registre_models_dev_si_perime", lambda **kw: vus.append(("models.dev",)) or "FRAIS")
    monkeypatch.setattr(sys, "argv", ["forge_task_executor.py", "--agent", "MAMMOUTH_HEADLESS"])
    T.main()
    assert vus == [("models.dev",), ("boucle", "MAMMOUTH_HEADLESS")]
    vus.clear()
    monkeypatch.setattr(sys, "argv", ["forge_task_executor.py", "--agent", "GEMINI"])
    T.main()
    assert vus == [("boucle", "GEMINI")]


def test_petit_modele_des_titres_non_mammouth_dans_la_config():
    cfg = T._lire_jsonc(ROOT / "config" / "clients" / "mammouth" / "mammouth.jsonc")
    assert cfg.get("small_model") and not str(cfg["small_model"]).lower().startswith("mammouth/")
    assert cfg.get("model") and not str(cfg["model"]).lower().startswith("mammouth/")
    assert cfg["mcp"]["nokido-oauth"]["oauth"]["clientId"] == "nkc_mammouth_code"


def test_branche_au_harnais_hors_cascade():
    assert T._delegation_pour("MAMMOUTH_HEADLESS") is T._delegate_to_mammouth
    assert T._capacite_pour("MAMMOUTH_HEADLESS") is not None
    assert "MAMMOUTH_HEADLESS" not in T._ORDRE_REPLI
    assert "MAMMOUTH_HEADLESS" not in T._ORDRE_HORS_OPENCODE


def test_service_declare_actif_sous_gardes():
    """Owner 20/11 (choix multiple, « garder actif ») : le service tourne, mais SEULEMENT si les defauts restent hors du
    provider payant et si la liste blanche des providers n'a pas ete elargie (elargir = geste owner, ce test le rappelle)."""
    import tomllib
    doc = tomllib.loads((ROOT / "proxy_deno" / "core" / "services.toml").read_text(encoding="utf-8"))
    svc = [s for s in doc["service"] if s.get("name") == "NokidoTaskExecutorMammouth"]
    assert len(svc) == 1 and svc[0]["disabled"] is False
    assert "MAMMOUTH_HEADLESS" in svc[0]["args"]
    cfg = T._lire_jsonc(ROOT / "config" / "clients" / "mammouth" / "mammouth.jsonc")
    assert set(cfg["enabled_providers"]) <= {"google", "groq", "mammouth"}


def test_defaut_gemini_flash_lite_decision_owner_20_11():
    """Owner 20/11 : groq/gpt-oss-120b refuse (reasoning_effort rejete, debit limite) -> defaut Gemini flash-lite,
    provider `google` (identifiant du registre models.dev), jamais `mammouth` par defaut."""
    cfg = T._lire_jsonc(ROOT / "config" / "clients" / "mammouth" / "mammouth.jsonc")
    assert cfg["model"] == "google/gemini-3.5-flash-lite"
    assert cfg["small_model"] == "google/gemini-3.5-flash-lite"
    assert "google" in cfg["enabled_providers"]
    assert not cfg["model"].lower().startswith("mammouth/")
    assert T.MAMMOUTH_MODELE_DEFAUT_SECOURS == "google/gemini-3.5-flash-lite"


def test_cle_gemini_transmise_par_env_absente_de_la_config(monkeypatch):
    demandes = []

    def _faux(nom):
        demandes.append(nom)
        return "cle-gemini-factice-xyz"

    monkeypatch.setattr(T, "_lire_cle_fournisseur", _faux)
    env = T._env_mammouth("google/gemini-3.5-flash-lite")
    assert env.get("GOOGLE_GENERATIVE_AI_API_KEY") == "cle-gemini-factice-xyz"
    assert demandes == ["GOOGLE_GENERATIVE_AI_API_KEY"]
    texte = (ROOT / "config" / "clients" / "mammouth" / "mammouth.jsonc").read_text(encoding="utf-8")
    assert "cle-gemini-factice-xyz" not in texte and "AIza" not in texte
