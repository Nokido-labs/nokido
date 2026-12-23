"""NR 16/12 (B90-7, avant armement de la regle d'intention) : le commit d'integration reporte les trailers Intent:.

`message_reconciliation` reportait `Changelog:` mais pas `Intent:` : une fois NOKIDO_INTENTION_CREATION_ARME pose,
TOUTE integration d'un nouveau module par `run action=integrer` aurait ete bloquee au prepare-commit-msg, meme si le
delegue avait declare son intention.
"""
from __future__ import annotations

import ast
import subprocess
from pathlib import Path

from nokido_agent.tools import forge_merge_gate as mg


def _git(cwd, *a):
    subprocess.run(["git", "-c", "safe.directory=*", *a], cwd=cwd, check=True, capture_output=True)


def test_message_reconciliation_reporte_intent():
    msg = mg.message_reconciliation("abc1234", "AGY", "feat: x", notes=["n1"], intentions=["outil de mesure du lot 3"])
    assert "Intent: outil de mesure du lot 3" in msg.splitlines()
    assert "Changelog: n1" in msg.splitlines()


def test_message_reconciliation_sans_intention_inchange():
    assert mg.message_reconciliation("abc1234", "AGY", "feat: x", notes=["n1"]) == \
        "integre(AGY): feat: x (reconcilie abc1234, fichiers nommes seuls)\n\nChangelog: n1"


def test_intentions_source_lit_les_trailers_de_la_livraison(tmp_path):
    _git(tmp_path, "init", "-q", "-b", "alpha")
    _git(tmp_path, "config", "user.email", "t@t")
    _git(tmp_path, "config", "user.name", "t")
    (tmp_path / "a.txt").write_text("a", encoding="utf-8")
    _git(tmp_path, "add", "a.txt")
    _git(tmp_path, "commit", "-q", "-m", "base")
    _git(tmp_path, "checkout", "-q", "-b", "livraison")
    (tmp_path / "b.txt").write_text("b", encoding="utf-8")
    _git(tmp_path, "add", "b.txt")
    _git(tmp_path, "commit", "-q", "-m", "feat: b\n\nIntent: porter la mesure B\nChangelog: aucun")
    assert mg._intentions_source("livraison", tmp_path) == ["porter la mesure B"]


def test_chemin_reconcilier_passe_les_intentions():
    """Actif PAR DEFAUT : l'appel de prod de message_reconciliation transmet intentions=..."""
    arbre = ast.parse(Path(mg.__file__).read_text(encoding="utf-8"))
    appels = [n for n in ast.walk(arbre) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "message_reconciliation"]
    assert appels and all(any(k.arg == "intentions" for k in c.keywords) for c in appels)
