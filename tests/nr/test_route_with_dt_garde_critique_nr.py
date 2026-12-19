"""B90-1 lot 2 etape 1 : route_with_dt applique la garde anti-Goodhart (b6cf55931).

Mesure 16/12 (job_608f2d30d82a) : CRITICAL_TASKS = architecture, critical_code, design_decision, security_audit ;
HARD_RULES couvre les trois autres, PAS critical_code -> l'etage SNN ou le DT pouvait l'envoyer a groq/ollama."""
from nokido_agent.app import forge_llm_router, forge_llm_router_dt as dt


def _snn_et_dt_vers_groq(monkeypatch):
    monkeypatch.setattr(dt, "_snn_router", lambda: None)
    monkeypatch.setattr(dt, "predict", lambda prompt, task_type: ("groq", 0.99))


def test_critical_code_ne_part_jamais_vers_un_fournisseur_non_capable(monkeypatch):
    _snn_et_dt_vers_groq(monkeypatch)
    provider, conf, source = dt.route_with_dt("critical_code", "corrige ce module de securite")
    assert provider in ("gemini", "claude"), (provider, source)
    assert source == "garde_critique"


def test_tache_non_critique_inchangee(monkeypatch):
    _snn_et_dt_vers_groq(monkeypatch)
    assert dt.route_with_dt("chat", "bonjour")[0] == "groq"


def test_garde_illisible_ferme_sur_claude(monkeypatch):
    _snn_et_dt_vers_groq(monkeypatch)

    def casse(*a, **k):
        raise RuntimeError("garde en panne")
    monkeypatch.setattr(forge_llm_router, "garde_tache_critique", casse)
    assert dt.route_with_dt("critical_code", "x")[0] == "claude"
