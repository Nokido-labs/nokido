"""NR 21/11 (accord owner) : un executeur CLAUDE_HEADLESS_OAUTH ou MAMMOUTH_HEADLESS, sous provenance TASK_EXECUTOR,
ecrit dans SON worktree. Avant : REFUS `worktree_introuvable` (job_2143cd7f), livraison impossible par governed_edit.
Une identite inconnue reste refusee : jamais d'arbre partage.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import forge_worktree as W  # noqa: E402


def _wt(tmp_path, nom):
    d = tmp_path / nom
    d.mkdir()
    (d / ".git").write_text("gitdir: x\n", encoding="utf-8")
    return d


def test_claude_oauth_et_mammouth_ecrivent_dans_leur_worktree(tmp_path):
    for agent in ("CLAUDE_HEADLESS_OAUTH", "MAMMOUTH_HEADLESS"):
        d = _wt(tmp_path, agent.lower())
        r = W.cible_ecriture(agent, provenance=W._PROVENANCE_EXECUTEUR, wt_root=tmp_path)
        assert r["cible"] == "WORKTREE", (agent, r)
        assert Path(r["racine"]) == d, (agent, r)


def test_identite_inconnue_toujours_refusee(tmp_path):
    r = W.cible_ecriture("INCONNU_HEADLESS", provenance=W._PROVENANCE_EXECUTEUR, wt_root=tmp_path)
    assert r["cible"] == "REFUS", r
