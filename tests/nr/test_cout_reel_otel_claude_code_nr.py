"""NR : cout reel des surfaces Claude Code par OTel (consigne owner 08/12).

Spans factices -> agregat juste ; aucun span -> ILLISIBLE (jamais 0) ; aucun contenu exporte ni rendu.
Aucun appel reel a OpenObserve ni au coffre.
"""
import calendar
import json

from nokido_agent.app import forge_quota_tracker as qt
from nokido_agent.tools import forge_claude_otel as co

JOUR = "2026-12-08"
TS_US = calendar.timegm((2026, 12, 8, 12, 0, 0)) * 1_000_000


def _span(**sur):
    s = {"_timestamp": TS_US, "operation_name": "claude_code.llm_request", "nokido_surface": "headless_oauth",
         "gen_ai_response_model": "claude-sonnet-5-5", "input_tokens": 10, "output_tokens": 5,
         "cache_read_tokens": 100, "cache_creation_tokens": 20}
    s.update(sur)
    return {k: v for k, v in s.items() if v is not None}


def test_agregat_par_surface_modele_jour():
    r = co.agreger_spans([_span(), _span(), _span(nokido_surface="headless_api")])
    assert r["etat"] == "MESURE"
    lignes = {(l["surface"], l["modele"], l["jour_utc"]): l for l in r["lignes"]}
    l = lignes[("headless_oauth", "claude-sonnet-5-5", JOUR)]
    assert (l["appels"], l["entree_hors_cache"], l["cache_lecture"], l["cache_creation"], l["sortie"]) == (
        2, 20, 200, 40, 10)
    assert l["entree_totale"] == 260
    assert ("headless_api", "claude-sonnet-5-5", JOUR) in lignes


def test_gen_ai_input_inclut_le_cache_jamais_compte_deux_fois():
    s = _span(input_tokens=None, output_tokens=None, cache_read_tokens=None, cache_creation_tokens=None,
              gen_ai_usage_input_tokens=130, gen_ai_usage_output_tokens=5,
              gen_ai_usage_cache_read_input_tokens=100, gen_ai_usage_cache_write_input_tokens=20)
    l = co.agreger_spans([s])["lignes"][0]
    assert (l["entree_totale"], l["entree_hors_cache"]) == (130, 10)


def test_aucun_span_ou_source_muette_est_illisible_jamais_zero():
    for spans in ([], None):
        r = co.agreger_spans(spans)
        assert r["etat"] == "ILLISIBLE" and r["raison"]
        assert "lignes" not in r


def test_span_incomplet_compte_illisible_et_surface_absente_nommee():
    r = co.agreger_spans([_span(output_tokens=None)])
    assert r["etat"] == "ILLISIBLE" and r["spans_illisibles"] == 1
    r = co.agreger_spans([_span(nokido_surface=None), _span(gen_ai_response_model=None)])
    assert r["lignes"][0]["surface"] == "inconnue" and r["spans_illisibles"] == 1
    assert r["complet"] is False and co.agreger_spans([_span()])["complet"] is True


def test_en_tete_pour_les_surfaces_owner_sans_secret_sur_disque(capsys, monkeypatch):
    monkeypatch.setattr(co, "_secret", lambda: "mdp-factice")
    assert co.main(["--emit-headers"]) == 0
    assert json.loads(capsys.readouterr().out)["Authorization"].startswith("Basic ")
    monkeypatch.setattr(co, "_secret", lambda: None)
    assert co.main(["--emit-headers"]) == 1


def test_journal_d_authentification_sans_en_tete(monkeypatch, tmp_path):
    from nokido_agent.app import forge_cli_harness as h

    monkeypatch.setattr(h, "_JOURNAL_AUTH", tmp_path / "auth.jsonl")
    env = co.env_telemetrie("headless_oauth", secret="mdp-factice")
    h._journaliser_auth("claude_abo", env)
    assert "Basic" not in (tmp_path / "auth.jsonl").read_text(encoding="utf-8")


