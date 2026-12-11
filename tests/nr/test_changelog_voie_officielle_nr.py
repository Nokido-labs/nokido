# -*- coding: utf-8 -*-
"""NR - la voie officielle du controle de changelog, caracterisee de bout en bout.

`tools/forge_ci_reference.py` appelle `forge_changelog.py --check --jusqua <sha>` SANS --depuis :
la borne est origin/<branche courante>. Codes : 0 couvert, 1 un commit n'a pas de section,
2 origin/<branche> absent (aucun repli). Le script est COPIE dans un depot git jetable : son
ROOT s'y resout, rien du depot reel n'est lu ni ecrit.
"""
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest

# Sous-processus git et python : au-dela des 30 s de la suite, pytest-timeout tue toute la session.
pytestmark = pytest.mark.timeout(120)

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_ci_reference as R  # noqa: E402


def _git(depot, *args):
    # Isole de la configuration globale : identite, signature et hooks du poste ne jouent pas.
    r = subprocess.run(["git", "-c", "user.name=nr", "-c", "user.email=nr@example.invalid",
                        "-c", "commit.gpgsign=false", "-c", "core.hooksPath=%s" % (depot / "sans_hooks"),
                        "-C", str(depot), *args],
                       capture_output=True, text=True, errors="replace", timeout=60)
    assert r.returncode == 0, "git %s : %s" % (args, r.stderr)
    return r.stdout.strip()


def _commit(depot, sujet):
    _git(depot, "commit", "--allow-empty", "-m", sujet)
    return _git(depot, "rev-parse", "--short", "HEAD")


def _check(depot, sha):
    """La forme EXACTE de la voie officielle : ni --depuis, ni autre option."""
    r = subprocess.run([sys.executable, "tools/forge_changelog.py", "--check", "--jusqua", sha],
                       cwd=str(depot), capture_output=True, text=True, errors="replace", timeout=60)
    return r.returncode, r.stdout + r.stderr


@pytest.fixture
def depot(tmp_path):
    """Branche alpha : A publie (origin/alpha), B a pousser et couvert par une section."""
    (tmp_path / "tools").mkdir()
    shutil.copy(ROOT / "tools" / "forge_changelog.py", tmp_path / "tools" / "forge_changelog.py")
    _git(tmp_path, "init")
    _git(tmp_path, "symbolic-ref", "HEAD", "refs/heads/alpha")
    a = _commit(tmp_path, "chore: base")
    _git(tmp_path, "update-ref", "refs/remotes/origin/alpha", a)
    b = _commit(tmp_path, "feat: livre")
    (tmp_path / "CHANGELOG.md").write_text("# Changelog\n\n<!-- changelog: %s..%s -->\n" % (a, b),
                                           encoding="utf-8")
    return tmp_path, a, b


def test_couvert_rend_0(depot):
    chemin, _a, b = depot
    rc, sortie = _check(chemin, b)
    assert rc == 0 and "est couvert" in sortie, sortie


def test_commit_non_couvert_rend_1_et_la_borne_est_jusqua(depot):
    chemin, _a, b = depot
    c = _commit(chemin, "fix: oublie")
    rc, sortie = _check(chemin, c)
    assert rc == 1 and "1 commit(s)" in sortie, sortie
    # HEAD porte un commit non couvert, mais on certifie b : c'est --jusqua qui borne.
    rc, sortie = _check(chemin, b)
    assert rc == 0, sortie


def test_origin_de_la_branche_absent_rend_2_sans_repli(depot):
    chemin, a, b = depot
    _git(chemin, "update-ref", "-d", "refs/remotes/origin/alpha")
    # Une autre ref publiee existe : elle ne sert pas de borne de secours.
    _git(chemin, "update-ref", "refs/remotes/origin/autre", a)
    rc, sortie = _check(chemin, b)
    assert rc == 2 and "NON MESURE" in sortie, sortie


def test_la_ci_de_reference_appelle_cette_forme(tmp_path):
    appels = []

    def executer(cmd, **k):
        appels.append((list(cmd), k))
        return types.SimpleNamespace(returncode=0, stdout="Tous les gates bloquants passent", stderr="")

    R.main(["--sha", "abc123", "--dossier", str(tmp_path)], executer=executer)
    (seul,) = [(c, k) for c, k in appels if "tools/forge_changelog.py" in c]
    cmd, options = seul
    assert cmd == [sys.executable, "tools/forge_changelog.py", "--check", "--jusqua", "abc123"]
    assert options["cwd"] == R.ROOT
