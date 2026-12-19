"""REL-SIGN-001, liste blanche, sur la primitive COMMUNE des chemins de release.

`bot_publier_arbre_via_hub` sert tools/forge_dist_publish.py, tools/forge_release_chaine.py
(pousser_dist) et tools/launch_public_mirror.py (phase_push). forge_dist_publish refusait
`verified is False` : un `verified` ABSENT (état inconnu) passait du côté sain. N'est accepté
que ce qui est PROUVÉ : arbre distant identique (verdict True) ET commit vérifié (verified True).
"""
from __future__ import annotations

from typing import Any

import pytest

import app.forge_github_app as fga

_PROUVE = {"oid_final": "a" * 40, "lots": 1, "verdict": True, "verified": True, "verification_reason": "valid"}


class _ClientHub:
    def __init__(self, data: dict[str, Any]) -> None:
        self.data = data

    def appel_outil(self, outil: str, args: dict[str, Any]) -> dict[str, Any]:
        return {"result": self.data}


def _publier(data: dict[str, Any]) -> dict[str, Any]:
    return fga.bot_publier_arbre_via_hub(
        "Nokido-labs/nokido", "main", "C:/faux_dist", "b" * 40, "m", role="publieur", hub_client=_ClientHub(data)
    )


def test_publication_prouvee_acceptee_nr() -> None:
    assert _publier(dict(_PROUVE))["oid_final"] == "a" * 40


@pytest.mark.parametrize(
    "cle,valeur",
    [("verified", "ABSENT"), ("verified", False), ("verified", None), ("verdict", "ABSENT"), ("verdict", False)],
)
def test_publication_non_prouvee_refusee_nr(cle: str, valeur: Any) -> None:
    data = dict(_PROUVE)
    if valeur == "ABSENT":
        data.pop(cle)
    else:
        data[cle] = valeur
    with pytest.raises(fga.GitHubAppAPIError, match="REL-SIGN-001"):
        _publier(data)
