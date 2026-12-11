"""NR 27/11 (choix owner : « 2e executeur ANTIGRAVITY_GCP », agent distinct, agy ordinaire intact).

Contrat :
- une tache agent=ANTIGRAVITY_GCP part par la voie agy (delegation EXECUTANTE), jamais volee par l'executeur generique ;
- l'instance GCP bat SON pouls et est suspendue sous SON nom (jamais celui d'ANTIGRAVITY : signal != preuve de vie) ;
- le slot `gcp` parle a Vertex par ADC : _env_agy redirige APPDATA, donc GOOGLE_APPLICATION_CREDENTIALS doit viser le
  fichier ADC de l'APPDATA REEL (ordre ADC, doc GCP ingeree 27/11) ; ADC ou projet absents = refus DIT ;
- le slot a son client OAuth pre-inscrit nkc_agy_headless_gcp (sinon il retombe en DCR / partage un jeton).
"""
import pytest

try:
    from nokido_agent.tools import forge_task_executor as te
except ImportError:  # repli checkout
    import forge_task_executor as te

try:
    from nokido_agent.app import forge_oauth_clients as oc
except ImportError:
    import forge_oauth_clients as oc


@pytest.fixture(autouse=True)
def _slot_gcp_ouvert(tmp_path, monkeypatch):
    """Ces tests decrivent le mecanisme du slot OUVERT. La coupure owner du 01/12 (config/agy_gcp.json, free tier
    termine) a son propre NR : test_coupure_gcp_nr."""
    monkeypatch.setattr(te, "AGY_GCP_CONFIG", tmp_path / "agy_gcp_absent.json")


def test_agent_gcp_delegue_a_agy_et_protege_du_vol():
    assert te.AGY_GCP_AGENT == "ANTIGRAVITY_GCP"
    assert te.AGY_GCP_AGENT in te._AGY_DELEGATE_AGENTS
    assert "ANTIGRAVITY" in te._AGY_DELEGATE_AGENTS
    assert te.AGY_GCP_AGENT in te._INTERACTIVE_FLOOR


def test_instance_agy_de_la_tache():
    assert te._agent_agy({"agent": "antigravity_gcp"}) == "ANTIGRAVITY_GCP"
    assert te._agent_agy({"agent": "ANTIGRAVITY"}) == "ANTIGRAVITY"
    assert te._agent_agy({"agent": "WORKER_CODE"}) == "ANTIGRAVITY"
    assert te._agent_agy({"agent": None}) == "ANTIGRAVITY"


def test_pouls_distinct():
    assert te._hb_file("ANTIGRAVITY_GCP") != te._hb_file("ANTIGRAVITY")


# 01/12 : depuis le garde du 29/11 (_magasin_vide), un magasin `{}` = slot NON autorise. Ces tests decrivent un slot
# AUTORISE : le magasin factice doit porter une entree (valeur fictive, jamais un jeton).
_MAGASIN_FACTICE = '{"nkc_factice": {"etat": "consenti"}}'


def _adc(tmp_path):
    appdata = tmp_path / "Roaming"
    f = appdata / "gcloud" / "application_default_credentials.json"
    f.parent.mkdir(parents=True)
    f.write_text("{}", encoding="utf-8")
    return appdata, f


def test_env_vertex_par_adc_de_l_appdata_reel(tmp_path):
    appdata, f = _adc(tmp_path)
    env = te._env_vertex_gcp({"APPDATA": str(appdata), "LAFORGE_AGY_GCP_PROJECT": "projet-test"})
    assert env["GOOGLE_APPLICATION_CREDENTIALS"] == str(f)
    assert env["GOOGLE_GENAI_USE_VERTEXAI"] == "true"
    assert env["AGY_ADC_AUTH"] == "true"
    assert env["GOOGLE_CLOUD_PROJECT"] == env["GOOGLE_CLOUD_QUOTA_PROJECT"] == "projet-test"
    assert env["GOOGLE_CLOUD_LOCATION"] == "global"


