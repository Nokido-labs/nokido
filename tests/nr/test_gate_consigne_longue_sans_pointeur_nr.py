"""NR 20/11 -- une tache assignee porte sa consigne par POINTEUR, jamais en prose longue (owner : « les assignations
doivent avoir des pointeurs vers task.md pour ne pas alourdir le payload, deja dit ! »).

Faute du jour : 6 `task assign` de 2 a 3 Ko de prose, alors que la forme existe depuis le 9/11
(`consigne:<nom>.md@<sha256[:12]>`, fichier depose dans sandbox/consignes/, tools/forge_task_executor.py:7466) ;
5/6 en echec. Contrats (garde tools/hook_capability_gate.py, MUR) :
  1. description > 600 car. sans pointeur dans `task assign` -> refus qui dit la forme ;
  2. pointeur avec empreinte -> admis, meme accompagne d'une phrase ;
  3. description courte, autre action, autre outil -> admis ;
  4. chemin reel : le hook lance sur l'evenement PreToolUse rend `deny`.
"""
import json
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "tools"))

import hook_capability_gate as G  # noqa: E402

LONGUE = "consigne en prose " * 60
OUTIL = "mcp__nokido-oauth__task"


def test_prose_longue_sans_pointeur_refusee():
    bloque, pourquoi = G.verdict_consigne_longue(OUTIL, {"action": "assign", "description": LONGUE})
    assert bloque and "sandbox/consignes/" in pourquoi and "@<sha12>" in pourquoi


def test_pointeur_avec_empreinte_admis():
    d = "consigne:ppr_strate_20261120.md@953fc63eefe1 — " + LONGUE
    assert G.verdict_consigne_longue(OUTIL, {"action": "assign", "description": d}) == (False, "")


def test_court_autre_action_autre_outil_admis():
    assert G.verdict_consigne_longue(OUTIL, {"action": "assign", "description": "courte"})[0] is False
    assert G.verdict_consigne_longue(OUTIL, {"action": "status", "description": LONGUE})[0] is False
    assert G.verdict_consigne_longue("mcp__nokido-oauth__run", {"action": "assign", "description": LONGUE})[0] is False


def test_chemin_reel_du_hook_rend_deny():
    ev = {"tool_name": OUTIL, "tool_input": {"action": "assign", "description": LONGUE}, "session_id": "nr_consigne"}
    r = subprocess.run([sys.executable, str(RACINE / "tools" / "hook_capability_gate.py")], input=json.dumps(ev),
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    assert '"permissionDecision": "deny"' in r.stdout, (r.stdout + r.stderr)[-600:]
