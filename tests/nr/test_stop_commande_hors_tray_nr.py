"""NR 01/12 -- « ou est la commande a coller, elle n'est pas au tray !!! reflexe systematique, ancre-le » (owner).

Une reponse qui donne a l'owner une ligne a lancer (bloc de code shell : $env:, Set-Location, pip install, claude...)
sans `hub demander_ordre ordre=commande-deposer` dans le meme tour est bloquee au Stop
(tools/hook_stop_attente_passive.py). Paye le 01/12 : ligne agent teams donnee deux fois dans le chat, jamais
deposee (corrige cmd-15ee7698d600). Observation possible par NOKIDO_GARDE_COMMANDE_TRAY=observation.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("hook_stop_nr_tray", ROOT / "tools" / "hook_stop_attente_passive.py")
hook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook)

TEXTE_FAUTIF = ("Essai : dans un nouveau terminal PowerShell :\n```\n$env:CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS = \"1\"; "
                "claude\n```\nPuis une tache bornee.")


def _transcript(tmp_path, outils):
    lignes = [{"type": "user", "message": {"role": "user", "content": "continue"}},
              {"type": "assistant", "message": {"role": "assistant", "content": [
                  {"type": "tool_use", "name": n, "input": i} for n, i in outils]}}]
    p = tmp_path / "t.jsonl"
    p.write_text("\n".join(json.dumps(x) for x in lignes), encoding="utf-8")
    return p


def test_commande_owner_sans_depot_bloquee(tmp_path):
    t = _transcript(tmp_path, [("mcp__nokido-oauth__run", {"action": "job_status"})])
    assert hook.depots_tray_du_tour(t) == 0
    raison = hook.decider_commande_hors_tray(TEXTE_FAUTIF, hook.depots_tray_du_tour(t))
    assert raison and "commande-deposer" in raison


def test_commande_owner_deposee_passe(tmp_path):
    t = _transcript(tmp_path, [("mcp__nokido-oauth__hub", {"action": "demander_ordre", "ordre": "commande-deposer",
                                                           "texte": "claude"})])
    assert hook.depots_tray_du_tour(t) == 1
    assert hook.decider_commande_hors_tray(TEXTE_FAUTIF, 1) is None


def test_autre_appel_au_hub_ne_compte_pas(tmp_path):
    t = _transcript(tmp_path, [("mcp__nokido-oauth__hub", {"action": "demander_ordre", "ordre": "commande-faite"})])
    assert hook.depots_tray_du_tour(t) == 0


def test_code_d_illustration_non_shell_ne_bloque_pas():
    texte = "Exemple :\n```python\nimport os\nprint(os.getcwd())\n```\n"
    assert hook.decider_commande_hors_tray(texte, 0) is None
    assert hook.decider_commande_hors_tray("Aucune commande ici.", 0) is None


def test_pip_install_en_bloc_powershell_bloque():
    texte = "```powershell\n& \"C:\\py\\python.exe\" -m pip install --no-deps x.whl\n```"
    assert hook.decider_commande_hors_tray(texte, 0)
