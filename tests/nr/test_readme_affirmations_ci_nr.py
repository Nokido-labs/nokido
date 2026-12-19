# -*- coding: utf-8 -*-
"""NR -- regle 7 : les affirmations factuelles des README doivent etre prouvees par la CI.

Tests isoles sur `tmp_path` (aucune lecture du vrai depot ni des vrais workflows) :
  - positif : preuve d'installation 3 OS sur tag `v*` requise (`needs`) par `publish` ;
  - negatif : matrice amputee d'un OS, declencheur `essai/**` ou `workflow_dispatch` seul,
    ou `publish` sans dependance `needs` vers la preuve ;
  - negatif : affirmation Docker sur Linux/macOS sans job Linux/macOS lancant `docker compose` ;
  - liste blanche : table explicite `AFFIRMATIONS_CI` dans `tools/forge_readme_conformite.py`.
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


def _wf_release(
    declencheur: str = 'push:\n    tags:\n      - "v*"',
    oses: tuple[str, ...] = ("ubuntu-24.04", "windows-latest", "macos-latest"),
    publish_needs: str = "[verify-testpypi]",
    style_include: bool = True,
) -> str:
    if style_include:
        lignes_matrice = "\n".join("          - os: %s\n            name: job-%d" % (o, i)
                                   for i, o in enumerate(oses))
        bloc_matrice = "        include:\n%s" % lignes_matrice
    else:
        bloc_matrice = "        os: [%s]" % ", ".join(oses)
    return (
        "name: Release\n\n"
        "on:\n  %s\n\n"
        "jobs:\n"
        "  build:\n"
        "    runs-on: ubuntu-24.04\n"
        "    steps:\n"
        "      - run: echo build\n\n"
        "  verify-testpypi:\n"
        "    needs: [build]\n"
        "    runs-on: ${{ matrix.os }}\n"
        "    strategy:\n"
        "      fail-fast: false\n"
        "      matrix:\n"
        "%s\n"
        "    steps:\n"
        "      - run: python -m pip install nokido-agent\n\n"
        "  publish:\n"
        "    needs: %s\n"
        "    runs-on: ubuntu-24.04\n"
        "    environment: pypi\n"
        "    steps:\n"
        "      - run: echo publish\n"
        % (declencheur, bloc_matrice, publish_needs)
    )


def _depot_test(tmp_path: Path, extra_en: str = "", workflows: dict[str, str] | None = None) -> Path:
    readme = "# Nokido\n\n## Quick start\n\n%s\n\n%s\n" % (P.bloc(P.PAQUET, "0.20.15"), extra_en)
    tmp_path.mkdir(parents=True, exist_ok=True)   # 15/12 : un sous-dossier de tmp_path (« vide ») n'existe pas encore
    (tmp_path / "README.md").write_text(readme, encoding="utf-8")
    wf_dir = tmp_path / ".github" / "workflows"
    wf_dir.mkdir(parents=True, exist_ok=True)
    for nom, contenu in (workflows or {}).items():
        (wf_dir / nom).write_text(contenu, encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize("style_include", [True, False])
def test_positif_preuve_pypi_3_os_sur_tag_v(tmp_path: Path, style_include: bool):
    racine = _depot_test(
        tmp_path,
        extra_en="PyPI seulement apres la preuve d'installation sur Linux, Windows et macOS.\n",
        workflows={"release.yml": _wf_release(style_include=style_include)},
    )
    assert C.verifier(racine) == []


@pytest.mark.parametrize(
    ("os_manquant", "oses"),
    [
        ("macos", ("ubuntu-24.04", "windows-latest")),
        ("windows", ("ubuntu-24.04", "macos-latest")),
        ("linux", ("windows-latest", "macos-latest")),
    ],
)
def test_negatif_matrice_perd_un_os(tmp_path: Path, os_manquant: str, oses: tuple[str, ...]):
    racine = _depot_test(
        tmp_path,
        extra_en="PyPI seulement apres la preuve d'installation sur Linux, Windows et macOS.\n",
        workflows={"release.yml": _wf_release(oses=oses)},
    )
    ecarts = C.verifier(racine)
    assert [e.point for e in ecarts] == [7]
    detail = ecarts[0].detail.lower()
    assert "pypi" in detail and os_manquant in detail


@pytest.mark.parametrize(
    "declencheur",
    [
        'push:\n    branches:\n      - "essai/**"',
        "workflow_dispatch:",
    ],
)
def test_negatif_declencheur_essai_ou_workflow_dispatch_seul(tmp_path: Path, declencheur: str):
    racine = _depot_test(
        tmp_path,
        extra_en="PyPI seulement apres la preuve d'installation sur Linux, Windows et macOS.\n",
        workflows={"release.yml": _wf_release(declencheur=declencheur)},
    )
    ecarts = C.verifier(racine)
    assert [e.point for e in ecarts] == [7]
    assert "v*" in ecarts[0].detail


def test_negatif_publication_ne_depend_pas_de_la_preuve_3_os(tmp_path: Path):
    racine = _depot_test(
        tmp_path,
        extra_en="PyPI seulement apres la preuve d'installation sur Linux, Windows et macOS.\n",
        workflows={"release.yml": _wf_release(publish_needs="[build]")},
    )
    ecarts = C.verifier(racine)
    assert [e.point for e in ecarts] == [7]
    assert "needs" in ecarts[0].detail.lower()


@pytest.mark.parametrize(
    ("wf_docker", "os_manquant"),
    [
        ({}, "linux"),
        (
            {
                "docker.yml": (
                    "name: Docker Linux\n"
                    "on: [push]\n"
                    "jobs:\n"
                    "  docker-linux:\n"
                    "    runs-on: ubuntu-24.04\n"
                    "    steps:\n"
                    "      - run: docker compose -f docker/nokido/docker-compose.yml config\n"
                )
            },
            "macos",
        ),
        (
            {
                "docker.yml": (
                    "name: Sans docker compose\n"
                    "on: [push]\n"
                    "jobs:\n"
                    "  noop:\n"
                    "    runs-on: ${{ matrix.os }}\n"
                    "    strategy:\n"
                    "      matrix:\n"
                    "        os: [ubuntu-24.04, macos-latest]\n"
                    "    steps:\n"
                    "      - run: echo pas de compose\n"
                )
            },
            "macos",
        ),
    ],
)
def test_negatif_docker_linux_macos_sans_job_docker_compose(
    tmp_path: Path, wf_docker: dict[str, str], os_manquant: str
):
    workflows = {"release.yml": _wf_release(), **wf_docker}
    racine = _depot_test(
        tmp_path,
        extra_en="Docker fonctionne sur Linux et macOS.\n",
        workflows=workflows,
    )
    ecarts = C.verifier(racine)
    assert [e.point for e in ecarts] == [7]
    detail = ecarts[0].detail.lower()
    assert "docker" in detail and "docker compose" in detail and os_manquant in detail


def test_positif_docker_linux_macos_avec_job_docker_compose(tmp_path: Path):
    wf_docker = (
        "name: Docker\n"
        "on: [push]\n"
        "jobs:\n"
        "  compose:\n"
        "    runs-on: ${{ matrix.os }}\n"
        "    strategy:\n"
        "      matrix:\n"
        "        os: [ubuntu-24.04, macos-latest]\n"
        "    steps:\n"
        "      - run: |\n"
        "          docker compose -f docker/nokido/docker-compose.yml config\n"
    )
    racine = _depot_test(
        tmp_path,
        extra_en="Docker fonctionne sur Linux et macOS.\n",
        workflows={"release.yml": _wf_release(), "docker.yml": wf_docker},
    )
    assert C.verifier(racine) == []


def test_table_explicite_et_liste_blanche(tmp_path: Path):
    assert len(C.AFFIRMATIONS_CI) >= 2
    for entree in C.AFFIRMATIONS_CI:
        assert entree.nom and entree.exigence and callable(entree.verifier_ci)

    racine_vide = _depot_test(tmp_path / "vide", extra_en="Nokido supporte les pigeons voyageurs.\n", workflows={})
    ecarts = C.verifier(racine_vide)
    assert [e.point for e in ecarts] == [7]

    racine_ok = _depot_test(
        tmp_path / "ok",
        extra_en="Nokido supporte les pigeons voyageurs.\n",
        workflows={"release.yml": _wf_release()},
    )
    assert C.verifier(racine_ok) == []
