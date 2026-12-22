"""NR B90-1 lot 2 étape 1 (v2) : select_provider_statique déplacé dans forge_llm_router.

Vérifie :
1. Équivalence exacte avec l'ancien algorithme pour
   t in {"code", "chat", "security_audit", "critical_code", "vectorize", "inconnu"}
   sous disponibilité variable de (groq, gemini, ollama, claude).
2. Régression v1 : route_with_dt("chat", ...) avec SNN/DT neutralisés ne rend jamais
   "claude" quand groq est disponible.
3. Ré-export intact depuis forge_task_router.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from nokido_agent.app import forge_llm_router as LR
from nokido_agent.app import forge_llm_router_dt as DT
from nokido_agent.app import forge_task_router as TR


def _fake_status(groq: bool, gemini: bool, ollama: bool, claude: bool = True) -> dict:
    return {
        "groq": {"available": groq, "cost": 0, "speed": "ultra", "models": [], "best_for": []},
        "gemini": {"available": gemini, "cost": 0, "speed": "fast", "models": [], "best_for": []},
        "ollama": {"available": ollama, "cost": 0, "speed": "medium", "models": [], "best_for": []},
        "claude": {"available": claude, "cost": 3, "speed": "fast", "models": [], "best_for": []},
    }


def _ancien_algo(task_type: str, s: dict) -> str:
    from nokido_agent.tools.forge_route_solver import CRITICAL_TASKS, critical_capable_providers

    if (task_type or "").lower() in CRITICAL_TASKS:
        for p in critical_capable_providers():
            if p in s and s[p].get("available"):
                return p
        return "claude"
    candidates = LR.ROUTING.get(task_type, ["groq", "ollama", "gemini"])
    if candidates == ["local"]:
        return "local"
    for name in candidates:
        if name in s and s[name]["available"]:
            return name
    for name in ["groq", "gemini", "ollama", "hf"]:
        if name in s and s[name]["available"]:
            return name
    return "claude"


@pytest.mark.parametrize(
    "dispo",
    [
        (True, True, True),
        (False, True, True),
        (False, False, True),
        (False, False, False),
        (True, False, False),
    ],
)
@pytest.mark.parametrize(
    "task_type",
    ["code", "chat", "security_audit", "critical_code", "vectorize", "inconnu"],
)
def test_select_provider_statique_equivalent_ancien_algo(
    monkeypatch: pytest.MonkeyPatch, dispo: tuple[bool, bool, bool], task_type: str
) -> None:
    monkeypatch.delenv("LAFORGE_KEYSTONE_PH2", raising=False)
    s = _fake_status(*dispo)
    with patch.object(LR, "status", return_value=s):
        assert LR.select_provider_statique(task_type) == _ancien_algo(task_type, s)


def test_route_with_dt_sans_snn_dt_ne_rend_pas_claude_si_groq_dispo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("LAFORGE_KEYSTONE_PH2", raising=False)
    s = _fake_status(groq=True, gemini=True, ollama=True, claude=True)
    with (
        patch.object(DT, "_snn_router", return_value=None),
        patch.object(DT, "predict", return_value=(None, 0.0)),
        patch.object(LR, "status", return_value=s),
    ):
        provider, conf, source = DT.route_with_dt("chat", "bonjour")
    assert source == "static"
    assert conf == 1.0
    assert provider != "claude"
    assert provider == "groq"


def test_une_seule_table_de_familles():
    """Revue 16/12 : la v2 (8ab0a2d21) COPIAIT la table des familles dans forge_llm_router (_FAMILY_PROVIDERS)
    en laissant task_router.PROVIDERS. Identiques au dedoublonnage (job_649df4c0924a) ; desormais un seul objet."""
    assert TR.PROVIDERS is LR._FAMILY_PROVIDERS


def test_forge_task_router_reexporte_select_provider_et_routing() -> None:
    assert TR.select_provider is LR.select_provider_statique
    assert TR.ROUTING is LR.ROUTING
    assert TR.status is LR.status
