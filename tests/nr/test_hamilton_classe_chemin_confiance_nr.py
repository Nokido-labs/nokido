# -*- coding: utf-8 -*-
"""NR (derogation owner 19/10 ~21 h 45) -- le chemin de CONFIANCE porte aussi sa classe Hamilton.

Reste de bb:decision_owner_hamilton_arene_vibe_capture_20261016 (verifie par ANTIGRAVITY job_8dc0ace8 puis sur piece) :
`ensure_service` et `docker ensure-daemon` (app/forge_mcp_registry.py) passent par `spawn_as_trusted`, qui n'acceptait
pas de classe -- la carte des appelants (d50229242) les comptait « sans classe ». Le gate Hamilton n'agit pas sur le
compte de confiance (forge_sandbox_exec, `user != USER_TRUSTED`) : la classe y sert la TRACABILITE, pas un refus.
Contrat :
  1. `spawn_as_trusted(cmd, classe=...)` transmet la classe a `spawn_as_sandbox` ; defaut NORMAL ;
  2. les deux appels du registre (ensure_service, docker ensure-daemon) declarent classe="CRITIQUE".
"""
import ast
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from nokido_agent.app import forge_sandbox_exec as se  # noqa: E402


def test_spawn_as_trusted_transmet_sa_classe(monkeypatch):
    vus = []
    monkeypatch.setattr(se, "spawn_as_sandbox", lambda command, **kw: vus.append(kw) or {"ok": True})
    se.spawn_as_trusted("x", classe="CRITIQUE")
    se.spawn_as_trusted("y")
    assert vus[0].get("classe") == "CRITIQUE" and vus[0].get("user") == se.USER_TRUSTED
    assert vus[1].get("classe", "NORMAL") == "NORMAL"


def test_les_deux_appels_critiques_du_registre_declarent_leur_classe():
    # 23/11 : la fenetre fixe de 12 lignes avant l'appel ne voyait plus la commande (ensure_service a gagne
    # ~35 lignes entre `cmd = ...` et l'appel : agent, origine, environnement, traceparent). On relie chaque
    # appel a SA commande : l'argument litteral, ou la derniere affectation `cmd = ...` de la meme fonction.
    src = (RACINE / "app" / "forge_mcp_registry.py").read_text(encoding="utf-8")
    arbre = ast.parse(src)
    vus = {}
    for fonction in ast.walk(arbre):
        if not isinstance(fonction, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        affectations = sorted(
            (n.lineno, ast.get_source_segment(src, n.value) or "")
            for n in ast.walk(fonction)
            if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "cmd" for t in n.targets)
        )
        for n in ast.walk(fonction):
            if not (isinstance(n, ast.Call) and getattr(n.func, "id", None) == "spawn_as_trusted" and n.args):
                continue
            a0 = n.args[0]
            if isinstance(a0, ast.Name) and a0.id == "cmd":
                avant = [seg for ligne, seg in affectations if ligne < n.lineno]
                commande = avant[-1] if avant else ""
            else:
                commande = ast.get_source_segment(src, a0) or ""
            for cle in ("--service {svc} --state", "--ensure-daemon"):
                if cle in commande:
                    kw = {k.arg: getattr(k.value, "value", None) for k in n.keywords}
                    vus.setdefault(cle, set()).add(kw.get("classe"))
    assert set(vus) == {"--service {svc} --state", "--ensure-daemon"}, vus
    assert all(classes == {"CRITIQUE"} for classes in vus.values()), vus
