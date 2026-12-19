"""NR 16/12 -- « limite gratuite » d'un modele HORS du pool opencode/ : reaffectation, jamais une boucle.

Mesure (logs/task_executor_opencode_nemotron.log L29283-29945, job_c7a981af) : 40+ « limite gratuite de
nokido/nvidia/nemotron-3.5-super-vl-120b-a12b -> modele suivant » en 1 h, toujours le MEME modele. La rotation
(`_gratuit_suivant`, `_modele_opencode_epuise`) ne s'applique qu'aux modeles `opencode/*` ; la branche `limite_modele`
de `_delegate_to_opencode` se rappelait sans borne avec le meme modele.

Contrat :
  - `_rotation_possible(modele)` : vrai seulement pour un modele du pool opencode/ ;
  - dans `_delegate_to_opencode`, la branche `limite_modele` consulte `_rotation_possible` AVANT de se rappeler.
"""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _chemin in (ROOT, ROOT / "tools", ROOT / "app"):
    if str(_chemin) not in sys.path:
        sys.path.insert(0, str(_chemin))

import forge_task_executor as T  # noqa: E402


def test_rotation_possible_pool_opencode():
    assert T._rotation_possible("opencode/beam-free") is True
    assert T._rotation_possible("OpenCode/Beam-Free") is True


def test_rotation_impossible_hors_pool():
    assert T._rotation_possible("nokido/nvidia/nemotron-3.5-super-vl-120b-a12b") is False
    assert T._rotation_possible("ollama/qwen2.5-coder:7b") is False
    assert T._rotation_possible("") is False


def test_branche_limite_consulte_la_rotation_avant_de_se_rappeler():
    arbre = ast.parse((ROOT / "tools" / "forge_task_executor.py").read_text(encoding="utf-8"))
    fn = next(n for n in ast.walk(arbre) if isinstance(n, ast.FunctionDef) and n.name == "_delegate_to_opencode")
    branche = next(n for n in ast.walk(fn) if isinstance(n, ast.If) and isinstance(n.test, ast.Name)
                   and n.test.id == "limite_modele")
    # ast.walk parcourt en LARGEUR : l'ordre des noeuds n'est pas l'ordre du source -> comparer les numeros de ligne
    lignes = {}
    for c in ast.walk(branche):
        if isinstance(c, ast.Call) and isinstance(c.func, ast.Name):
            lignes.setdefault(c.func.id, c.lineno)
    assert "_rotation_possible" in lignes, lignes
    assert lignes["_rotation_possible"] < lignes["_delegate_to_opencode"], lignes
