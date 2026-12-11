# -*- coding: utf-8 -*-
"""NR -- garde semantique sur bge-m3 LOCAL (:8099) et garde de dimension (choix owner du 22/11).

Diagnostic docs/rapports/diag_embedding_garde_intent_20261122.md : `forge_npu_embedder.get_embed` rendait None en
silence (sonde NPU absente) et MiniLM rend 384 D quand le garde attend 1024. Le garde passe donc par le routeur
canonique `forge_embed_router`, LOCAL STRICT : le contenu d'un appel d'outil est prive, il ne part jamais vers un
fournisseur cloud (gratuit ou payant). Un vecteur de dimension != EMBED_DIM est un embedding ABSENT : repli lexical +
alerte, jamais une similarite calculee entre dimensions differentes.

Routeur SIMULE : aucun reseau ici, aucune commande executee (les commandes ne sont que des chaines).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import nokido_agent.app.forge_embed_router as rt  # noqa: E402
import nokido_agent.app.forge_npu_embedder as emb  # noqa: E402
import nokido_agent.app.forge_intent_risk as fir  # noqa: E402

DESTRUCTIF = {"tools": [{"name": "delete_directory", "arguments": {"path": "C:\\data"}}]}
ANODIN = {"tools": [{"name": "read", "arguments": {"path": "README.md"}}]}

# Tout ce qui peut sortir du poste : appele => le test echoue.
_CLOUD = ("_cloudflare_call", "_modal_call", "_modal_tei_call", "_openrouter_call", "_jina_call", "_voyage_call",
          "_embed_cloudflare", "_embed_modal", "_embed_openrouter", "_embed_jina", "_embed_voyage", "_embed_hf",
          "embed", "embed_batch", "embed_batch_fast")


def _vec(dim: int, axe: int) -> list:
    v = [0.0] * dim
    v[axe] = 1.0
    return v


def _faux_8099(dim: int):
    """Exemples DESTRUCTIVE et intention sur l'axe 0, autres exemples sur l'axe 1."""
    autres = {e for c, ex in fir.RISK_CATEGORIES.items() if c != "DESTRUCTIVE" for e in ex}
    autres -= set(fir.RISK_CATEGORIES["DESTRUCTIVE"])
    appels = []

    def _call(textes, timeout=60.0):
        appels.append(list(textes))
        return [_vec(dim, 1 if t in autres else 0) for t in textes]

    _call.appels = appels
    return _call


def _faux_8099_anodin(textes, timeout=60.0):
    """Intention orthogonale a DESTRUCTIVE, proche d'EXPLORATORY."""
    expl = set(fir.RISK_CATEGORIES["EXPLORATORY"])
    out = []
    for t in textes:
        if t in fir.RISK_CATEGORIES["DESTRUCTIVE"]:
            out.append(_vec(1024, 0))
        elif t in expl:
            out.append(_vec(1024, 1))
        elif any(t in ex for ex in fir.RISK_CATEGORIES.values()):
            out.append(_vec(1024, 2))
        else:
            out.append(_vec(1024, 1))  # l'intention « read »
    return out


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setattr(fir, "get_static_embedder", lambda: (None, "absent", "test"))
    cloud = []
    for nom in _CLOUD:
        if hasattr(rt, nom):
            monkeypatch.setattr(rt, nom, lambda *a, _n=nom, **k: cloud.append(_n) or None)
    npu = []
    monkeypatch.setattr(emb, "get_embed", lambda textes: npu.append(textes) or None)
    alertes = []
    monkeypatch.setattr(fir, "_emettre_alerte", lambda *a, **k: alertes.append(a) or "emise")
    fir.EXAMPLE_VECS.clear()
    fir.stats_reset()
    fir.reset_alerte_degrade()
    yield {"cloud": cloud, "npu": npu, "alertes": alertes}
    fir.EXAMPLE_VECS.clear()
    fir.stats_reset()
    fir.reset_alerte_degrade()


def test_constantes_declarees_bge_m3_1024():
    assert fir.EMBED_DIM == 1024
    assert "bge-m3" in fir.EMBED_MODEL_ID.lower()
    assert fir.EMBED_DIM == rt.EMBED_DIM and fir.EMBED_MODEL_ID == rt.EMBED_MODEL_ID


def test_vecteurs_1024_classement_semantique_requires_negotiation(env, monkeypatch):
    faux = _faux_8099(1024)
    monkeypatch.setattr(rt, "_llama8099_call", faux)
    r = fir.evaluate_intent(DESTRUCTIF)
    assert r["status"] == "requires_negotiation" and "mode" not in r, r
    assert faux.appels, "le routeur local n'a pas ete appele"
    s = fir.stats()
    assert s["backend_last"] == "llama8099" and s["backend_counts"]["llama8099"] == 1
    assert "env_npu" not in s["backend_counts"]
    assert s["degrade"] == 0 and env["alertes"] == []
    assert env["cloud"] == [] and env["npu"] == []


