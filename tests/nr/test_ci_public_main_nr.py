"""NR CI-PUBLIC-MAIN-001 (matrice, owner 12/12 « chainer la chaine de confiance »).

Le depot public n'avait AUCUNE suite sur `main` : `suite-pure.yml` ne tournait que sur `essai/**`, et en observation
(rc force a 0) -- une coche verte n'y aurait rien prouve. Contrat : push `main` declenche ; sur `main` le job est
BLOQUANT (jamais `--observation`) ; `essai/**` reste en observation ; aucun secret, permissions en lecture.
"""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows" / "suite-pure.yml"


def _wf():
    return yaml.safe_load(WF.read_text(encoding="utf-8"))


def _on(wf):
    return wf.get("on", wf.get(True))  # PyYAML lit `on:` comme le booleen True


def _etape():
    etapes = _wf()["jobs"]["suite-pure"]["steps"]
    return next(e for e in etapes if "Suite pure" in (e.get("name") or ""))


def test_push_main_declenche_la_suite():
    branches = _on(_wf())["push"]["branches"]
    assert "main" in branches and "essai/**" in branches


def test_main_bloquant_jamais_en_observation():
    run = _etape()["run"]
    bloc_main = run.split("else")[0]
    assert '"$REF_NAME" = "main"' in run
    assert "--observation" not in bloc_main, "sur main, le rc reel doit remonter (une coche verte doit prouver)"
    assert "--observation" in run.split("else")[1], "hors main, observation conservee"
    assert "github.ref_name" in str(_etape().get("env"))


def test_aucun_secret_et_lecture_seule():
    texte = WF.read_text(encoding="utf-8")
    assert "secrets." not in texte
    assert _wf()["permissions"] == {"contents": "read"}
