# -*- coding: utf-8 -*-
"""NR : lot 6 — les doublons v1 de la cartographie restent retirés.

Consigne consigne:consigne_atlas_lot6_doublons_v1.md@4c7be9f14c8d : retirer les
scripts v1 paralleles prouves sans usage. Etat mesure (probes job_727da045e640,
job_d39d4a40afbd, job_543535aa3c74) : les 4 candidats ont deja ete retires par
098b96866 (extract_static_graph, capture_runtime_traces, merge_call_graphs) et
2e0c130f5 (carto_ir), ancetres de HEAD — preuve d'usage repo-wide : 0 hit dans
le code pour capture_runtime_traces / merge_call_graphs / carto_ir, et pour
extract_static_graph une seule mention HISTORIQUE en doc
(docs/architecture/nokido_calls_audit.md:8, « premiere version ... faute
reconnue »), qui n'est pas un utilisateur vivant.

Ce NR tient l'etat desired : il echoue si (1) un fichier retiré reapparait, ou
(2) un module d'app/ ou tools/ reference encore un nom retire. Il ne touche ni
a app/forge_signal_atlas.py ni a docs/architecture/call_graph.ir.json.
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

# Borne explicite (motif du depot, cf. tests/nr/test_nr_coverage_ratchet_nr.py) : a froid
# (sessionstart + sync des datasets NR) ce NR depasse le --timeout=30 global de la CI.
pytestmark = pytest.mark.timeout(120)

# Fichiers prouves sans usage puis retires (lot 6) — jamais de retour.
RETIRES = [
    "scripts/extract_static_graph.py",
    "scripts/capture_runtime_traces.py",
    "scripts/merge_call_graphs.py",
    "scripts/carto_ir.py",
]

# Noms de module/stem de ces fichiers — jamais de reference vivante.
NOMS_RETIRES = [
    "extract_static_graph",
    "capture_runtime_traces",
    "merge_call_graphs",
    "carto_ir",
]

# Perimetre d'ou un nom retire ne doit plus etre cite (imports, importlib, docstrings).
PERIMETRE_CODE = ["app", "tools"]


def test_fichier_retire_qui_reapparait_echoue():
    """Un des 4 scripts v1 qui reapparait dans l'arbre = violation du lot 6."""
    presents = [c for c in RETIRES if (ROOT / c).exists()]
    assert not presents, (
        "doublons v1 cartographie reapparus dans l'arbre : "
        + ", ".join(presents)
    )


def test_module_app_ou_tools_qui_reference_un_nom_retire_echoue():
    """Aucun module d'app/ ou tools/ ne doit plus importer/citer un nom retire."""
    cites = []
    for dossier in PERIMETRE_CODE:
        base = ROOT / dossier
        if not base.is_dir():
            continue
        for py in sorted(base.rglob("*.py")):
            texte = py.read_text(encoding="utf-8", errors="replace")
            for nom in NOMS_RETIRES:
                if nom in texte:
                    cites.append(f"{py.relative_to(ROOT)} -> {nom}")
    assert not cites, (
        "noms de doublons v1 encore references dans le code : " + ", ".join(cites)
    )


def test_aucun_test_orphelin_ne_survit_au_retrait():
    """Les tests des candidats retires sont partis avec eux (aucun test orphelin)."""
    orphelins = []
    tests = ROOT / "tests"
    if tests.is_dir():
        for py in sorted(tests.rglob("*.py")):
            if py.name == Path(__file__).name:
                continue  # ce NR cite les noms pour les interdire
            texte = py.read_text(encoding="utf-8", errors="replace")
            for nom in NOMS_RETIRES:
                if nom in texte:
                    orphelins.append(f"{py.relative_to(ROOT)} -> {nom}")
    assert not orphelins, (
        "tests orphelins d'un doublon v1 : " + ", ".join(orphelins)
    )
