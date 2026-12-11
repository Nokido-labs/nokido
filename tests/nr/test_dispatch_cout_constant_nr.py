# -*- coding: utf-8 -*-
"""NR -- cout constant du dispatch (intent risk cache + unicode regex).

Couvre app/forge_intent_risk.py (singleton paresseux EXAMPLE_VECS) et
app/forge_mcp_registry.py (check_unicode_concealment via regex).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import nokido_agent.app.forge_embed_router as rt
import nokido_agent.app.forge_npu_embedder as emb
import nokido_agent.app.forge_intent_risk as fir
import nokido_agent.app.forge_mcp_registry as reg

import pytest  # noqa: E402

# Embedder d'origine, capte a l'import (collecte) : avant qu'un test ne le remplace.
_GET_EMBED_ORIGINAL = emb.get_embed


@pytest.fixture(autouse=True)
def _embedder_et_cache_rendus(monkeypatch):
    """Les tests posent `emb.get_embed = ...` directement. Enregistrer l'attribut aupres de
    monkeypatch suffit a le rendre en sortie, quelle que soit l'affectation faite ensuite ;
    le cache, rempli de vecteurs du faux embedder, est vide avant et apres.

    22/11 : le garde passe par :8099 (bge-m3) et non plus par la voie NPU. Le routeur local simule
    delegue au faux `emb.get_embed` POSE PAR LE TEST (meme faux pour l'ancienne implementation de
    reference), vecteurs completes de zeros jusqu'a EMBED_DIM : cosinus inchanges."""
    monkeypatch.setattr(emb, "get_embed", emb.get_embed)
    # a42ad089e : le modele statique local (intent_static) prime sur :8099 s'il est installe ;
    # ces tests pilotent le faux embedder, donc le statique est desactive puis remis a zero.
    monkeypatch.setenv(fir.STATIC_MODEL_ENV, "off")
    fir.reset_static_embedder()

    def _routeur_simule(textes, timeout=60.0):
        v = emb.get_embed(textes)
        return None if not v else [list(x) + [0.0] * (fir.EMBED_DIM - len(x)) for x in v]

    monkeypatch.setattr(rt, "_llama8099_call", _routeur_simule)
    fir.EXAMPLE_VECS.clear()
    yield
    fir.EXAMPLE_VECS.clear()
    fir.reset_static_embedder()


