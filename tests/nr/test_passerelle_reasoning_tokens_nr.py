"""NR 04/12 : la passerelle :7777 transmet les jetons de RAISONNEMENT a token_usage.

Mesure du 04/12 (job_b89dddfc2034) : 250 appels de Nod a nemotron, sortie mediane 1 502 jetons, mais la
colonne `reasoning_tokens` restait vide -- `_compter_jetons` ne passait pas
`usage.completion_tokens_details.reasoning_tokens` a `log_call`. La part raisonnement / contenu etait ILLISIBLE.
Absent du rapport du fournisseur = None (NON MESURE), jamais un zero.
"""
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))


def _appel(monkeypatch, usage):
    import forge_openai_proxy as p

    vu = {}
    faux = types.ModuleType("nokido_agent.app.forge_token_monitor")
    faux.log_call = lambda **kw: vu.update(kw)
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_token_monitor", faux)
    etat = p._compter_jetons({"fournisseur": "nvidia", "servi": "nvidia/modele"}, {"usage": usage}, 1300.0, "r1")
    return etat, vu


def test_les_jetons_de_raisonnement_rapportes_atteignent_token_usage(monkeypatch):
    etat, vu = _appel(monkeypatch, {"prompt_tokens": 10, "completion_tokens": 150,
                                    "completion_tokens_details": {"reasoning_tokens": 90}})
    assert etat == "COMPTE"
    assert vu["reasoning_tokens"] == 90


def test_sans_detail_le_raisonnement_reste_non_mesure(monkeypatch):
    etat, vu = _appel(monkeypatch, {"prompt_tokens": 10, "completion_tokens": 150})
    assert etat == "COMPTE"
    assert vu.get("reasoning_tokens") is None


def test_un_detail_mal_forme_ne_casse_pas_le_comptage(monkeypatch):
    etat, vu = _appel(monkeypatch, {"prompt_tokens": 10, "completion_tokens": 150,
                                    "completion_tokens_details": "illisible"})
    assert etat == "COMPTE"
    assert vu.get("reasoning_tokens") is None
