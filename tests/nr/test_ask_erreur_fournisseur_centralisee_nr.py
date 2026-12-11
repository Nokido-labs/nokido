"""NR 20/11 -- une erreur fournisseur de `ask` arrive au bus central ET (QUOTA/BUDGET/PALIER) au registre des surfaces
indisponibles, sous la cle « ASK:<FOURNISSEUR> ». INCONNU/AUTH : rien au registre. Fournisseur factice, registre en tmp_path."""
import asyncio
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

AP = pytest.importorskip("nokido_agent.app.forge_agent_proxy")
NL = pytest.importorskip("nokido_agent.app.forge_network_logger")
E = pytest.importorskip("nokido_agent.tools.forge_task_executor")


class _Echec(AP.Provider):
    name = "nr_mistral"
    model = "m-test"
    api_key_env = None

    def __init__(self, msg):
        self.msg = msg

    def is_available(self):
        return True

    async def ask(self, message, thread_messages, system_prompt, max_tokens, timeout):
        raise RuntimeError(self.msg)


@pytest.fixture()
def banc(tmp_path, monkeypatch):
    reg = tmp_path / "surfaces_indisponibles.json"
    monkeypatch.setattr(E, "_FICHIER_INDISPO", reg)
    E.reinitialiser_surfaces_indisponibles()
    evts = []
    monkeypatch.setattr(NL, "emettre_echec_ask", lambda **kw: evts.append(kw), raising=False)
    yield reg, evts
    E.reinitialiser_surfaces_indisponibles()


def _lancer(monkeypatch, msg):
    f = _Echec(msg)
    monkeypatch.setattr(AP, "get_provider", lambda nom: f if nom == "nr_mistral" else None)
    return asyncio.run(AP.ask("nr_mistral", "SECRET-PROMPT-XYZ", rag_context=False, raw=True))


@pytest.mark.parametrize("msg,statut,classe", [
    ("Error code: 402 - {'code': 'billing_api_budget_exhausted', 'message': 'budget exhausted'}", 402, "BUDGET"),
    ("Error code: 403 - {'code': 'tier_not_allowed', 'message': 'model tier_not_allowed'}", 403, "PALIER"),
])
def test_quota_budget_palier_evenement_et_registre(banc, monkeypatch, msg, statut, classe):
    reg, evts = banc
    _lancer(monkeypatch, msg)
    assert len(evts) == 1, evts
    ev = evts[0]
    assert ev["classe"] == classe and ev["statut_http"] == statut and ev["modele"] == "m-test"
    assert ev["fournisseur"] == "nr_mistral" and "duree_ms" in ev and ev.get("code_fournisseur")
    assert "SECRET-PROMPT-XYZ" not in json.dumps(ev, default=str)
    d = json.loads(reg.read_text(encoding="utf-8"))
    assert d["ASK:NR_MISTRAL"]["classe"] == classe, d


def test_erreur_inconnue_registre_intact(banc, monkeypatch):
    reg, evts = banc
    _lancer(monkeypatch, "boom: connexion coupee")
    assert len(evts) == 1 and evts[0]["classe"] == "INCONNU"
    assert not reg.exists() or json.loads(reg.read_text(encoding="utf-8")) == {}


def test_auth_registre_intact(banc, monkeypatch):
    reg, evts = banc
    _lancer(monkeypatch, "Error code: 401 - invalid api key unauthorized")
    assert len(evts) == 1
    assert not reg.exists() or json.loads(reg.read_text(encoding="utf-8")) == {}
