"""NR 22/11 : la revue du gain 9 (047f4ce61) a ete classee [RAPPORT_INVENTE] (6/8 chemins « absents ») alors qu'elle
citait les fichiers de la branche REVUE (9d3cbfe3b), absents du HEAD du reviseur par construction. Contrat : un chemin
cite existe aussi s'il existe a un commit CITE dans le rapport ; un chemin qui n'existe nulle part reste invente."""
import importlib
import subprocess

te = importlib.import_module("nokido_agent.tools.forge_task_executor")


def _git(d, *a):
    return subprocess.run(["git", "-C", str(d), *a], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", check=True).stdout.strip()


def _depot(tmp_path):
    d = tmp_path / "depot"
    d.mkdir()
    _git(d, "init", "-q", "-b", "alpha")
    _git(d, "config", "user.email", "nr@local")
    _git(d, "config", "user.name", "nr")
    (d / "base.txt").write_text("base")
    _git(d, "add", "-A")
    _git(d, "commit", "-qm", "base")
    base = _git(d, "rev-parse", "HEAD")
    _git(d, "checkout", "-qb", "revue")
    (d / "tools").mkdir()
    for n in ("bench_a.py", "bench_b.py"):
        (d / "tools" / n).write_text("x = 1\n")
    _git(d, "add", "-A")
    _git(d, "commit", "-qm", "livraison revue")
    revu = _git(d, "rev-parse", "--short=9", "HEAD")
    _git(d, "checkout", "-q", "alpha")
    return d, base, revu


def _livrer_rapport(d, texte):
    (d / "docs" / "rapports").mkdir(parents=True, exist_ok=True)
    (d / "docs" / "rapports" / "revue.md").write_text(texte, encoding="utf-8")
    _git(d, "add", "-A")
    _git(d, "commit", "-qm", "rapport")


def test_revue_citant_la_branche_revue_n_est_pas_inventee(tmp_path):
    d, base, revu = _depot(tmp_path)
    _livrer_rapport(d, f"Diff lu : `git diff {base} {revu}`\n- `tools/bench_a.py` : OK\n- `tools/bench_b.py` : DEFAUT\n")
    assert te._rapport_invente(str(d), (base,)) is None


def test_chemins_inexistants_partout_restent_inventes(tmp_path):
    d, base, revu = _depot(tmp_path)
    _livrer_rapport(d, f"Diff lu : `git diff {base} {revu}`\n- `tools/fantome_un.py`\n- `tools/fantome_deux.py`\n")
    assert (te._rapport_invente(str(d), (base,)) or "").startswith("[RAPPORT_INVENTE]")
