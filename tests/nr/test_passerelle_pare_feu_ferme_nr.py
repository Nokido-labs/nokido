"""NR 01/12 -- passerelle OpenAI (tools/forge_openai_proxy.py) : un pare-feu ABSENT ou ILLISIBLE ferme la porte.

Decision owner 01/12 « fermer + reparer » (regle d'or 4 : jamais d'envoi LLM sans pre/post_flight ; constitution : un
etat ILLISIBLE ne se range jamais du cote sain). Avant : `_fw()` memorisait un echec d'import pour toute la vie du
processus (`_FW_TRIED`), puis les voies outils ET texte sautaient pre/post_flight (`if fw is not None` / `return None`) ;
`responses()` avalait une exception de post_flight (reponse non controlee, alias non restitues) ; `_fw()` importait
`nokido_agent` sans la racine au sys.path (meme trou que les hooks du 01/12, 8480952c1).
"""
from __future__ import annotations

import ast
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = (ROOT / "tools" / "forge_openai_proxy.py").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def proxy():
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location("forge_openai_proxy_nr_ff", ROOT / "tools" / "forge_openai_proxy.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


VOIE_LOCALE = {"local": True, "fournisseur": "ollama"}


def test_voie_outils_entree_refusee_sans_pare_feu(proxy, monkeypatch):
    monkeypatch.setattr(proxy, "_fw", lambda: None)
    motif = proxy._pare_feu_entree([{"role": "user", "content": "bonjour"}], VOIE_LOCALE)
    assert motif and "ILLISIBLE" in motif


def test_voie_outils_sortie_refusee_sans_pare_feu(proxy, monkeypatch):
    monkeypatch.setattr(proxy, "_fw", lambda: None)
    motif = proxy._pare_feu_sortie({"content": "ok", "tool_calls": [{"function": {"name": "run", "arguments": "{}"}}]})
    assert motif and "ILLISIBLE" in motif


def test_aucune_voie_texte_ne_saute_le_pare_feu():
    assert "if fw is not None" not in SRC, "une voie saute encore pre/post_flight quand le pare-feu manque"
    assert "return None  # passerelle DEGRADE" not in SRC


def test_exception_de_post_flight_jamais_avalee():
    arbre = ast.parse(SRC)
    for f in ast.walk(arbre):
        if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and f.name == "responses":
            for t in ast.walk(f):
                if isinstance(t, ast.Try) and "post_flight" in ast.unparse(t.body[0] if t.body else t):
                    for h in t.handlers:
                        corps = ast.unparse(h)
                        assert "_openai_error" in corps, "exception de post_flight avalee : %s" % corps[:200]


def test_echec_d_import_retente_et_non_memorise(proxy, monkeypatch):
    appels = {"n": 0}

    def charge_ko():
        appels["n"] += 1
        raise ImportError("simule")

    monkeypatch.setattr(proxy, "_charger_pare_feu", charge_ko)
    monkeypatch.setattr(proxy, "_FW", None)
    monkeypatch.setattr(proxy, "_FW_ESSAI", 0.0)
    assert proxy._fw() is None and appels["n"] == 1
    assert proxy._FW_ERREUR and "ImportError" in proxy._FW_ERREUR
    sentinelle = object()
    monkeypatch.setattr(proxy, "_charger_pare_feu", lambda: sentinelle)
    monkeypatch.setattr(proxy, "_FW_ESSAI", 0.0)  # delai de nouvelle tentative ecoule
    assert proxy._fw() is sentinelle


def test_import_du_pare_feu_prepare_la_racine():
    arbre = ast.parse(SRC)
    f = next(n for n in ast.walk(arbre) if isinstance(n, ast.FunctionDef) and n.name == "_charger_pare_feu")
    corps = ast.unparse(f)
    assert "str(ROOT)" in corps and ".path.insert(" in corps, "racine Nokido absente du sys.path avant nokido_agent"
    assert corps.index(".path.insert(") < corps.index("nokido_agent"), "insertion APRES l'import"


def test_health_expose_l_etat_du_pare_feu(proxy, monkeypatch):
    import asyncio
    import json
    monkeypatch.setattr(proxy, "_fw", lambda: None)
    r = asyncio.run(proxy.health(None))
    assert json.loads(r.body)["firewall"] == "ILLISIBLE"
