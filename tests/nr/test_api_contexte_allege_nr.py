"""NR : contexte allege cote serveur sur la boucle API Messages (consigne owner 08/12). Sans reseau.

Le faux serveur SIMULE la semantique documentee (context-editing, clear_at) : les tokens mesures ici
ne sont pas une mesure de l'API reelle.
"""

from __future__ import annotations

import copy
import io
import json
import urllib.request

import pytest

from nokido_agent.app import forge_cli_harness as fch
from nokido_agent.app import forge_secrets as fs
from nokido_agent.tools import evolutionary_engine as ee

SAVOIR = "SAVOIR-INJECTE " * 40
COMPACTION = {"type": "compaction", "content": "resume opaque", "champ_inconnu": [1, 2]}
OUTILS = ["ast_surgeon", "forge_read", "forge_read", "forge_read", "forge_read"]


def _rendu(corps: dict) -> list:
    """Ce que le modele verrait, selon la documentation."""
    msgs = copy.deepcopy(corps["messages"])
    vus = []
    for i, m in enumerate(msgs):
        if m.get("clear_at") == "next_user_message" and any(x["role"] == "user" for x in msgs[i + 1 :]):
            continue
        vus.append(m)
    for edit in corps.get("context_management", {}).get("edits", []):
        if edit["type"] != "clear_tool_uses_20250919" or len(json.dumps(vus)) // 4 <= edit["trigger"]["value"]:
            continue
        noms = {b["id"]: b["name"] for m in vus if isinstance(m["content"], list)
                for b in m["content"] if b.get("type") == "tool_use"}
        gardes = list(noms)[-edit["keep"]["value"] :]
        for m in vus:
            for b in m["content"] if isinstance(m["content"], list) else []:
                ident = b.get("tool_use_id")
                if ident and ident not in gardes and noms[ident] not in edit["exclude_tools"]:
                    b["content"] = "[efface]"
    return vus


