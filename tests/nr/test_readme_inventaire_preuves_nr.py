# -*- coding: utf-8 -*-
"""NR -- regle 8 : inventaire des preuves dans les tableaux Statut / Requirements des README.

Tests isoles sur `tmp_path` (aucune lecture du vrai depot ni des vrais workflows) :
  - drapeau `INVENTAIRE_ACTIF = False` par defaut (protection du vrai README avant colonne Proof) ;
  - positif : ligne ✅ avec `Proof` vers un test NR existant (`tests/nr/*.py::test_*`) ;
  - positif : mention `(source: ...)` vers un job de workflow existant ou un script de mesure date ;
  - negatif : ligne ✅ sans `Proof` / sans `(source: ...)` ;
  - negatif : `Proof` vers un fichier absent, un test absent, un job absent ou un script sans date ;
  - negatif : liste blanche -- une preuve hors tests NR / workflow / script date est refusee ;
  - positif : ligne `🟡 declared` (ou `⏸️` / `🔬`) sans `Proof` admise ;
  - positif : tableau non affirmant (ex. Client / Transport) ignore.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.timeout(30)

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import forge_readme_conformite as C  # noqa: E402
import forge_readme_pip as P  # noqa: E402


_WF_RELEASE_MIN = (
    "name: Release\n"
    "on:\n"
    "  push:\n"
    "    tags:\n"
    '      - "v*"\n'
    "jobs:\n"
    "  verify-testpypi:\n"
    "    runs-on: ${{ matrix.os }}\n"
    "    strategy:\n"
    "      matrix:\n"
    "        os: [ubuntu-24.04, windows-latest, macos-latest]\n"
    "    steps:\n"
    "      - run: echo ok\n"
    "  publish:\n"
    "    needs: [verify-testpypi]\n"
    "    runs-on: ubuntu-24.04\n"
    "    steps:\n"
    "      - run: echo publish\n"
)


def _depot_inventaire(
    tmp_path: Path,
    corps: str,
    fichiers: dict[str, str] | None = None,
) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    readme = "# Nokido\n\n## Quick start\n\n%s\n\n%s\n" % (P.bloc(P.PAQUET, "0.20.15"), corps)
    (tmp_path / "README.md").write_text(readme, encoding="utf-8")
    for rel, contenu in (fichiers or {}).items():
        cible = tmp_path / rel
        cible.parent.mkdir(parents=True, exist_ok=True)
        cible.write_text(contenu, encoding="utf-8")
    return tmp_path


def test_drapeau_inventaire_inactif_par_defaut(tmp_path: Path):
    assert C.INVENTAIRE_ACTIF is False
    racine = _depot_inventaire(
        tmp_path,
        "## Project status\n\n"
        "| Capability | Status | Proof |\n"
        "| --- | --- | --- |\n"
        "| Gate | ✅ operational | |\n",
    )
    assert C.verifier(racine) == []


def test_positif_ligne_coche_avec_proof_nr_existant(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(C, "INVENTAIRE_ACTIF", True)
    racine = _depot_inventaire(
        tmp_path,
        "## Requirements\n\n"
        "| Requirement | Status | Proof |\n"
        "| --- | --- | --- |\n"
        "| Python 3.12+ | ✅ achieved | tests/nr/test_exemple_nr.py::test_python_ok |\n",
        fichiers={
            "tests/nr/test_exemple_nr.py": "def test_python_ok():\n    assert True\n",
        },
    )
    assert C.verifier(racine) == []


def test_positif_source_workflow_et_script_mesure_date(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(C, "INVENTAIRE_ACTIF", True)
    racine = _depot_inventaire(
        tmp_path,
        "## Project status\n\n"
        "| Capability | Status |\n"
        "| --- | --- |\n"
        "| Wheel install | ✅ operational (source: .github/workflows/release.yml#verify-testpypi) |\n"
        "| Client RAM | ✅ measured 2026-10-30 (source: tools/bench/mesure_client.py) |\n",
        fichiers={
            ".github/workflows/release.yml": _WF_RELEASE_MIN,
            "tools/bench/mesure_client.py": "print('100 MB')\n",
        },
    )
    assert C.verifier(racine) == []


def test_negatif_coche_sans_proof(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(C, "INVENTAIRE_ACTIF", True)
    racine_colonne_vide = _depot_inventaire(
        tmp_path / "col_vide",
        "## Project status\n\n"
        "| Capability | Status | Proof |\n"
        "| --- | --- | --- |\n"
        "| Zero telemetry | ✅ achieved | |\n",
    )
    ecarts = C.verifier(racine_colonne_vide)
    assert [e.point for e in ecarts] == [8]

    racine_sans_colonne = _depot_inventaire(
        tmp_path / "sans_col",
        "## Requirements\n\n"
        "| Requirement | Measured |\n"
        "| --- | --- |\n"
        "| Python 3.12+ | 78 services |\n",
    )
    ecarts2 = C.verifier(racine_sans_colonne)
    assert [e.point for e in ecarts2] == [8]


@pytest.mark.parametrize(
    "proof_cell, fichiers",
    [
        ("tests/nr/test_absent_nr.py::test_x", {}),
        ("tests/nr/test_present_nr.py::test_inconnu", {"tests/nr/test_present_nr.py": "def test_autre():\n    pass\n"}),
        (".github/workflows/absent.yml#job", {".github/workflows/release.yml": _WF_RELEASE_MIN}),
        (
            ".github/workflows/ci.yml#job_absent",
            {
                ".github/workflows/release.yml": _WF_RELEASE_MIN,
                ".github/workflows/ci.yml": "name: CI\non: [push]\njobs:\n  lint:\n    runs-on: ubuntu-24.04\n",
            },
        ),
        ("tools/bench/mesure.py", {"tools/bench/mesure.py": "print(1)\n"}),
    ],
)
def test_negatif_proof_vers_cible_absente_ou_non_datee(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    proof_cell: str,
    fichiers: dict[str, str],
):
    monkeypatch.setattr(C, "INVENTAIRE_ACTIF", True)
    racine = _depot_inventaire(
        tmp_path,
        "## Project status\n\n"
        "| Capability | Status | Proof |\n"
        "| --- | --- | --- |\n"
        "| Claim | ✅ achieved | %s |\n" % proof_cell,
        fichiers=fichiers,
    )
    ecarts = C.verifier(racine)
    assert [e.point for e in ecarts] == [8]


def test_negatif_liste_blanche_preuve_non_reconnue_et_croix(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(C, "INVENTAIRE_ACTIF", True)
    racine = _depot_inventaire(
        tmp_path,
        "## Project status\n\n"
        "| Capability | Status | Proof |\n"
        "| --- | --- | --- |\n"
        "| Claim A | ✅ achieved | docs/note.md |\n"
        "| Claim B | ❌ gap | |\n",
        fichiers={"docs/note.md": "# note\n"},
    )
    ecarts = C.verifier(racine)
    assert [e.point for e in ecarts] == [8, 8]


def test_positif_ligne_jaune_declared_sans_proof(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(C, "INVENTAIRE_ACTIF", True)
    racine = _depot_inventaire(
        tmp_path,
        "## Project status\n\n"
        "| Capability | Status | Proof |\n"
        "| --- | --- | --- |\n"
        "| Future support | 🟡 declared | |\n"
        "| A2A Tier-1 | ⏸️ paused | — |\n"
        "| Neuromorphic | 🔬 future | |\n",
    )
    assert C.verifier(racine) == []


def test_positif_table_non_affirmante_ignoree(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(C, "INVENTAIRE_ACTIF", True)
    racine = _depot_inventaire(
        tmp_path,
        "## Connect a client\n\n"
        "| Client | Transport |\n"
        "| --- | --- |\n"
        "| Claude Code | MCP Streamable HTTP |\n",
    )
    assert C.verifier(racine) == []


def test_bloc_statut_texte_avec_et_sans_source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(C, "INVENTAIRE_ACTIF", True)
    racine_ok = _depot_inventaire(
        tmp_path / "ok",
        "## 🔬 Project status\n\n"
        "```text\n"
        "                                  DECLARED             EVIDENCE IN THIS REPOSITORY\n"
        "ANATOMY\n"
        "  Census                          ✅ achieved          `forge_module_census` (source: tests/nr/test_census_nr.py)\n"
        "  Circadian                       🟡 declared          planned\n"
        "```\n",
        fichiers={"tests/nr/test_census_nr.py": "def test_c():\n    pass\n"},
    )
    assert C.verifier(racine_ok) == []

    racine_ko = _depot_inventaire(
        tmp_path / "ko",
        "## 🔬 Project status\n\n"
        "```text\n"
        "                                  DECLARED             EVIDENCE IN THIS REPOSITORY\n"
        "ANATOMY\n"
        "  Census                          ✅ achieved          `forge_module_census`\n"
        "```\n",
    )
    assert [e.point for e in C.verifier(racine_ko)] == [8]
