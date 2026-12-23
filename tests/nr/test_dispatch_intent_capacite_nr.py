"""NR EXG-C20 : capacite de l'appelant dans dispatch_intent (drapeau OBSERVER/IMPOSER)."""

from __future__ import annotations

import logging
import pytest

from nokido_agent.app import forge_trajectory as ft


def _make_intent(method: str, params: dict | None = None, intent_id: str = "1") -> dict:
    return {
        "jsonrpc": "2.0",
        "id": intent_id,
        "method": method,
        "params": params or {},
    }


@pytest.mark.asyncio
async def test_methode_hors_allowed_methods_refusee_meme_si_enregistree(monkeypatch):
    """IMPOSER : une methode hors ALLOWED_METHODS (ex. forge_call_dynamic) est refusee meme si enregistree."""
    called = False

    async def _fake_dispatcher(params):
        nonlocal called
        called = True
        return {"ok": True}

    monkeypatch.setitem(ft._dispatchers, "forge_call_dynamic", _fake_dispatcher)
    monkeypatch.setenv("NOKIDO_DISPATCH_CAPACITE", "imposer")

    res = await ft.dispatch_intent(_make_intent("forge_call_dynamic"), capacite=10)
    assert called is False
    assert "error" in res
    assert res["error"]["code"] == -32003


@pytest.mark.asyncio
async def test_methode_hors_liste_en_observer_appelee_et_journalisee(monkeypatch, caplog):
    """20/12 : SPEC EXG-C20, drapeau OBSERVER par defaut pour TOUT le controle. La livraison AGY imposait deja le
    refus hors liste : forge_call_dynamic, enregistre mais non liste, cessait de marcher avant toute mesure du bruit."""
    called = False

    async def _fake_dispatcher(params):
        nonlocal called
        called = True
        return {"ok": True}

    monkeypatch.setitem(ft._dispatchers, "forge_call_dynamic", _fake_dispatcher)
    monkeypatch.delenv("NOKIDO_DISPATCH_CAPACITE", raising=False)
    with caplog.at_level(logging.WARNING):
        await ft.dispatch_intent(_make_intent("forge_call_dynamic"), capacite=10)
    assert called is True
    assert "hors ALLOWED_METHODS" in caplog.text


@pytest.mark.asyncio
async def test_ring_requis_lu_dans_allowed_methods(monkeypatch):
    """Le ring exige est celui DECLARE par ALLOWED_METHODS (embed : 2), pas une table parallele."""
    vus = []

    async def _fake_embed(params):
        vus.append(params)
        return {"ok": True}

    monkeypatch.setitem(ft._dispatchers, "embed", _fake_embed)
    monkeypatch.setenv("NOKIDO_DISPATCH_CAPACITE", "imposer")
    assert ft.ALLOWED_METHODS["embed"]["ring"] == 2
    refus = await ft.dispatch_intent(_make_intent("embed", {"texts": ["a"]}), capacite=1)
    assert refus.get("error", {}).get("code") == -32003 and not vus
    await ft.dispatch_intent(_make_intent("embed", {"texts": ["a"]}), capacite=2)
    assert vus, "capacite egale au ring declare : l'appel doit passer"


@pytest.mark.asyncio
async def test_set_opsec_level_reserve_au_sommet_de_l_echelle(monkeypatch):
    """Decision owner 20/12 02 h 30 : changer l'OPSEC exige la capacite owner = sommet de l'echelle GOAP (ring 4),
    jamais ring 0 (admis a toute capacite). Le prompt du planificateur range la methode au meme ring."""
    from app import forge_goap as G
    vus = []

    async def _fake_opsec(params):
        vus.append(params)
        return {"ok": True}

    monkeypatch.setitem(ft._dispatchers, "set_opsec_level", _fake_opsec)
    monkeypatch.setenv("NOKIDO_DISPATCH_CAPACITE", "imposer")
    assert ft.ALLOWED_METHODS["set_opsec_level"]["ring"] == 4
    # 20/12 (cliquet CI-HERM-SOURCE-002) : le prompt du planificateur lu dans les CONSTANTES de l'arbre syntaxique.
    import ast
    textes = [c.value for c in ast.walk(ast.parse(open(G.__file__, encoding="utf-8").read()))
              if isinstance(c, ast.Constant) and isinstance(c.value, str)]
    assert any("ring 0 : result, error\n" in t for t in textes)
    assert any("ring 4 : bruteforce_ssh, set_opsec_level" in t for t in textes)
    refus = await ft.dispatch_intent(_make_intent("set_opsec_level", {"level": "low"}), capacite=2)
    assert refus.get("error", {}).get("code") == -32003 and not vus
    await ft.dispatch_intent(_make_intent("set_opsec_level", {"level": "low"}), capacite=4)
    assert vus


@pytest.mark.asyncio
async def test_capacite_insuffisante_mode_imposer_refuse_sans_appeler_dispatcher(monkeypatch):
    """En mode imposer, capacite < ring_methode retourne -32003 et n'appelle jamais le dispatcher."""
    called = False

    async def _fake_run_python(params):
        nonlocal called
        called = True
        return {"ok": True}

    monkeypatch.setitem(ft._dispatchers, "run_python", _fake_run_python)
    monkeypatch.setenv("NOKIDO_DISPATCH_CAPACITE", "imposer")

    res = await ft.dispatch_intent(_make_intent("run_python"), capacite=0)
    assert called is False
    assert "error" in res
    assert res["error"]["code"] == -32003
    assert "capacite insuffisante" in res["error"]["message"]


@pytest.mark.asyncio
async def test_capacite_insuffisante_mode_observer_appelle_et_journalise(monkeypatch, caplog):
    """En mode observer (defaut), appel effectue ET refus journalise avec motif."""
    called = False

    async def _fake_run_python(params):
        nonlocal called
        called = True
        return {"ok": True}

    monkeypatch.setitem(ft._dispatchers, "run_python", _fake_run_python)
    monkeypatch.delenv("NOKIDO_DISPATCH_CAPACITE", raising=False)

    with caplog.at_level(logging.WARNING, logger=ft.__name__):
        res = await ft.dispatch_intent(_make_intent("run_python"), capacite=0)

    assert called is True
    assert "result" in res
    assert any("capacite insuffisante" in rec.message for rec in caplog.records)


@pytest.mark.asyncio
async def test_params_ring_et_underscore_ring_ignores(monkeypatch):
    """params.ring et params._ring dans l'intent sont ignores (jamais lus comme capacite)."""
    called = False

    async def _fake_run_python(params):
        nonlocal called
        called = True
        return {"ok": True}

    monkeypatch.setitem(ft._dispatchers, "run_python", _fake_run_python)
    monkeypatch.setenv("NOKIDO_DISPATCH_CAPACITE", "imposer")

    intent = _make_intent("run_python", params={"ring": 99, "_ring": 99})
    res = await ft.dispatch_intent(intent)
    assert called is False
    assert "error" in res
    assert res["error"]["code"] == -32003


@pytest.mark.asyncio
async def test_capacite_suffisante_mode_imposer_autorise(monkeypatch):
    """En mode imposer, capacite >= ring_methode autorise l'appel."""
    called = False

    async def _fake_run_python(params):
        nonlocal called
        called = True
        return {"ok": True}

    monkeypatch.setitem(ft._dispatchers, "run_python", _fake_run_python)
    monkeypatch.setenv("NOKIDO_DISPATCH_CAPACITE", "imposer")

    res = await ft.dispatch_intent(_make_intent("run_python"), capacite=1)
    assert called is True
    assert "result" in res
