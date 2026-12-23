"""NR 19/12 OSPS-BR-01.01 : aucune entree non fiable n'est interpolee directement dans un bloc `run:` d'un workflow.

`${{ github.event.* }}`, `${{ inputs.* }}`, `${{ github.head_ref }}` ou une sortie d'etape/job dans `run:` est
substituee AVANT le shell : un titre de PR ou un nom de branche devient du code execute (injection de script). La forme
sure passe la valeur par `env:` puis la lit en variable shell (`"$TITRE"`). Releve du 19/12 : 0 site (job_81a60562ddfa).
"""
import re
from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parents[2]
EXPR = re.compile(r"\$\{\{\s*([^}]+?)\s*\}\}")
NON_FIABLE = re.compile(r"github\.event\.|inputs\.|github\.head_ref|steps\.[\w-]+\.outputs|needs\.[\w-]+\.outputs")


def releve(dossier: Path) -> dict:
    sites, workflows, runs, expressions = [], 0, 0, 0
    for wf in sorted(dossier.glob("*.y*ml")):
        doc = yaml.safe_load(wf.read_text(encoding="utf-8")) or {}
        workflows += 1
        for jn, job in (doc.get("jobs") or {}).items():
            for i, st in enumerate((job or {}).get("steps") or []):
                run = (st or {}).get("run")
                if not isinstance(run, str):
                    continue
                runs += 1
                for e in EXPR.findall(run):
                    expressions += 1
                    if NON_FIABLE.search(e):
                        sites.append("%s [%s #%d] %s" % (wf.name, jn, i, e))
    return {"sites": sites, "workflows": workflows, "runs": runs, "expressions": expressions}


def test_aucune_entree_non_fiable_interpolee_dans_run():
    r = releve(RACINE / ".github" / "workflows")
    assert r["workflows"] >= 5 and r["runs"] >= 20, "scanner aveugle : %s" % r
    assert r["sites"] == [], r["sites"]


def entrees_libres_non_validees(dossier: Path) -> list:
    """Entree `string` d'un dispatch/call qu'AUCUNE etape ne lit par env: pour la passer a `grep -Eq` (liste blanche)."""
    manquantes = []
    for wf in sorted(dossier.glob("*.y*ml")):
        doc = yaml.safe_load(wf.read_text(encoding="utf-8")) or {}
        on = doc.get(True, doc.get("on"))
        libres = set()
        if isinstance(on, dict):
            for ev in ("workflow_dispatch", "workflow_call"):
                for k, v in ((on.get(ev) or {}) if isinstance(on.get(ev), dict) else {}).get("inputs", {}).items():
                    if (v or {}).get("type", "string") == "string":
                        libres.add(k)
        valides = set()
        for job in (doc.get("jobs") or {}).values():
            for st in (job or {}).get("steps") or []:
                env, run = (st or {}).get("env") or {}, (st or {}).get("run") or ""
                if "grep -Eq" in run:
                    valides |= {k for k in libres if any("inputs.%s" % k in str(v) for v in env.values())}
        manquantes += ["%s:%s" % (wf.name, k) for k in sorted(libres - valides)]
    return manquantes


def test_toute_entree_libre_est_validee_par_liste_blanche():
    assert entrees_libres_non_validees(RACINE / ".github" / "workflows") == []


def test_liste_blanche_installation_accepte_le_legitime_refuse_le_piege():
    doc = (RACINE / ".github/workflows/installation-complete.yml").read_text(encoding="utf-8")
    rx_paquet, rx_version = re.findall(r"grep -Eq '([^']+)'", doc)[:2]
    for bon in ("nokido-agent", "nokido-agent[organisme]", "nokido-agent[organisme]==0.23.2", "nokido-agent==1.0.0rc1"):
        assert re.fullmatch(rx_paquet, bon), bon
    for piege in ("git+https://exemple.invalid/x.git", "autre-paquet", "nokido-agent; rm -rf /",
                  "nokido-agent==0.1 --index-url https://exemple.invalid", "../nokido_agent.whl"):
        assert not re.fullmatch(rx_paquet, piege), piege
    assert re.fullmatch(rx_version, "0.23.2") and not re.fullmatch(rx_version, "0.23.2; curl x")


def test_temoin_negatif_injection_vue(tmp_path):
    (tmp_path / "x.yml").write_text(
        "on: pull_request\njobs:\n  j:\n    runs-on: ubuntu-latest\n    steps:\n"
        "      - run: echo \"${{ github.event.pull_request.title }}\"\n"
        "      - env:\n          T: ${{ github.event.pull_request.title }}\n        run: echo \"$T\"\n",
        encoding="utf-8")
    r = releve(tmp_path)
    assert r["sites"] == ["x.yml [j #0] github.event.pull_request.title"], r
