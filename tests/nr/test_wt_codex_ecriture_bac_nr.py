"""NR 22/11 (owner « corrige codex ») : Codex rendait « session en lecture seule, ecriture native bloquee »
(job_00cda915) : son bac Windows ecrit avec CodexSandboxUsers, qui n'a que (RX) sur nokido_worktrees/taches
(icacls mesure, job_b9b882ef4c62). Le worktree de tache d'un agent CODEX recoit CodexSandboxUsers:(OI)(CI)M, PAR NOM,
sur CE seul dossier ; aucun autre agent n'est touche ; un echec d'icacls est dit, jamais avale.
"""
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import forge_task_executor as M  # noqa: E402


def _runner(appels, rc=0):
    def run(cmd, **kw):
        appels.append(cmd)
        return SimpleNamespace(returncode=rc, stdout="", stderr="refus" if rc else "")
    return run


def test_codex_recoit_l_ecriture_par_nom_sur_son_seul_worktree(tmp_path):
    appels = []
    ok, motif = M._wt_accorder_ecriture_bac(tmp_path / "codex_abc", "CODEX", runner=_runner(appels))
    assert ok, motif
    assert appels == [["icacls", str(tmp_path / "codex_abc"), "/grant", "CodexSandboxUsers:(OI)(CI)M"]]


def test_autre_agent_rien_n_est_touche(tmp_path):
    appels = []
    ok, motif = M._wt_accorder_ecriture_bac(tmp_path / "antigravity_abc", "ANTIGRAVITY", runner=_runner(appels))
    assert ok and appels == [], (motif, appels)


def test_echec_icacls_est_dit(tmp_path):
    appels = []
    ok, motif = M._wt_accorder_ecriture_bac(tmp_path / "codex_abc", "CODEX", runner=_runner(appels, rc=5))
    assert not ok and "icacls" in motif and "rc=5" in motif