def test_env_vertex_refuse_sans_adc_ou_sans_projet(tmp_path):
    with pytest.raises(te.SlotHeadlessNonAutorise, match="ADC"):
        te._env_vertex_gcp({"APPDATA": str(tmp_path), "LAFORGE_AGY_GCP_PROJECT": "p"})
    appdata, _f = _adc(tmp_path)
    with pytest.raises(te.SlotHeadlessNonAutorise, match="projet"):
        te._env_vertex_gcp({"APPDATA": str(appdata)})


def test_slot_gcp_ajoute_vertex_et_garde_le_profil_dedie(tmp_path, monkeypatch):
    appdata, f = _adc(tmp_path)
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.setenv("LAFORGE_AGY_GCP_PROJECT", "projet-test")
    monkeypatch.setattr(te, "_PROFILS_HEADLESS", tmp_path / "profils")
    magasin = tmp_path / "profils" / "agy_gcp" / ".gemini" / "antigravity-cli" / "mcp_oauth_tokens.json"
    magasin.parent.mkdir(parents=True)
    magasin.write_text(_MAGASIN_FACTICE, encoding="utf-8")
    env = te._env_agy("gcp")
    assert env["USERPROFILE"] == str(tmp_path / "profils" / "agy_gcp")
    assert env["GOOGLE_APPLICATION_CREDENTIALS"] == str(f)  # APPDATA redirige, ADC du compte reel
    assert env["APPDATA"] != str(appdata)


def test_slot_ordinaire_sans_vertex(tmp_path, monkeypatch):
    monkeypatch.setattr(te, "_PROFILS_HEADLESS", tmp_path / "profils")
    magasin = tmp_path / "profils" / "agy_1" / ".gemini" / "antigravity-cli" / "mcp_oauth_tokens.json"
    magasin.parent.mkdir(parents=True)
    magasin.write_text(_MAGASIN_FACTICE, encoding="utf-8")
    env = te._env_agy("1")
    assert "GOOGLE_GENAI_USE_VERTEXAI" not in env and "GOOGLE_APPLICATION_CREDENTIALS" not in env


def test_identite_ring1_headless_du_slot_gcp():
    import json
    from pathlib import Path

    reg = json.loads((Path(te.ROOT) / "config" / "agent_identities.json").read_text(encoding="utf-8"))

    def _cherche(d, cle):
        if isinstance(d, dict):
            if cle in d:
                return d[cle]
            for v in d.values():
                r = _cherche(v, cle)
                if r is not None:
                    return r
        return None

    ident = _cherche(reg, "OAUTH_NKC_AGY_HEADLESS_GCP")
    assert ident is not None, "identite du slot gcp absente du registre"
    assert ident["ring"] == 1 and ident["surface"] == "headless" and ident["kind"] == "oauth_client"


def test_slot_gcp_ignore_le_quota_de_l_abonnement(monkeypatch):
    """27/11 (job_bcb76e6f, journal NokidoTaskExecutorAntigravityGcp l.131) : le modele force Neon etait marque
    INDISPONIBLE par le quota de l'ABONNEMENT agy (« Individual quota reached… upgrade your subscription ») et la
    tache L repliait sur gemini-3.8-flash-medium -- alors que le slot gcp paie en credits Vertex, hors abonnement."""
    monkeypatch.setenv("LAFORGE_AGY_MODEL", "gemini-pro-orchestrator-neon")
    monkeypatch.setattr(te, "surface_est_indisponible", lambda *_a, **_k: "Individual quota reached", raising=False)
    monkeypatch.setattr(te, "_etat_quota_modele_agy", lambda *_a, **_k: "quota_reached", raising=False)
    monkeypatch.setenv("LAFORGE_AGY_SLOT", "gcp")
    assert te._modele_agy("taille: L") == "gemini-pro-orchestrator-neon"
    monkeypatch.setenv("LAFORGE_AGY_SLOT", "1")  # l'abonnement, lui, garde son repli (LA table, 01/12)
    assert te._modele_agy("taille: L") == "gemini-4-hydrogen-high"


def test_client_preinscrit_du_slot_gcp():
    c = oc.clients_preinscrits(config_surfaces={})
    assert "nkc_agy_headless_gcp" in c
    assert c["nkc_agy_headless_gcp"]["token_endpoint_auth_method"] == "none"
    assert te._config_profil_agy("gcp").count("nkc_agy_headless_gcp") == 1
