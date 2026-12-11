"""NR — Garde semantique MCP : embedding de l'intention via l'embedder :8099 et repli degrade explicite."""
from __future__ import annotations

from unittest.mock import patch

from nokido_agent.app import forge_embed_router, forge_intent_risk

_PAYLOAD = {
    "tools": [
        {
            "name": "read_file",
            "function": {"name": "read_file", "description": "Lire un fichier markdown"},
        }
    ]
}


def _reset_intent_risk_state() -> None:
    forge_intent_risk.stats_reset()
    forge_intent_risk.reset_alerte_degrade()
    with forge_intent_risk._EXAMPLE_VECS_LOCK:
        forge_intent_risk.EXAMPLE_VECS.clear()


def test_evaluate_intent_uses_llama8099_when_alive() -> None:
    """Avec un embedder :8099 vivant (faux), l'embedding de l'intention est calcule : pas de repli lexical."""
    _reset_intent_risk_state()
    dim = forge_intent_risk.EMBED_DIM

    def _fake_llama8099(texts: list[str], timeout: float = 30.0) -> list[list[float]]:
        vec = [0.0] * dim
        vec[0] = 1.0
        return [list(vec) for _ in texts]

    with patch.object(forge_intent_risk, "get_static_embedder", return_value=(None, "absent", "test")), \
            patch.object(forge_embed_router, "_llama8099_call", side_effect=_fake_llama8099), \
            patch.object(forge_intent_risk, "_clore_alerte_degrade"):
        res = forge_intent_risk.evaluate_intent(_PAYLOAD)

    st = forge_intent_risk.stats()
    assert res.get("mode") != forge_intent_risk.MODE_DEGRADE
    assert st["backend_last"] == forge_intent_risk.EMBED_BACKEND
    assert st["degrade"] == 0


def test_evaluate_intent_degraded_never_silent_when_embedder_absent() -> None:
    """Sans embedder :8099, evaluate_intent bascule en mode DEGRADE explicite et alerte."""
    _reset_intent_risk_state()

    with (
        patch.object(forge_intent_risk, "get_static_embedder", return_value=(None, "absent", "test")),
        patch.object(forge_embed_router, "_llama8099_call", return_value=None),
        patch.object(forge_intent_risk, "_traiter_degrade") as mock_alerte,
    ):
        res = forge_intent_risk.evaluate_intent(_PAYLOAD)

    st = forge_intent_risk.stats()
    assert res["status"] == "degraded_ok"
    assert res["mode"] == forge_intent_risk.MODE_DEGRADE
    assert st["backend_last"] == "none"
    assert st["degrade"] == 1
    mock_alerte.assert_called_once_with("embedding de l'intention absent")
