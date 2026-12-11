"""NR 22/11 : le reconciliateur suggerait « python tools/forge_merge_gate.py reconcilier <sha> <fichiers> --apply »,
syntaxe REFUSEE par l'argparse de forge_merge_gate (--commit/--sauvegarde/--fichiers) -- payee le 22/11 (gain 8).
Contrat : la commande suggeree est acceptee par le VRAI main() de forge_merge_gate et appelle la bonne fusion."""
import importlib
import shlex
import sys

wt = importlib.import_module("nokido_agent.tools.forge_worktree")
mg = importlib.import_module("nokido_agent.tools.forge_merge_gate")


def _executer(cmd, monkeypatch):
    appels = {}

    def espion(nom):
        def f(*a, **k):
            appels[nom] = (a, k)
            return {"decision": "ESPION_NR", "applique": False}
        return f

    monkeypatch.setattr(mg, "reconcilier", espion("reconcilier"))
    monkeypatch.setattr(mg, "reconcilier_sauvegarde", espion("reconcilier_sauvegarde"))
    argv = shlex.split(cmd, posix=True, comments=True)  # comme un shell : le commentaire final est ignore
    i = next(n for n, t in enumerate(argv) if t.endswith("forge_merge_gate.py"))
    monkeypatch.setattr(sys, "argv", argv[i:])
    try:
        mg.main()
    except SystemExit as e:
        assert e.code in (0, None, 1), f"argparse a refuse la commande suggeree : {cmd}"
    return appels


def test_commande_commit_acceptee_par_le_vrai_main(monkeypatch):
    cmd = wt.commande_fusion(["tools/a.py", "tests/nr/test_a_nr.py"], agent="OPENCODE_GLM", sha="abc123def456")
    appels = _executer(cmd, monkeypatch)
    assert "reconcilier" in appels, appels


def test_commande_sauvegarde_acceptee_par_le_vrai_main(monkeypatch):
    cmd = wt.commande_fusion(["tests/nr/test_b_nr.py"], agent="OPENCODE_DEFAUT2",
                             sauvegarde="C:/x/sandbox/sauvegardes_executeurs/OPENCODE_DEFAUT2/job_1")
    appels = _executer(cmd, monkeypatch)
    assert "reconcilier_sauvegarde" in appels, appels
