"""NR 18/11 (job_64d451ff) : Codex delegue a ecrit dans l'ARBRE PARTAGE alors que l'executeur le lance par
`codex exec -C <worktree de la tache>`. Cause mesuree : il ecrivait par `governed_edit` du hub (consigne de
RULES_SHARED), sous son identite OAuth que `forge_worktree.cible_ecriture` ne classe pas executeur -> PARTAGE.

La regle doit EMANER de Nokido : c'est l'executeur qui la sert a chaque tache Codex, pas la bonne volonte de
l'agent. Ce NR verrouille le texte servi.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_task_executor as T  # noqa: E402


def test_consigne_codex_impose_l_ecriture_native_dans_son_worktree():
    txt = T._CONSIGNE_GIT_CODEX
    assert "[Worktree Nokido]" in txt
    assert "NATIVEMENT" in txt and "worktree" in txt
    assert "RELATIFS" in txt


def test_consigne_codex_interdit_governed_edit_qui_vise_l_arbre_partage():
    txt = T._CONSIGNE_GIT_CODEX
    i = txt.find("[Worktree Nokido]")
    assert i >= 0
    bloc = txt[i:]
    assert "N'appelle PAS `governed_edit`" in bloc
    assert "arbre PARTAGE" in bloc


def test_consigne_codex_refus_d_ecriture_native_arrete_sans_repli():
    bloc = T._CONSIGNE_GIT_CODEX
    assert "CodexSandbox" in bloc
    assert "jamais de repli" in bloc


def _entetes(args):
    vals = [args[i + 1] for i, a in enumerate(args[:-1]) if a == "-c" and "http_headers" in args[i + 1]]
    return vals[0] if vals else None


def test_args_codex_marque_la_session_mcp_comme_executeur_de_sa_tache(tmp_path):
    """Le garde vit dans le HUB : en-tete TASK_EXECUTOR -> cible_ecriture rend WORKTREE ou REFUS, jamais PARTAGE
    (codex-rs : StreamableHttp porte http_headers a cote de l'OAuth)."""
    args = T._args_codex(tmp_path, "S", tache="job_a9ceac98_1795016599_oauth_nkc_nb_cvt_need_clarify")
    h = _entetes(args)
    assert h is not None, args
    assert h.startswith("mcp_servers.nokido-oauth.http_headers=")
    assert '"LaForge-Provenance"="TASK_EXECUTOR"' in h
    from forge_worktree import court_tache
    assert '"LaForge-Tache"="%s"' % court_tache("job_a9ceac98_1795016599_oauth_nkc_nb_cvt_need_clarify") in h
    assert args[-1] == "-"


def test_args_codex_sans_tache_inchange(tmp_path):
    assert _entetes(T._args_codex(tmp_path, "S")) is None
    assert _entetes(T._args_codex(tmp_path)) is None


def test_consigne_codex_garde_le_contrat_git_et_critique():
    txt = T._CONSIGNE_GIT_CODEX
    assert "ne lance ni `git add`" in txt.lower()
    assert "ne se contourne PAS" in txt and "ARRETE-TOI" in txt and "derogation" in txt