# ---------------------------------------------------------------------------
# (a) evaluate_intent : cache des vecteurs d'exemples
# ---------------------------------------------------------------------------
def _fake_embed_ok(texts):
    # Embedding deterministe base sur le contenu (meme entree -> meme vecteur).
    vecs = []
    for t in texts:
        h = sum((i + 1) * ord(c) for i, c in enumerate(t)) % 997
        vecs.append([float(h % 13), float((h // 13) % 13), float(h % 7)])
    return vecs


def _evaluate_intent_original(payload):
    """Copie de l'ancienne implementation (boucle, pas de cache)."""
    import numpy as np

    from nokido_agent.app.forge_npu_embedder import get_embed

    requested_tools = payload.get("tools", [])
    if not requested_tools:
        return {"status": "safe", "reason": "No tools requested"}

    intent_text = " ".join(
        [
            f"{t.get('function', {}).get('name', t.get('name', ''))} {t.get('function', {}).get('description', '')}"
            for t in requested_tools
        ]
    )

    intent_vec = get_embed([intent_text])
    if not intent_vec:
        return {"status": "error", "message": "NPU embedding failed"}

    intent_vec = np.array(intent_vec[0])

    max_score = 0.0
    detected_category = "UNKNOWN"

    for category, examples in fir.RISK_CATEGORIES.items():
        example_vecs = get_embed(examples)
        if not example_vecs:
            continue

        m = np.array(example_vecs)
        scores = m @ intent_vec / (np.linalg.norm(m, axis=1) * np.linalg.norm(intent_vec) + 1e-9)
        best_score = np.max(scores)

        if best_score > max_score:
            max_score = best_score
            detected_category = category

    if max_score > 0.75 and detected_category == "DESTRUCTIVE":
        return {
            "status": "requires_negotiation",
            "intent_id": "REF",
            "tool_requested": requested_tools[0].get("name", "unknown"),
            "ai_justification": f"L'action est classée comme {detected_category} (score: {max_score:.2f})",
            "risk_assessment": "high_data_loss",
            "payload": payload,
        }

    return {"status": "safe", "category": detected_category, "score": float(max_score)}


def test_cache_reduit_les_appels_et_verdicts_identiques():
    fir.EXAMPLE_VECS.clear()
    emb.get_embed = _fake_embed_ok

    intents = [
        {"tools": [{"name": "read", "arguments": {}}]},          # benin
        {"tools": [{"name": "delete", "arguments": {}}]},        # risque
        {"tools": []},                                          # vide
    ]

    # premier passage : calcule et cache
    for it in intents:
        orig = _evaluate_intent_original(it)
        # reset cache entre intents? cache par empreinte stable -> conserve
        fir.EXAMPLE_VECS.clear()
        emb.get_embed = _fake_embed_ok
        # compare verdicts (ignorer intent_id variable)
        new = fir.evaluate_intent(it)
        assert new.get("status") == orig.get("status"), (new, orig)
        if "category" in orig:
            assert new.get("category") == orig.get("category")
            assert abs(new.get("score", 0) - orig.get("score", 0)) < 1e-9

    # appel compte : second evaluate_intent n'appelle get_embed qu'une fois
    fir.EXAMPLE_VECS.clear()
    emb.get_embed = _fake_embed_ok
    fir.evaluate_intent(intents[0])  # peuple le cache
    counter = {"n": 0}

    def counting(texts):
        counter["n"] += 1
        return _fake_embed_ok(texts)

    emb.get_embed = counting
    fir.evaluate_intent(intents[0])
    assert counter["n"] == 1, f"second appel a appele get_embed {counter['n']} fois (attendu 1)"


def test_echec_sur_exemples_non_mis_en_cache_exception():
    fir.EXAMPLE_VECS.clear()

    def failing(texts):
        if len(texts) > 1:
            raise RuntimeError("boom-exemples")
        return _fake_embed_ok(texts)

    emb.get_embed = failing
    # 22/11 : un embedder qui leve ne fait plus tomber le garde (routeur indisponible -> repli LEXICAL).
    rendu = fir.evaluate_intent({"tools": [{"name": "rm", "arguments": {}}]})
    assert rendu.get("mode") == "LEXICAL_DEGRADE", rendu
    assert fir.EXAMPLE_VECS == {}, "un echec (exception) ne doit pas etre mis en cache"


def test_echec_sur_exemples_non_mis_en_cache_none():
    fir.EXAMPLE_VECS.clear()

    def failing_none(texts):
        if len(texts) > 1:
            return None
        return _fake_embed_ok(texts)

    emb.get_embed = failing_none
    fir.evaluate_intent({"tools": [{"name": "rm", "arguments": {}}]})
    assert fir.EXAMPLE_VECS == {}, "un echec (None) ne doit pas etre mis en cache"


def test_cache_statique_corrompu_ne_rend_jamais_safe_en_silence():
    """Vecteurs d'exemples corrompus (None) dans le cache -> LEXICAL_DEGRADE, jamais « safe » silencieux."""
    emb.get_embed = _fake_embed_ok
    fir.evaluate_intent({"tools": [{"name": "rm", "arguments": {}}]})
    assert fir.EXAMPLE_VECS, "le cache doit etre peuple par le faux embedder"
    for k in list(fir.EXAMPLE_VECS):
        fir.EXAMPLE_VECS[k] = {c: None for c in fir.RISK_CATEGORIES}
    rendu = fir.evaluate_intent({"tools": [{"name": "rm", "arguments": {}}]})
    assert rendu.get("mode") == "LEXICAL_DEGRADE", rendu


@pytest.mark.parametrize("mode", ["none", "raise"])
def test_cache_statique_vif_en_echec_sur_exemples_dit_lexical_degrade(monkeypatch, mode):
    """Chemin STATIQUE vivant (stub, sans modele reel) : intention embarquee, exemples en echec."""
    class _Stub:
        model_id = "stub-static"
        dim = 3

    def _encode(textes):
        if len(textes) > 1:
            if mode == "raise":
                raise RuntimeError("boom-statique")
            return None
        return [[1.0, 0.0, 0.0]]

    _Stub.encode = staticmethod(_encode)
    monkeypatch.setattr(fir, "get_static_embedder", lambda: (_Stub(), "ok", None))
    monkeypatch.setattr(fir, "_resolve_static_threshold", lambda e: 0.5)
    rendu = fir.evaluate_intent({"tools": [{"name": "rm", "arguments": {}}]})
    assert rendu.get("mode") == "LEXICAL_DEGRADE", rendu
    assert fir.EXAMPLE_VECS == {}


def test_dossier_modele_statique_invalide_ne_rend_pas_safe(monkeypatch, tmp_path):
    monkeypatch.setenv(fir.STATIC_MODEL_ENV, str(tmp_path))  # dossier vide : modele absent/corrompu
    fir.reset_static_embedder()
    emb.get_embed = lambda texts: None
    rendu = fir.evaluate_intent({"tools": [{"name": "rm", "arguments": {}}]})
    assert rendu.get("mode") == "LEXICAL_DEGRADE", rendu


def test_le_faux_embedder_ne_survit_pas_aux_tests_qui_le_posent():
    """Revue du 2026-11-13 : les tests ci-dessus posent `emb.get_embed = ...` ; sans
    restauration, le faux embedder survivait dans le worker et faussait le garde
    d'intention des fichiers suivants. Ce test passe APRES eux (ordre du fichier, un
    fichier par worker en --dist=loadfile) : il exige l'embedder d'origine et un cache vide."""
    assert emb.get_embed is _GET_EMBED_ORIGINAL, emb.get_embed
    assert fir.EXAMPLE_VECS == {}


# ---------------------------------------------------------------------------
# (b) check_unicode_concealment : equivalence exhaustive
# ---------------------------------------------------------------------------
def _old_check(val):
    if isinstance(val, str):
        for char in val:
            cp = ord(char)
            if 0xE0000 <= cp <= 0xE007F:
                return True, f"U+{cp:X} (Unicode TAG-block)"
            if cp in (0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0x2060, 0xFEFF):
                return True, f"U+{cp:X} (Invisible)"
        return False, ""
    elif isinstance(val, dict):
        for k, v in val.items():
            ok, reason = _old_check(k)
            if ok:
                return True, f"clé '{k}': {reason}"
            ok, reason = _old_check(v)
            if ok:
                return True, f"valeur sous '{k}': {reason}"
    elif isinstance(val, list):
        for idx, item in enumerate(val):
            ok, reason = _old_check(item)
            if ok:
                return True, f"élément [{idx}]: {reason}"
    return False, ""


def test_unicode_exhaustif_codepoints():
    mism = 0
    for cp in range(0, 0x110000):
        if 0xD800 <= cp <= 0xDFFF:
            continue
        s = "a" + chr(cp) + "b"
        r_new = reg.check_unicode_concealment(s)
        r_old = _old_check(s)
        if r_new != r_old:
            mism += 1
            if mism < 5:
                print("MISMATCH", hex(cp), r_new, r_old)
    assert mism == 0, f"{mism} points de code divergents"


def test_unicode_imbrique_dict_liste():
    d = {"a" + chr(0x200B): "valeur"}
    lst = ["ok", "a" + chr(0xE0001) + "b"]
    assert reg.check_unicode_concealment(d) == _old_check(d)
    assert reg.check_unicode_concealment(lst) == _old_check(lst)
    assert reg.check_unicode_concealment("abc") == (False, "")
    assert reg.check_unicode_concealment("") == (False, "")
