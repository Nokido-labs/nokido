# -*- coding: utf-8 -*-
"""NR LAG-1 : _count_mistral ne bloque pas la boucle asyncio (import/chargement lent)."""
import asyncio
import sys
import time
import types

import pytest

from nokido_agent.app import forge_tokenizer as ft

DELAI = 0.5


def _faux_mistral(monkeypatch):
    class _Base:
        def encode(self, text, bos=False, eos=False):
            return text.split()

    class _Inner:
        tokenizer = _Base()

    class _Tok:
        instruct_tokenizer = _Inner()

    class MistralTokenizer:
        @staticmethod
        def from_model(key):
            time.sleep(DELAI)  # import / chargement lent simule
            return _Tok()

    mod = types.ModuleType("mistral_common.tokens.tokenizers.mistral")
    mod.MistralTokenizer = MistralTokenizer
    for name in ("mistral_common", "mistral_common.tokens", "mistral_common.tokens.tokenizers"):
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    monkeypatch.setitem(sys.modules, "mistral_common.tokens.tokenizers.mistral", mod)


@pytest.fixture(autouse=True)
def _cache_propre(monkeypatch):
    monkeypatch.setattr(ft, "_MISTRAL_CACHE", {})
    if hasattr(ft, "_MISTRAL_WARM"):
        monkeypatch.setattr(ft, "_MISTRAL_WARM", {})


def test_chargement_lent_ne_bloque_pas_la_boucle(monkeypatch):
    _faux_mistral(monkeypatch)

    async def scenario():
        retards = []
        stop = False

        async def temoin():
            while not stop:
                t = time.perf_counter()
                await asyncio.sleep(0.01)
                retards.append(time.perf_counter() - t - 0.01)

        w = asyncio.create_task(temoin())
        await asyncio.sleep(0.05)
        ft.count_tokens("un deux trois", provider="mistral", online=False)
        await asyncio.sleep(DELAI + 0.3)
        stop = True
        await w
        return max(retards)

    assert asyncio.run(scenario()) < 0.1


def test_meme_valeur_apres_prechauffage(monkeypatch):
    _faux_mistral(monkeypatch)
    texte = "un deux trois quatre"

    async def scenario():
        ft.count_tokens(texte, provider="mistral", online=False)
        await asyncio.sleep(DELAI + 0.5)
        return ft.count_tokens(texte, provider="mistral", online=False)

    assert asyncio.run(scenario()) == 4
    # hors boucle : comportement synchrone inchange
    monkeypatch.setattr(ft, "_MISTRAL_CACHE", {})
    assert ft.count_tokens(texte, provider="mistral", online=False) == 4


def test_mistral_absent_repli_tiktoken_inchange(monkeypatch):
    for name in ("mistral_common", "mistral_common.tokens",
                 "mistral_common.tokens.tokenizers",
                 "mistral_common.tokens.tokenizers.mistral"):
        monkeypatch.setitem(sys.modules, name, None)
    texte = "bonjour le monde"
    attendu = ft._fallback_tiktoken(texte, None, why="test")
    assert ft._count_mistral(texte) == attendu

    async def scenario():
        return ft._count_mistral(texte)

    assert asyncio.run(scenario()) == attendu
