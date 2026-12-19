r"""NR IDN-RBAC-001 -- `check_tool_capability` refuse PAR DEFAUT un outil absent de la matrice.

Spec : docs/gouvernance/MATRICE_CONFORMITE_IDENTITE_2026-12-13.md, section 3 sexies. Audit P0 (99891d9f9).

Avant : `permissive_unknown: bool = True` -- tout appelant qui omet le parametre admettait un outil non gouverne
(`tool_unmapped_permissive_default`). Mesure 15/12 : le seul appelant de production (`ToolRegistry.dispatch`) passe
le parametre EXPLICITEMENT ; basculer le defaut ne change donc rien en production et ferme la porte aux appelants
futurs. Le cas des outils ROUTES admis par `dispatch` est IDN-RBAC-002.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

_RACINE = Path(__file__).resolve().parents[2]
for _p in (str(_RACINE), str(_RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_mcp_rbac as R  # noqa: E402


def test_outil_inconnu_refuse_sans_parametre():
    """Negatif : meme au ring 0, un nom absent de la matrice est refuse si l'appelant ne dit rien."""
    ok, raison = R.check_tool_capability("__outil_inconnu_idn_rbac_001__", "CLAUDE", 0)
    assert ok is False, "defaut permissif : %s" % raison


def test_permissif_explicite_reste_possible():
    """Positif : un appelant qui DECIDE explicitement (dispatch, outils routes) garde la main -- IDN-RBAC-002."""
    ok, _ = R.check_tool_capability("__outil_inconnu_idn_rbac_001__", "CLAUDE", 0, permissive_unknown=True)
    assert ok is True


def test_outil_mappe_inchange():
    """Positif : un outil de la matrice est juge sur son ring, comme avant."""
    nom, requis = next(iter(R._TOOL_REQUIRED_RING.items()))
    assert R.check_tool_capability(nom, "X", int(requis))[0] is True


def test_dispatch_passe_le_parametre_explicitement():
    """Le seul appelant de production ne doit jamais dependre du defaut (sinon la bascule le changerait)."""
    src = (_RACINE / "app" / "forge_mcp_registry.py").read_text(encoding="utf-8")
    appels = [n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call)
              and getattr(n.func, "id", getattr(n.func, "attr", "")) == "check_tool_capability"]
    assert appels, "appel de check_tool_capability introuvable dans le registre"
    for a in appels:
        assert any(k.arg == "permissive_unknown" for k in a.keywords) or len(a.args) >= 4