def test_aucun_attribut_de_contenu_rendu():
    s = _span(user_prompt="SECRET_P", response_model_output="SECRET_R", tool_input="SECRET_T")
    assert "SECRET" not in json.dumps(co.agreger_spans([s]))


def test_environnement_des_surfaces_sans_export_de_contenu():
    env = co.env_telemetrie("headless_oauth", secret="mdp-factice")
    assert env["CLAUDE_CODE_ENABLE_TELEMETRY"] == "1" and env["CLAUDE_CODE_ENHANCED_TELEMETRY_BETA"] == "1"
    assert env["OTEL_TRACES_EXPORTER"] == "otlp"
    assert env["OTEL_METRICS_EXPORTER"] == env["OTEL_LOGS_EXPORTER"] == "none"
    assert env["OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"] == "http://127.0.0.1:5080/api/default/v1/traces"
    assert env["OTEL_RESOURCE_ATTRIBUTES"] == "nokido.surface=headless_oauth"
    for k in co.VARS_CONTENU:
        assert env[k] == "0"
    assert co.env_telemetrie("headless_api", secret=None) == {}


def test_harness_pose_la_surface_et_coupe_le_contenu(monkeypatch):
    from nokido_agent.app import forge_cli_harness as h

    monkeypatch.setattr(co, "_secret", lambda: "mdp-factice")
    monkeypatch.delenv("OTEL_SDK_DISABLED", raising=False)
    # collecteur absent ou interrupteur standard : environnement intact
    monkeypatch.setattr(co, "collecteur_present", lambda: False)
    env = {}
    h._poser_telemetrie("claude_abo", env)
    assert env == {}
    monkeypatch.setattr(co, "collecteur_present", lambda: True)
    monkeypatch.setenv("OTEL_SDK_DISABLED", "true")
    h._poser_telemetrie("claude_abo", env)
    assert env == {}
    monkeypatch.delenv("OTEL_SDK_DISABLED")
    env = {"OTEL_LOG_USER_PROMPTS": "1", "ENABLE_BETA_TRACING_DETAILED": "1"}
    h._poser_telemetrie("claude_abo", env)
    assert env["OTEL_RESOURCE_ATTRIBUTES"] == "nokido.surface=headless_oauth"
    assert env["OTEL_LOG_USER_PROMPTS"] == "0" and "ENABLE_BETA_TRACING_DETAILED" not in env
    env = {"ANTHROPIC_API_KEY": "x"}
    h._poser_telemetrie("claude_api", env)
    assert env["OTEL_RESOURCE_ATTRIBUTES"] == "nokido.surface=headless_api"
    env = {}
    h._poser_telemetrie("vibe", env)
    assert env == {}


def test_lecture_tronquee_ou_en_panne_est_illisible():
    def panne(req, timeout):
        raise OSError("refus")

    assert co.mesurer_jour(JOUR, secret="x", ouvrir=panne)["etat"] == "ILLISIBLE"
    assert co.mesurer_jour(JOUR, secret=None)["etat"] == "ILLISIBLE"

    class Rep:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps({"hits": [_span()], "total": 2}).encode()

    assert co.mesurer_jour(JOUR, secret="x", ouvrir=lambda req, timeout: Rep())["etat"] == "ILLISIBLE"


def test_observateur_a_cote_de_l_estimation(monkeypatch):
    monkeypatch.setattr(qt, "_local_usage_today", lambda provider_filter="": {"ok": True, "rows": []})
    monkeypatch.setattr(qt, "_provider_score", lambda provider: {"ok": False})
    monkeypatch.setattr(qt, "_fetch_openrouter", lambda: {"ok": False})
    monkeypatch.setattr(co, "mesurer_jour", lambda *a, **k: co.agreger_spans([_span()]))
    q = qt.get_quota("claude", fetch_live=True)
    assert q["mesure_otel"]["etat"] == "MESURE" and "local_24h" in q
    q = qt.get_quota("claude")
    assert q["mesure_otel"]["etat"] == "ILLISIBLE"
    assert "mesure_otel" not in qt.get_quota("groq")
