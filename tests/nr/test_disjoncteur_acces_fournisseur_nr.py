"""NR 07/12 : un fournisseur dont l'ACCES est refuse (agy : « authentication failed or timed out ») est exclu comme un
quota epuise, pendant le TTL de l'organe de digestion (forge_veille_digest._EPUISES_TTL_S), et l'exclusion est DATEE.

Mesure qui l'a motive (job_6a607e1a3f5e) : NokidoWatchAgent rappelait gemini_cli ~130 fois par heure depuis le 06/12,
chaque appel echouant apres 60 s (quota AGY epuise, auth refusee) : quota brule et digestion ralentie. La cause etait
classee APPLICATIF/TRANSPORT, jamais exclue ; et `_EPUISES.add` sans `_EPUISES_TS` rendait l'exclusion d'un 429 soit
eternelle, soit purgee aussitot.
"""
from nokido_agent.app import forge_agent_proxy as fap
from nokido_agent.app import forge_veille_digest as D
from nokido_agent.app import forge_watch_agent as W

_AUTH = "echec rendu par la CLI : authentication failed or timed out"


def _brancher(monkeypatch, reponses):
    appels = []

    async def _ask(provider, prompt, **_k):
        appels.append(provider)
        r = reponses[provider]
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(fap, "ask", _ask)
    monkeypatch.setattr("nokido_agent.app.forge_semantic_firewall.redact_text", lambda t, **_k: t)
    monkeypatch.setattr(W, "_palier_jure", lambda f, t: (None, None))
    monkeypatch.setattr(D, "_EPUISES", set())
    monkeypatch.setattr(D, "_EPUISES_TS", 0.0)
    return appels


def test_acces_refuse_en_erreur_exclut_le_fournisseur(monkeypatch):
    appels = _brancher(monkeypatch, {"agy": {"error": _AUTH}, "bon": {"text": "ok"}})
    m = {}
    assert W._llm_grand_modele("p", fournisseurs=("agy", "bon"), meta=m) == "ok"
    assert [c["cause"] for c in m["causes"]] == ["ACCES"], m["causes"]
    assert W._llm_grand_modele("p", fournisseurs=("agy", "bon"), meta={}) == "ok"
    assert appels == ["agy", "bon", "bon"], appels
    assert D._EPUISES_TS > 0


def test_acces_refuse_leve_exclut_le_fournisseur(monkeypatch):
    appels = _brancher(monkeypatch, {"agy": fap.EchecSortieCLI(_AUTH), "bon": {"text": "ok"}})
    W._llm_grand_modele("p", fournisseurs=("agy", "bon"), meta={})
    W._llm_grand_modele("p", fournisseurs=("agy", "bon"), meta={})
    assert appels == ["agy", "bon", "bon"], appels


def test_quota_date_son_exclusion(monkeypatch):
    _brancher(monkeypatch, {"q": {"error": "429 quota"}, "bon": {"text": "ok"}})
    W._llm_grand_modele("p", fournisseurs=("q", "bon"), meta={})
    D._purger_epuises()
    assert "q" in D._EPUISES and D._EPUISES_TS > 0  # date fraiche : pas purge aussitot


def test_exclusion_expiree_retente(monkeypatch):
    appels = _brancher(monkeypatch, {"agy": {"text": "revenu"}, "bon": {"text": "ok"}})
    D._EPUISES.add("agy")
    monkeypatch.setattr(D, "_EPUISES_TS", 1.0)  # au-dela du TTL
    assert W._llm_grand_modele("p", fournisseurs=("agy", "bon"), meta={}) == "revenu"
    assert appels == ["agy"], appels


def test_transport_ordinaire_n_exclut_pas(monkeypatch):
    appels = _brancher(monkeypatch, {"agy": TimeoutError("lent"), "bon": {"text": "ok"}})
    W._llm_grand_modele("p", fournisseurs=("agy", "bon"), meta={})
    W._llm_grand_modele("p", fournisseurs=("agy", "bon"), meta={})
    assert appels == ["agy", "bon", "agy", "bon"], appels
