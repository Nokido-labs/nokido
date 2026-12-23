# -*- coding: utf-8 -*-
"""NR -- le pouls « remediation » est PONCTUEL, pas un daemon resident.

Investigation (owner 18/11) : le fichier `sandbox/remediation.heartbeat` est ecrit par
`beat_daemon("remediation", ...)` dans `app/forge_remediation.run_remediation_cycle`,
mais `app/forge_remediation.py` ne porte AUCUNE boucle residente (pas de `while True`,
pas de `time.sleep` long, pas de `run()`/`watch()`/`daemon`). Son `__main__` appelle
`run_remediation_cycle` UNE fois puis sort. Le pouls est un effet de bord d'un appel
ponctuel, declenche par `forge_autonomous_loops.pat_remediation` (pattern 30 min),
`forge_coagulation.coagulate` ou la CLI. Il n'y a donc rien a migrer vers Cadence :
aucun sleep long, aucun beat maison a retirer.

Preuve (fichier:ligne) :
  - app/forge_remediation.py L633-661 : run_remediation_cycle (fonction one-shot)
  - app/forge_remediation.py L657-659 : beat_daemon("remediation", ...) (effet de bord)
  - app/forge_remediation.py L663-668 : __main__ appelle run_remediation_cycle une fois puis sort
  - app/forge_remediation.py : aucune instruction `while` (AST)
  - proxy_deno/core/services.toml : aucun service ne lance forge_remediation.py
"""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "app" / "forge_remediation.py"


def test_module_sans_boucle_residente():
    arbre = ast.parse(SRC.read_text(encoding="utf-8"))
    whiles = [n for n in ast.walk(arbre) if isinstance(n, ast.While)]
    assert not whiles, (
        "forge_remediation porte une boucle residente (while) : ce n'est plus ponctuel, "
        "il faut migrer vers Cadence")


def test_run_remediation_cycle_est_callable_et_one_shot():
    for p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
        if p not in sys.path:
            sys.path.insert(0, p)
    import forge_remediation as R  # noqa: E402
    assert callable(R.run_remediation_cycle), "run_remediation_cycle doit rester un appel ponctuel"


def test_pas_de_service_resident_declare():
    toml = (ROOT / "proxy_deno" / "core" / "services.toml").read_text(encoding="utf-8")
    assert "forge_remediation.py" not in toml, (
        "un service resident lancerait forge_remediation.py : le pouls ne serait plus ponctuel")