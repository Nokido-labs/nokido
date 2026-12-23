"""NR 22/11 (owner « corrige codex ») : Codex rendait ERR_INTERNAL « MCP tool call requires approval, but approval
policy is never » sur l'outil `run` du hub (job_d9e48cc4, job_7fe5be12), puis sur `skill` et les autres outils une fois
`run` seul approuve (job_3982ad70). Une tache Codex porte l'approbation par DEFAUT du SEUL serveur nokido-oauth ;
aucun autre serveur n'est approuve ; sans tache (sonde), aucun drapeau ajoute.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import forge_task_executor as M  # noqa: E402

_DRAPEAU = 'mcp_servers.nokido-oauth.default_tools_approval_mode="approve"'


def test_tache_codex_approuve_le_serveur_hub(tmp_path):
    args = M._args_codex(tmp_path, "M", "job_abcdef12_1795300000_oauth_x")
    assert _DRAPEAU in args
    assert args[-1] == "-"


def test_seul_le_serveur_hub_est_approuve(tmp_path):
    args = M._args_codex(tmp_path, "M", "job_abcdef12_1795300000_oauth_x")
    approbations = [a for a in args if "approval_mode" in a]
    assert approbations == [_DRAPEAU], approbations


def test_tache_codex_coupe_le_connecteur_apps(tmp_path):
    """20/12 (job_ba1d07c6, diag Codex) : la tache appelait `codex_apps/nokido.chercher_code`, serveur MCP integre a
    Codex (Feature::Apps, key "apps", default_enabled true) : approbation `never` -> refus, ERR_INTERNAL sans livrable.
    Ce serveur ne porte pas les en-tetes LaForge-Tache (worktree impose) : on le COUPE, on ne l'approuve pas."""
    args = M._args_codex(tmp_path, "M", "job_abcdef12_1795300000_oauth_x")
    joint = " ".join(args)
    assert "features.apps=false" in joint
    assert "codex_apps" not in joint  # jamais approuve


def test_sans_tache_aucun_drapeau_d_approbation(tmp_path):
    args = M._args_codex(tmp_path, None, None)
    assert not any("approval_mode" in a for a in args)