class FauxServeur:
    def __init__(self, nb_outils: int):
        self.nb_outils = nb_outils
        self.corps: list[dict] = []
        self.entetes: list[dict] = []
        self.tokens: list[int] = []

    def urlopen(self, req, timeout=None):
        corps = json.loads(req.data)
        self.corps.append(corps)
        self.entetes.append({k.lower(): v for k, v in req.header_items()})
        self.tokens.append(len(json.dumps(_rendu(corps))) // 4)
        n = len(self.corps) - 1
        if n < self.nb_outils:
            bloc = {"type": "tool_use", "id": f"tu_{n}", "name": OUTILS[n], "input": {}}
            contenu = ([COMPACTION] if n == 0 else []) + [bloc]
            rep = {"stop_reason": "tool_use", "content": contenu}
        else:
            rep = {"stop_reason": "end_turn", "content": [{"type": "text", "text": "fini"}]}
        rep["usage"] = {"input_tokens": self.tokens[-1]}
        return io.BytesIO(json.dumps(rep).encode())


def _jouer(monkeypatch, *, nb_outils=4, inject=True, modele=None, allege=True, seuil_clear="500", seuil_compact=None):
    serveur = FauxServeur(nb_outils)
    monkeypatch.setattr(urllib.request, "urlopen", serveur.urlopen)
    monkeypatch.setattr(fch, "api_claude_interdite", lambda: False)
    monkeypatch.setattr(fs, "get_secret", lambda _k: "cle-factice")
    monkeypatch.setattr(ee.MultiLLMBridge, "_execute_tool_locally", classmethod(lambda cls, n, i: "R" * 4000))
    for var, val in (
        ("LAFORGE_EE_CLAUDE_MODEL", modele),
        ("LAFORGE_CLAUDE_CONTEXTE_ALLEGE", None if allege else "0"),
        ("LAFORGE_CLAUDE_CLEAR_SEUIL", seuil_clear),
        ("LAFORGE_CLAUDE_COMPACT_SEUIL", seuil_compact),
    ):
        if val is None:
            monkeypatch.delenv(var, raising=False)
        else:
            monkeypatch.setenv(var, val)
    assert ee.MultiLLMBridge._call_claude("consigne", 0.2, inject, SAVOIR) == "fini"
    return serveur


def _edits(corps):
    return {e["type"]: e for e in corps["context_management"]["edits"]}


def test_clear_tool_uses_et_compaction_actives(monkeypatch):
    s = _jouer(monkeypatch)
    for corps, entetes in zip(s.corps, s.entetes):
        edits = _edits(corps)
        clear = edits["clear_tool_uses_20250919"]
        assert clear["keep"] == {"type": "tool_uses", "value": 3}
        assert clear["exclude_tools"] == ["ast_surgeon"]
        assert edits["compact_20260112"]["trigger"] == {"type": "input_tokens", "value": 150000}
        assert "context-management-2025-06-27" in entetes["anthropic-beta"]
        assert "compact-2026-01-12" in entetes["anthropic-beta"]


@pytest.mark.parametrize("pose,attendu", [("80000", 80000), ("5000", 50000), ("abc", 150000)])
def test_seuil_compaction_configurable_et_borne(monkeypatch, pose, attendu):
    s = _jouer(monkeypatch, seuil_compact=pose)
    assert _edits(s.corps[0])["compact_20260112"]["trigger"]["value"] == attendu


def test_bloc_compaction_renvoye_tel_quel(monkeypatch):
    s = _jouer(monkeypatch)
    assistant = next(m for m in s.corps[1]["messages"] if m["role"] == "assistant")
    assert assistant["content"][0] == COMPACTION


def test_outils_au_format_messages_api(monkeypatch):
    s = _jouer(monkeypatch)
    for outil in s.corps[0]["tools"]:
        assert set(outil) == {"name", "description", "input_schema"}


def test_injection_en_systeme_ephemere(monkeypatch):
    s = _jouer(monkeypatch, modele="claude-sonnet-5-5")
    for corps, entetes in zip(s.corps, s.entetes):
        msgs = corps["messages"]
        assert msgs[0] == {"role": "user", "content": "consigne"}
        assert msgs[-1]["role"] == "system" and msgs[-1]["clear_at"] == "next_user_message"
        assert msgs[-2]["role"] == "user"
        # une seule copie devant le modele, a chaque tour
        assert json.dumps(_rendu(corps)).count("Documentation context") == 1
        assert "mid-conversation-system-clear-at-2026-08-21" in entetes["anthropic-beta"]
        assert "temperature" not in corps


def test_modele_sans_systeme_en_cours_de_conversation(monkeypatch):
    """claude-sonnet-4-6 (defaut) : pas de role system dans messages, sinon 400."""
    s = _jouer(monkeypatch)
    assert s.corps[0]["model"] == "claude-sonnet-4-6"
    assert all(m["role"] != "system" for c in s.corps for m in c["messages"])
    assert s.corps[0]["messages"][0]["content"].startswith("Documentation context:")
    assert "mid-conversation" not in s.entetes[0]["anthropic-beta"]


def test_sans_outils_pas_d_effacement_d_outils(monkeypatch):
    s = _jouer(monkeypatch, nb_outils=0, inject=False)
    assert "context_management" not in s.corps[0]
    assert "anthropic-beta" not in s.entetes[0]


def test_resultat_de_preuve_jamais_efface(monkeypatch):
    """ast_surgeon est le plus ancien : hors des 3 gardes, mais protege."""
    s = _jouer(monkeypatch)
    assert "[efface]" not in json.dumps(_rendu(s.corps[4]))


def test_mesure_avant_apres(monkeypatch):
    monkeypatch.setitem(globals(), "OUTILS", ["forge_read", "ast_surgeon", "forge_read", "forge_read"])
    avant = _jouer(monkeypatch, allege=False).tokens
    apres = _jouer(monkeypatch).tokens
    print(f"\ninput_tokens simules par tour : avant={avant} apres={apres}")
    assert len(avant) == len(apres) == 5
    assert avant[:4] == apres[:4]  # rien a effacer tant que <= 3 resultats effacables
    assert apres[4] < avant[4] - 900  # le plus ancien resultat non protege est efface