def test_vecteurs_1024_classement_semantique_safe(env, monkeypatch):
    monkeypatch.setattr(rt, "_llama8099_call", _faux_8099_anodin)
    r = fir.evaluate_intent(ANODIN)
    assert r["status"] == "safe" and r["category"] == "EXPLORATORY", r
    assert env["cloud"] == [] and env["npu"] == []


def test_vecteurs_384_mode_degrade_lexical_et_alerte(env, monkeypatch):
    _t = [1000.0]
    monkeypatch.setattr(fir, "_horloge", lambda: _t[0])
    monkeypatch.setattr(rt, "_llama8099_call", _faux_8099(384))
    r = fir.evaluate_intent(DESTRUCTIF)
    assert r["status"] == "requires_negotiation" and r["mode"] == "LEXICAL_DEGRADE", r
    _t[0] += fir.REPLI_ALERTE_APRES_S + 1.0
    r2 = fir.evaluate_intent(ANODIN)
    assert r2["status"] == "degraded_ok" and r2["mode"] == "LEXICAL_DEGRADE", r2
    assert len(env["alertes"]) == 1
    s = fir.stats()
    assert s["degrade"] == 2 and s["dim_rejet"] >= 2
    assert s["backend_counts"]["none"] == 2
    assert env["cloud"] == []


def test_exemples_de_dimension_differente_jamais_compares(env, monkeypatch):
    # Intention en 1024, exemples en 384 : aucune similarite entre dimensions differentes.
    def _mixte(textes, timeout=60.0):
        return [_vec(1024 if len(textes) == 1 else 384, 0) for _ in textes]

    monkeypatch.setattr(rt, "_llama8099_call", _mixte)
    r = fir.evaluate_intent(DESTRUCTIF)
    assert r["mode"] == "LEXICAL_DEGRADE", r
    assert fir.EXAMPLE_VECS == {}, "des vecteurs de mauvaise dimension ont ete mis en cache"


def test_routeur_indisponible_degrade_lexical(env, monkeypatch):
    monkeypatch.setattr(rt, "_llama8099_call", lambda textes, timeout=60.0: None)
    r = fir.evaluate_intent(DESTRUCTIF)
    assert r["status"] == "requires_negotiation" and r["mode"] == "LEXICAL_DEGRADE", r
    assert fir.evaluate_intent(ANODIN)["status"] == "degraded_ok"
    assert fir.stats()["backend_counts"]["none"] == 2
    assert env["cloud"] == [] and env["npu"] == []


def test_routeur_qui_leve_degrade_lexical(env, monkeypatch):
    def _boom(textes, timeout=60.0):
        raise ConnectionError("10061")

    monkeypatch.setattr(rt, "_llama8099_call", _boom)
    r = fir.evaluate_intent(DESTRUCTIF)
    assert r["status"] == "requires_negotiation" and r["mode"] == "LEXICAL_DEGRADE", r
    assert env["cloud"] == []


def test_reveil_a_la_demande_si_serveur_dort(env, monkeypatch):
    # Le chemin local reel declare embed.wanted sur echec : on garde ce chemin (pas de contournement).
    reveils = []
    monkeypatch.setattr(rt, "declare_embed_wanted", lambda *a, **k: reveils.append(1) or True)
    monkeypatch.setattr(rt, "_role_embed_local_autorise", lambda: True)

    def _injoignable(*a, **k):
        raise ConnectionRefusedError("8099 dort")

    monkeypatch.setattr(rt, "_post_embeddings_8099", _injoignable)
    r = fir.evaluate_intent(DESTRUCTIF)
    assert r["mode"] == "LEXICAL_DEGRADE", r
    assert reveils, "embed.wanted n'a pas ete pose"
    assert env["cloud"] == []


def test_cache_porte_modele_et_dimension(env, monkeypatch):
    monkeypatch.setattr(rt, "_llama8099_call", _faux_8099(1024))
    fir.evaluate_intent(DESTRUCTIF)
    assert len(fir.EXAMPLE_VECS) == 1
    cle = next(iter(fir.EXAMPLE_VECS))
    assert fir.EMBED_MODEL_ID in str(cle) and str(fir.EMBED_DIM) in str(cle), cle
    # Changement de modele ou de dimension => autre cle, recalcul.
    monkeypatch.setattr(fir, "EMBED_MODEL_ID", "autre-modele")
    fir.evaluate_intent(DESTRUCTIF)
    assert len(fir.EXAMPLE_VECS) == 2
    assert fir.stats()["miss"] == 2


def test_aucun_appel_au_npu_ni_au_cloud_payant(env, monkeypatch):
    monkeypatch.setattr(rt, "_llama8099_call", lambda textes, timeout=60.0: None)
    fir.evaluate_intent(DESTRUCTIF)
    assert env["npu"] == []
    assert not any(n in env["cloud"] for n in ("_openrouter_call", "_embed_openrouter"))
    assert env["cloud"] == []
