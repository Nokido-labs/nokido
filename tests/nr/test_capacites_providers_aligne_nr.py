"""NR 08/12 (CI 48078755048) : le gate capacites criait « familles routees SANS cartouche : cloudflare_workers_ai »
alors que le README porte la cartouche Cloudflare Workers AI -- la famille manquait dans _FAMILLES.

Contrat garde : chaque slot de PROVIDER_SPECS se range dans une famille NOMMEE (jamais son nom brut de slot), et
le controle providers est ALIGNE sur le README du depot."""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _audit():
    spec = importlib.util.spec_from_file_location("forge_capability_audit", ROOT / "tools" / "forge_capability_audit.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_cloudflare_range_dans_sa_famille():
    assert _audit()._famille("cloudflare_workers_ai") == "Cloudflare Workers AI"


def test_aucun_slot_ne_reste_sous_son_nom_brut():
    a = _audit()
    bruts = [s for s in a._slots_provider() or [] if a._famille(s) == s]
    assert not bruts, "slots sans famille declaree dans _FAMILLES : %s" % bruts


def test_providers_aligne_sur_le_readme_du_depot():
    a = _audit()
    v = a.c_providers((ROOT / "README.md").read_text(encoding="utf-8"))
    assert v["statut"] == a.ALIGNE, v
