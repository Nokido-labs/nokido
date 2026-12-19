"""REL-PR-002 (docs/ci/MATRICE_CONFORMITE_CICD_2026-12-09.md) : le controle exige avant fusion d'une PR de release est
la Suite pure publique. Elle ne se declenchait que sur `push` (main, essai/**) : une PR `bot/pr-main-*` ne la voyait
jamais passer et la release restait PENDANTE sans fin (constat 18/12, run 49577664939)."""
from __future__ import annotations

from pathlib import Path

import yaml

_WF = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "suite-pure.yml"


def _wf() -> dict:
    return yaml.safe_load(_WF.read_text(encoding="utf-8"))


def _declencheurs(wf: dict) -> dict:
    # PyYAML (YAML 1.1) lit la cle `on` comme le booleen True.
    return wf.get("on", wf.get(True)) or {}


def test_suite_pure_se_declenche_sur_les_pr_vers_main():
    pr = _declencheurs(_wf()).get("pull_request")
    assert isinstance(pr, dict), "pull_request absent : une PR de release n'aurait jamais son controle"
    assert pr.get("branches") == ["main"]


def test_suite_pure_jamais_pull_request_target():
    """pull_request_target donnerait jetons et secrets au code d'une PR externe : interdit."""
    assert "pull_request_target" not in _declencheurs(_wf())


def test_politique_reelle_ne_nomme_que_des_controles_produits():
    import sys

    sys.path.insert(0, str(_WF.parents[2] / "app"))
    import forge_github_app as fga

    pol = fga.politique_release_par_pr()
    assert pol["source"] != "absente" and isinstance(pol["actif"], bool)
    produits = {"Suite pure %s" % os_ for os_ in _wf()["jobs"]["suite-pure"]["strategy"]["matrix"]["os"]}
    assert pol["controles_requis"] and set(pol["controles_requis"]) <= produits


def test_nom_du_controle_exige_stable():
    """Le nom du check-run est ce que nomme config/release_par_pr.json : le changer casse la politique."""
    job = _wf()["jobs"]["suite-pure"]
    assert job["name"] == "Suite pure ${{ matrix.os }}"
    assert job["strategy"]["matrix"]["os"] == ["windows-latest"]
