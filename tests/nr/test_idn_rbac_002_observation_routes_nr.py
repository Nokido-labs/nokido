"""NR IDN-RBAC-002 (15/12, OBSERVATION par choix owner) -- outils routes par dispatch sans handle_<nom> : le plafond
par nom ou prefixe est CALCULE et le refus qu'il donnerait est JOURNALISE ; rien n'est bloque tant que l'owner n'a pas
arme la regle (mesure d'abord, les gardes locaux divergent)."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

import pytest

_RACINE = Path(__file__).resolve().parents[2]
for _p in (str(_RACINE), str(_RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_mcp_rbac as R  # noqa: E402


@pytest.mark.parametrize("outil, attendu", [
    ("forge_deep_explore", 4), ("nokido_ensure_service", 2), ("oracle_python_repl", 3),
    ("dyn_mon_outil", 2), ("docker_list", 2), ("netcfg_audit", 3), ("exegol_scan", 1), ("ctf_x", 1),
    ("outil_inconnu", None),
])
def test_plafond_par_nom_puis_prefixe(outil, attendu):
    assert R.ring_requis_route(outil) == attendu


def test_observation_journalise_sans_bloquer(caplog):
    """Negatif observe : ring 4 sur dyn_* (plafond 2) -> journalise, mais ADMIS (observation)."""
    with caplog.at_level(logging.WARNING):
        ok, raison = R.check_tool_capability("dyn_mon_outil", "AGENT_X", 4, permissive_unknown=True)
    assert ok is True and raison == "tool_unmapped_permissive_default"
    assert any("IDN-RBAC-002 observation" in r.getMessage() and "dyn_mon_outil" in r.getMessage()
               for r in caplog.records)


def test_ring_suffisant_ne_journalise_rien(caplog):
    with caplog.at_level(logging.WARNING):
        ok, _ = R.check_tool_capability("dyn_mon_outil", "AGENT_X", 1, permissive_unknown=True)
    assert ok is True
    assert not any("IDN-RBAC-002" in r.getMessage() for r in caplog.records)


def test_refus_par_defaut_inchange_hors_dispatch():
    """IDN-RBAC-001 tient toujours : sans permissive_unknown, un outil non mappe est refuse."""
    ok, _ = R.check_tool_capability("dyn_mon_outil", "AGENT_X", 0)
    assert ok is False


def test_regles_routees_absentes_de_la_matrice_armee():
    """L'observation n'a rien arme : aucun outil route n'est entre dans _TOOL_REQUIRED_RING par ce lot."""
    # 17/12 : forge_deep_explore a ete DECLARE dans la matrice par IDN-RBAC-004 (e5d8381c9, derogation owner), a la
    # meme valeur que son plafond route : exception nommee, verifiee egale, jamais un trou silencieux.
    declares_par_004 = {"forge_deep_explore"}
    for nom in R._ROUTED_REQUIRED_RING:
        if nom in declares_par_004:
            assert R._TOOL_REQUIRED_RING.get(nom) == R._ROUTED_REQUIRED_RING[nom], nom
            continue
        assert nom not in R._TOOL_REQUIRED_RING, nom
