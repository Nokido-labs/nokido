r"""NR IDN-RBAC-005 -- la borne du porteur du maitre est armee PAR DEFAUT.

Spec : docs/gouvernance/MATRICE_CONFORMITE_IDENTITE_2026-12-13.md, section 3 sexies (lot 1 du noyau de
confiance, decision owner 15/12). Audit : docs/audits/AUDIT_P0_PERIMETRE_CONFIANCE_2026-12-15.md.

Avant : `borne_porteur_maitre` ne bornait que si LAFORGE_MASTER_BORNE == "1". La production est armee par
`proxy_deno/core/services.toml` (env du hub), mais tout autre lanceur sans la variable -- autre service,
serveur stdio, script -- rendait au porteur du jeton maitre le ring de l'organe qu'il DECLARE : fail-open.
Apres : variable ABSENTE = armee ; seule la valeur explicite "0" desarme. Le repli du hub (videur illisible)
applique la meme regle.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

_RACINE = Path(__file__).resolve().parents[2]
for _p in (str(_RACINE), str(_RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_videur as V  # noqa: E402

_RING_ORGANE = 1  # ring d'un organe privilegie (CLAUDE), inferieur au plancher anti-spoof (IDN-RBAC-005)


def test_variable_absente_la_borne_est_armee(monkeypatch):
    """Negatif : sans variable, un porteur du maitre qui se dit CLAUDE ne garde PAS le ring 1."""
    monkeypatch.delenv("LAFORGE_MASTER_BORNE", raising=False)
    ring, borne = V.borne_porteur_maitre(_RING_ORGANE, "CLAUDE")
    assert borne is True and ring == V._HEADER_FLOOR_RING, "variable absente = fail-open (IDN-RBAC-005)"


@pytest.mark.parametrize("valeur", ["1", "", "oui", "true", "2"])
def test_toute_valeur_autre_que_0_arme(monkeypatch, valeur):
    monkeypatch.setenv("LAFORGE_MASTER_BORNE", valeur)
    ring, borne = V.borne_porteur_maitre(_RING_ORGANE, "CLAUDE")
    assert borne is True and ring == V._HEADER_FLOOR_RING


def test_seul_0_explicite_desarme(monkeypatch):
    """Positif : le geste explicite de l'owner (rollback) reste possible."""
    monkeypatch.setenv("LAFORGE_MASTER_BORNE", "0")
    assert V.borne_porteur_maitre(_RING_ORGANE, "CLAUDE") == (_RING_ORGANE, False)


@pytest.mark.parametrize("nom", ["MASTER", "MASTER_TOKEN"])
def test_le_maitre_qui_se_dit_maitre_reste_epargne(monkeypatch, nom):
    monkeypatch.delenv("LAFORGE_MASTER_BORNE", raising=False)
    assert V.borne_porteur_maitre(0, nom) == (0, False)


def test_le_repli_du_hub_applique_la_meme_regle():
    """Le repli de nokido_hub._resolve_ring (videur illisible) ne doit plus tester == "1" : meme defaut arme."""
    src = (_RACINE / "tools" / "nokido_hub.py").read_text(encoding="utf-8")
    arbre = ast.parse(src)
    comparaisons = []
    for n in ast.walk(arbre):
        if isinstance(n, ast.Compare) and isinstance(n.left, ast.Call):
            seg = ast.get_source_segment(src, n) or ""
            if "LAFORGE_MASTER_BORNE" in seg:
                comparaisons.append(seg)
    assert comparaisons, "repli du hub introuvable : la regle n'est plus lue au meme endroit"
    for seg in comparaisons:
        assert '== "1"' not in seg and "== '1'" not in seg, "repli du hub encore arme seulement sur \"1\" : " + seg
