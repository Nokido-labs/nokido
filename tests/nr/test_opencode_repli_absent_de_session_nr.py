"""NR 16/12 -- un modele de REPLI absent de la session OpenCode reaffecte la tache SANS lancer la session.

Autopsie E-003 (job_9012bd60, logs/task_executor_opencode_glm.log L59266-59310) : quota z.ai epuise -> repli sur
`openrouter/cohere/north-mini-code:free` (config/opencode_instances.json), ABSENT de la session (seuls des ollama/*
disponibles). `_choisir_modele` rendait None + une note, mais `_delegate_to_opencode` envoyait quand meme la consigne
au modele par defaut : 9 min de session pour RIEN_PRODUIT, 2403 s au total, coupe-circuit GLM ouvert.

Contrat :
  - `_motif_repli_absent(modele, modele_choisi, en_repli, note)` rend un motif seulement en repli, modele demande
    non vide et non retenu par la session ; sinon None (principal absent = comportement inchange) ;
  - dans `_delegate_to_opencode`, ce motif est evalue AVANT `_prompt_opencode_veille` (aucun prompt envoye).
"""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _chemin in (ROOT, ROOT / "tools", ROOT / "app"):
    if str(_chemin) not in sys.path:
        sys.path.insert(0, str(_chemin))

import forge_task_executor as T  # noqa: E402

REPLI = "openrouter/cohere/north-mini-code:free"


def test_repli_absent_donne_un_motif():
    motif = T._motif_repli_absent(REPLI, None, True, "modele %s absent de la session ; disponibles : ollama/x" % REPLI)
    assert motif and REPLI in motif and "absent" in motif, motif


def test_repli_present_aucun_motif():
    assert T._motif_repli_absent(REPLI, REPLI, True, "") is None


def test_principal_absent_hors_repli_inchange():
    assert T._motif_repli_absent("opencode/x-free", None, False, "absent") is None


def test_modele_vide_aucun_motif():
    assert T._motif_repli_absent("", None, True, "") is None


def test_motif_evalue_avant_le_prompt():
    arbre = ast.parse((ROOT / "tools" / "forge_task_executor.py").read_text(encoding="utf-8"))
    fn = next(n for n in ast.walk(arbre) if isinstance(n, ast.FunctionDef) and n.name == "_delegate_to_opencode")
    lignes_motif = [n.lineno for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                    and n.func.id == "_motif_repli_absent"]
    lignes_prompt = [n.lineno for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                     and n.func.id == "_prompt_opencode_veille"]
    assert lignes_motif, "_delegate_to_opencode n'evalue pas le repli absent"
    assert lignes_prompt and min(lignes_motif) < min(lignes_prompt), (lignes_motif, lignes_prompt)
