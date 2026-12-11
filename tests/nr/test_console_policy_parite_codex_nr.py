"""NR -- Lot 4 T3 securite : parite ConsolePolicy avec codex-rs (SandboxMode x ApprovalPolicy).

Contre-verification de la faille alleguee (digestion T3 §1.6, wj_27d38b0692) :
ConsolePolicy (Phase 1b) n'exposait ni les trois modes sandbox codex-rs
(read-only / workspace-write / danger-full-access), ni les trois politiques
d'accord (never / on-failure / on-request), ni le confinement workspace.

Ce NR pur (zero reseau, zero service externe, tmp_path seul) verrouille :
1. Les enums et valeurs canoniques codex-rs (SandboxMode, ApprovalPolicy) et le refus fail-closed.
2. La retro-compatibilite Phase 1b par defaut (read-only + on-request).
3. La couche 1 (SandboxMode) : lecture seule, ecriture confinee au workspace (anti-traversal,
   anti-hors-workspace, anti-UNC, anti-reseau), acces complet (invariants durs maintenus).
4. La couche 2 (ApprovalPolicy) : never (jamais de PARK), on-failure (escalade PARK uniquement
   apres echec sandbox after_failure=True), on-request (PARK sur depassement ou escalate=True).
5. L'API instance, la methode decide/evaluate et les presets codex-rs (from_preset).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from app.forge_sandbox_exec import (  # noqa: E402
    ApprovalPolicy,
    ConsolePolicy,
    SandboxMode,
)


def test_enums_parite_codex_rs_valeurs_canoniques():
    assert {m.value for m in SandboxMode} == {
        "read-only",
        "workspace-write",
        "danger-full-access",
    }
    assert {p.value for p in ApprovalPolicy} == {
        "never",
        "on-failure",
        "on-request",
    }


def test_valeurs_invalides_ou_retirees_fail_closed():
    for bad_mode in ("", "yolo", "unrestricted", "external-sandbox"):
        with pytest.raises(ValueError):
            ConsolePolicy(sandbox_mode=bad_mode)
        dec, reason = ConsolePolicy.decide(["git", "status"], sandbox_mode=bad_mode)
        assert dec == "DENY"
        assert reason

    for bad_policy in ("", "always", "untrusted", "auto-approve"):
        with pytest.raises(ValueError):
            ConsolePolicy(approval_policy=bad_policy)
        dec, reason = ConsolePolicy.decide(["git", "status"], approval_policy=bad_policy)
        assert dec == "DENY"
        assert reason


def test_retro_compatibilite_phase_1b_defaut():
    assert ConsolePolicy.DEFAULT_SANDBOX_MODE == SandboxMode.READ_ONLY
    assert ConsolePolicy.DEFAULT_APPROVAL_POLICY == ApprovalPolicy.ON_REQUEST

    assert ConsolePolicy.decide(["git", "status"]) == ("ALLOW", "")
    assert ConsolePolicy.decide(["sc", "query", "LaForge"]) == ("ALLOW", "")
    assert ConsolePolicy.decide(["docker", "ps"]) == ("ALLOW", "")

    dec_write, _ = ConsolePolicy.decide(["git", "commit", "-m", "fix"])
    assert dec_write == "PARK"

    dec_interp, _ = ConsolePolicy.decide(["python", "-c", "pass"])
    assert dec_interp == "PARK"

    dec_shell, _ = ConsolePolicy.decide(["cmd", "/c", "dir"])
    assert dec_shell == "DENY"

    dec_meta, _ = ConsolePolicy.decide(["git", "status;whoami"])
    assert dec_meta == "DENY"

    dec_empty, _ = ConsolePolicy.decide([])
    assert dec_empty == "DENY"


def test_mode_read_only_bloque_ecritures_workspace(tmp_path):
    pol = ConsolePolicy(
        sandbox_mode=SandboxMode.READ_ONLY,
        approval_policy=ApprovalPolicy.ON_REQUEST,
        workspace=tmp_path,
    )
    assert pol.decide(["git", "status"])[0] == "ALLOW"
    assert pol.decide(["git", "add", "a.py"])[0] == "PARK"
    assert pol.decide(["pytest", "tests/a.py"])[0] == "PARK"
    assert pol.decide(["ruff", "check", "a.py"])[0] == "PARK"


def test_mode_workspace_write_autorise_ecriture_confinee():
    ws = Path("/nokido_test_ws")
    sub = ws / "sub"
    pol = ConsolePolicy(
        sandbox_mode="workspace-write",
        approval_policy="on-request",
        workspace=ws,
    )
    assert pol.decide(["git", "status"])[0] == "ALLOW"
    assert pol.decide(["git", "add", "sub/a.py"])[0] == "ALLOW"
    assert pol.decide(["git", "commit", "-m", "chore"])[0] == "ALLOW"
    assert pol.decide(["git", "add", "/nokido_test_ws/sub/a.py"])[0] == "ALLOW"
    assert pol.decide(["pytest", "/nokido_test_ws/test_x.py"])[0] == "ALLOW"
    assert pol.decide(["ruff", "check", "/nokido_test_ws/sub/a.py"], cwd=sub)[0] == "ALLOW"
    assert pol.decide(["mkdir", "/nokido_test_ws/nouveau"])[0] == "ALLOW"


def test_mode_workspace_write_refuse_evasion_hors_workspace_et_reseau():
    ws = Path("/nokido_test_ws")
    outside = Path("/nokido_test_outside")
    pol = ConsolePolicy(
        sandbox_mode="workspace-write",
        approval_policy="on-request",
        workspace=ws,
    )
    # Traversal relatif hors workspace
    assert pol.decide(["git", "add", "../nokido_test_outside/secret.txt"])[0] == "PARK"
    assert pol.decide(["ruff", "check", "../nokido_test_outside/a.py"])[0] == "PARK"
    # Chemin absolu hors workspace (POSIX et Windows)
    assert pol.decide(["ruff", "check", "/nokido_test_outside/a.py"])[0] == "PARK"
    assert pol.decide(["ruff", "check", "C:/Windows/win.ini"])[0] == "PARK"
    assert pol.decide(["git", "add", "--pathspec-from-file=/nokido_test_outside/p.txt"])[0] == "PARK"
    # cwd hors workspace
    assert pol.decide(["git", "add", "a.py"], cwd=outside)[0] == "PARK"
    # Chemin UNC
    assert pol.decide(["ruff", "check", r"\\serveur\partage\a.py"])[0] == "PARK"
    # Reseau / distant interdit en workspace-write (parite codex-rs network_access=false)
    assert pol.decide(["git", "push", "origin", "main"])[0] == "PARK"
    assert pol.decide(["git", "clone", "https://example.com/repo.git"])[0] == "PARK"
    # Commandes systeme hors perimetre workspace
    assert pol.decide(["docker", "run", "alpine"])[0] == "PARK"
    assert pol.decide(["sc", "stop", "LaForge"])[0] == "PARK"


def test_mode_workspace_write_sans_workspace_refuse_absolu_et_traversal():
    assert ConsolePolicy.decide(["git", "add", "app/a.py"], sandbox_mode="workspace-write")[0] == "ALLOW"
    assert ConsolePolicy.decide(["git", "add", "../secret.py"], sandbox_mode="workspace-write")[0] == "PARK"
    assert ConsolePolicy.decide(["ruff", "check", "/etc/passwd"], sandbox_mode="workspace-write")[0] == "PARK"


def test_mode_danger_full_access_leve_confinement_mais_garde_invariants_durs():
    ws = Path("/nokido_test_ws")
    outside = Path("/nokido_test_outside")
    pol = ConsolePolicy(
        sandbox_mode="danger-full-access",
        approval_policy="never",
        workspace=ws,
    )
    # Operations hors workspace / reseau / systeme autorisees
    assert pol.decide(["git", "push", "origin", "main"])[0] == "ALLOW"
    assert pol.decide(["docker", "run", "alpine"])[0] == "ALLOW"
    assert pol.decide(["sc", "stop", "LaForge"])[0] == "ALLOW"
    assert pol.decide(["ruff", "check", "/nokido_test_outside/a.py"], cwd=outside)[0] == "ALLOW"

    # Invariants durs TOUJOURS DENY meme en danger-full-access
    assert pol.decide([])[0] == "DENY"
    assert pol.decide(["cmd", "/c", "whoami"])[0] == "DENY"
    assert pol.decide(["powershell", "-File", "x.ps1"])[0] == "DENY"
    assert pol.decide(["git", "status&calc"])[0] == "DENY"
    # Flags d'evasion interpreteur toujours refuses sous never (jamais auto-ALLOW)
    assert pol.decide(["python", "-c", "pass"])[0] == "DENY"
    assert ConsolePolicy.decide(
        ["python", "-c", "pass"],
        sandbox_mode="danger-full-access",
        approval_policy="on-request",
    )[0] == "PARK"


def test_approval_never_jamais_de_park():
    pol = ConsolePolicy(
        sandbox_mode="read-only",
        approval_policy="never",
        workspace=Path("/nokido_test_ws"),
    )
    assert pol.decide(["git", "status"])[0] == "ALLOW"
    # Hors sandbox -> DENY (jamais PARK), meme avec after_failure ou escalate
    assert pol.decide(["git", "commit", "-m", "x"])[0] == "DENY"
    assert pol.decide(["git", "commit", "-m", "x"], after_failure=True)[0] == "DENY"
    assert pol.decide(["git", "commit", "-m", "x"], escalate=True)[0] == "DENY"
    # Escalade demandee meme sur commande sure -> DENY sous never (codex-rs never.md)
    assert pol.decide(["git", "status"], escalate=True)[0] == "DENY"


def test_approval_on_failure_escalade_uniquement_apres_echec():
    ws = Path("/nokido_test_ws")
    pol = ConsolePolicy(
        sandbox_mode="workspace-write",
        approval_policy="on-failure",
        workspace=ws,
    )
    # Dans le sandbox : ALLOW au 1er essai
    assert pol.decide(["git", "add", "a.py"])[0] == "ALLOW"

    # Hors sandbox au 1er essai (after_failure=False) : DENY sans prompt
    assert pol.decide(["git", "push", "origin", "main"])[0] == "DENY"
    assert pol.decide(["ruff", "check", "/nokido_test_outside/a.py"])[0] == "DENY"

    # Rejeu apres echec sandbox (after_failure=True) : PARK pour approbation humaine
    assert pol.decide(["git", "push", "origin", "main"], after_failure=True)[0] == "PARK"
    assert pol.decide(["ruff", "check", "/nokido_test_outside/a.py"], after_failure=True)[0] == "PARK"

    # Escalade explicite : refusee sans echec, parquee apres echec
    assert pol.decide(["git", "status"], escalate=True, after_failure=False)[0] == "DENY"
    assert pol.decide(["git", "status"], escalate=True, after_failure=True)[0] == "PARK"

    # Invariant dur : JAMAIS escalade meme avec after_failure=True
    assert pol.decide(["cmd", "/c", "whoami"], after_failure=True)[0] == "DENY"
    assert pol.decide(["git", "status|findstr"], after_failure=True)[0] == "DENY"


def test_approval_on_request_escalade_sur_demande(tmp_path):
    pol = ConsolePolicy(
        sandbox_mode="workspace-write",
        approval_policy="on-request",
        workspace=tmp_path,
    )
    assert pol.decide(["git", "add", "a.py"])[0] == "ALLOW"
    assert pol.decide(["git", "push", "origin", "main"])[0] == "PARK"
    # Demande explicite d'escalade sur commande autrement autorisee -> PARK
    assert pol.decide(["git", "add", "a.py"], escalate=True)[0] == "PARK"
    # Invariant dur reste DENY meme sur demande
    assert pol.decide(["powershell", "-NoProfile"], escalate=True)[0] == "DENY"


def test_presets_codex_rs_et_serialisation(tmp_path):
    p_ro = ConsolePolicy.from_preset("read-only", workspace=tmp_path)
    assert p_ro.sandbox_mode == SandboxMode.READ_ONLY
    assert p_ro.approval_policy == ApprovalPolicy.ON_REQUEST

    p_auto = ConsolePolicy.from_preset("auto", workspace=tmp_path)
    assert p_auto.sandbox_mode == SandboxMode.WORKSPACE_WRITE
    assert p_auto.approval_policy == ApprovalPolicy.ON_REQUEST

    p_full = ConsolePolicy.from_preset("full-access", workspace=tmp_path)
    assert p_full.sandbox_mode == SandboxMode.DANGER_FULL_ACCESS
    assert p_full.approval_policy == ApprovalPolicy.NEVER

    d = p_auto.to_dict()
    assert d["sandbox_mode"] == "workspace-write"
    assert d["approval_policy"] == "on-request"
    assert d["workspace"] == str(tmp_path.resolve())

    # evaluate() est synonyme de decide()
    assert p_auto.evaluate(["git", "add", "a.py"]) == p_auto.decide(["git", "add", "a.py"])

    with pytest.raises(ValueError):
        ConsolePolicy.from_preset("inconnu")
