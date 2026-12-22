"""NR -- un refus du pare-feu semantique du proxy n'est PAS une panne d'authentification.

Incident 18/12 12:39:37 : le proxy (tools/forge_openai_proxy.py) a refuse une requete d'OpenCode (pare-feu : scan
incomplet) en `403 firewall_blocked`. OpenCode a rendu « Authentication required: provider authentication required »,
l'executeur l'a range en classe AUTH et a marque `nokido/nvidia/nemotron-3.5-super-vl-120b-a12b` INDISPONIBLE
30 jours (sandbox/surfaces_indisponibles.json), bloquant toutes les delegations OPENCODE_GLM.

Contrat : TOUT appel `_openai_error(..., code="firewall_blocked")` rend un statut 400 (requete refusee pour son
CONTENU), jamais 401/403 (que les clients lisent comme une identite rejetee). Cliquet de FAMILLE : chaque site.
"""

from __future__ import annotations

import ast
from pathlib import Path

PROXY = Path(__file__).resolve().parents[2] / "tools" / "forge_openai_proxy.py"


def _sites_firewall_blocked():
    arbre = ast.parse(PROXY.read_text(encoding="utf-8"))
    sites = []
    for n in ast.walk(arbre):
        if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "_openai_error":
            kw = {k.arg: k.value for k in n.keywords}
            code = kw.get("code")
            if isinstance(code, ast.Constant) and code.value == "firewall_blocked":
                st = kw.get("status")
                sites.append((n.lineno, st.value if isinstance(st, ast.Constant) else None))
    return sites


def test_au_moins_un_site_trouve():
    """Instrument non aveugle : le refus pare-feu existe bien dans le proxy."""
    assert len(_sites_firewall_blocked()) >= 1


def test_refus_pare_feu_jamais_en_statut_d_authentification():
    fautifs = [(ligne, st) for ligne, st in _sites_firewall_blocked() if st != 400]
    assert not fautifs, (
        "refus du pare-feu rendu avec un statut autre que 400 (l., statut) : %s -- un 401/403 est lu comme une "
        "panne d'authentification du MODELE par les clients (OpenCode) et le fait marquer indisponible" % fautifs)
