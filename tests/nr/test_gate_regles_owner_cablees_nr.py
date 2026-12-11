"""NR 15/11 : des regles owner qui ne vivaient que dans les fiches memoire passent EN DUR dans le garde.

Owner 15/11 : « si tu vois d'autres mecanismes a mettre en dur qui ne vivent que dans les fiches memoire, fais-le ».
Chaque cas cite la fiche d'origine. Fonctions PURES du garde, aucun reseau, aucune base.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import hook_capability_gate as g  # noqa: E402

HUB = "mcp__nokido-oauth__hub"
TASK = "mcp__nokido-oauth__task"
RUN = "mcp__nokido-oauth__run"


# feedback_delegation_preflight_omniroute_2026-11-03 : jamais « RESERVE A » (bloque la reaffectation)
def test_assign_reserve_a_refuse():
    bloque, pourquoi = g.verdict_regles_owner(TASK, {"action": "assign", "agent": "ANTIGRAVITY",
                                                     "description": "RESERVE A ANTIGRAVITY. taille: L. ..."})
    assert bloque and "RESERVE A" in pourquoi


def test_assign_ordinaire_passe():
    assert g.verdict_regles_owner(TASK, {"action": "assign", "description": "taille: M. NR ROUGE D'ABORD."})[0] is False


# feedback_commande_tray_powershell_natif_2026-11-09 : la commande du tray est collee dans PowerShell 7
@pytest.mark.parametrize("texte", ['powershell -Command "Stop-Process -Id $p"', "pwsh -c 'Get-Process'",
                                   'powershell.exe -NoProfile -Command "x"'])
def test_tray_powershell_imbrique_refuse(texte):
    bloque, pourquoi = g.verdict_regles_owner(HUB, {"action": "demander_ordre", "ordre": "commande-deposer",
                                                    "texte": texte})
    assert bloque and "natif" in pourquoi.lower()


def test_tray_natif_passe():
    assert g.verdict_regles_owner(HUB, {"action": "demander_ordre", "ordre": "commande-deposer",
                                        "texte": "Restart-Service -Name NokidoOllama"})[0] is False


# feedback_jamais_de_ci_sans_accord_owner_2026-10-14 : aucune CI de reference / complete sans GO owner
def test_ci_reference_sans_go_refusee():
    bloque, pourquoi = g.verdict_regles_owner(RUN, {"action": "run_job", "script": "C:/x/Nokido/tools/ci_local.py",
                                                    "script_args": "--reference abc123", "explanation": "pre-vol"})
    assert bloque and "GO owner" in pourquoi


def test_ci_reference_avec_go_passe():
    assert g.verdict_regles_owner(RUN, {"action": "run_job", "script": "tools/ci_local.py",
                                        "script_args": "--reference abc123",
                                        "explanation": "GO owner 15/11 pre-vol 5"})[0] is False


def test_ci_local_cible_hors_reference_passe():
    assert g.verdict_regles_owner(RUN, {"action": "trusted_script", "path": "tools/ci_local.py",
                                        "script_args": "--liste-pure", "explanation": "lecture"})[0] is False


# feedback_never_echo_credentials : jamais une commande qui affiche un secret
@pytest.mark.parametrize("outil,entree", [
    ("Bash", {"command": "git -C x remote -v"}),
    ("Bash", {"command": "git config --get remote.origin.url"}),
    (RUN, {"action": "shell", "code": "printenv"}),
    (RUN, {"action": "shell", "commands": ["dir", "set"]}),
    ("PowerShell", {"command": "Get-ChildItem env:"}),
])
def test_commande_qui_affiche_un_secret_refusee(outil, entree):
    bloque, pourquoi = g.verdict_regles_owner(outil, entree)
    assert bloque and "secret" in pourquoi


@pytest.mark.parametrize("outil,entree", [
    ("Bash", {"command": "git -C x status --short"}),
    (RUN, {"action": "shell", "code": "set_trace_off.py"}),
    ("PowerShell", {"command": "$env:USERPROFILE"}),
])
def test_commande_ordinaire_passe(outil, entree):
    assert g.verdict_regles_owner(outil, entree)[0] is False


# 15/11 : pid 15644 arrete au tray pris pour une session agy, c'etait l'executeur ANTIGRAVITY
def test_tray_stop_process_rappelle_l_identite():
    touche, msg = g.verdict_forme(HUB, {"action": "demander_ordre", "ordre": "commande-deposer",
                                        "texte": "Stop-Process -Id 15644 -Force"})
    assert touche and "cmdline" in msg
