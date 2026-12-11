"""NR pour la fusion 3 voies (`git merge-tree --write-tree`) et `predire_conflits` dans tools/forge_merge_gate.py."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import forge_merge_gate as mg  # noqa: E402


def _git(repo: Path, *args: str) -> str:
    r = subprocess.run(
        ["git", "-c", "safe.directory=*", *args],
        cwd=str(repo),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    return r.stdout.strip()


def _init_repo(tmp_path: Path, monkeypatch) -> Path:
    monkeypatch.setenv("NOKIDO_MOTIVATION_RESULTATS", str(tmp_path / "motivation.jsonl"))
    monkeypatch.setattr(mg, "JOURNAL_ARENE", tmp_path / "arene.jsonl")
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "alpha")
    _git(repo, "config", "user.email", "nr@example.com")
    _git(repo, "config", "user.name", "NR Test")

    (repo / "module.py").write_text(
        "\n".join([f"ligne_{i}" for i in range(1, 21)]) + "\n",
        encoding="utf-8",
    )
    (repo / "hors_plan.py").write_text("alpha_hors_plan = True\n", encoding="utf-8")
    (repo / "autre.py").write_text("autre = 0\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "base")
    return repo


def _setup_branches(repo: Path) -> dict[str, str]:
    base_sha = _git(repo, "rev-parse", "HEAD")

    # Branche 1 : modifie le bas de module.py (sans chevauchement avec alpha) + touche hors_plan.py
    _git(repo, "checkout", "-b", "wip_propre", base_sha)
    lignes = (repo / "module.py").read_text(encoding="utf-8").splitlines()
    lignes[-1] = "ligne_20_wip_propre"
    (repo / "module.py").write_text("\n".join(lignes) + "\n", encoding="utf-8")
    (repo / "hors_plan.py").write_text("ecrase_par_wip = True\n", encoding="utf-8")
    _git(repo, "add", "module.py", "hors_plan.py")
    _git(repo, "commit", "-m", "wip propre")
    sha_propre = _git(repo, "rev-parse", "HEAD")

    # Branche 2 : modifie la ligne 1 de module.py (conflit avec alpha)
    _git(repo, "checkout", "-b", "wip_conflit", base_sha)
    lignes_c = (repo / "module.py").read_text(encoding="utf-8").splitlines()
    lignes_c[0] = "ligne_1_wip_conflit"
    (repo / "module.py").write_text("\n".join(lignes_c) + "\n", encoding="utf-8")
    _git(repo, "add", "module.py")
    _git(repo, "commit", "-m", "wip conflit")
    sha_conflit = _git(repo, "rev-parse", "HEAD")

    # Branche 3 : modifie uniquement autre.py (propre)
    _git(repo, "checkout", "-b", "wip_autre", base_sha)
    (repo / "autre.py").write_text("autre = 42\n", encoding="utf-8")
    _git(repo, "add", "autre.py")
    _git(repo, "commit", "-m", "wip autre")
    sha_autre = _git(repo, "rev-parse", "HEAD")

    # Avancer alpha sur le haut de module.py (ligne 1)
    _git(repo, "checkout", "alpha")
    lignes_a = (repo / "module.py").read_text(encoding="utf-8").splitlines()
    lignes_a[0] = "ligne_1_alpha"
    (repo / "module.py").write_text("\n".join(lignes_a) + "\n", encoding="utf-8")
    _git(repo, "add", "module.py")
    _git(repo, "commit", "-m", "alpha avance ligne 1")

    return {
        "base": base_sha,
        "propre": sha_propre,
        "conflit": sha_conflit,
        "autre": sha_autre,
    }


def test_reconcilier_fusion_3_voies_propre_et_hors_plan_intact(tmp_path, monkeypatch):
    repo = _init_repo(tmp_path, monkeypatch)
    shas = _setup_branches(repo)

    r = mg.reconcilier(
        shas["propre"],
        ["module.py"],
        apply=True,
        agent="agy",
        sujet="fusion 3 voies propre",
        root=repo,
    )
    assert r["applique"] is True
    assert r["decision"] == "INTEGRE"
    assert r.get("fusion_3_voies", {}).get("avances") == ["module.py"]

    contenu = (repo / "module.py").read_text(encoding="utf-8")
    assert "ligne_1_alpha" in contenu
    assert "ligne_20_wip_propre" in contenu
    # Le fichier hors plan modifie dans wip_propre ne doit JAMAIS etre touche dans alpha
    assert (repo / "hors_plan.py").read_text(encoding="utf-8") == "alpha_hors_plan = True\n"


def test_reconcilier_fusion_3_voies_conflit_abandonne_avec_liste(tmp_path, monkeypatch):
    repo = _init_repo(tmp_path, monkeypatch)
    shas = _setup_branches(repo)
    avant_alpha = (repo / "module.py").read_text(encoding="utf-8")

    r = mg.reconcilier(
        shas["conflit"],
        ["module.py"],
        apply=True,
        agent="agy",
        sujet="fusion 3 voies conflit",
        root=repo,
    )
    assert r["applique"] is False
    assert r["decision"].startswith("ABANDON")
    assert "module.py" in r["decision"]
    assert r.get("conflits") == ["module.py"]
    assert (repo / "module.py").read_text(encoding="utf-8") == avant_alpha


def test_reconcilier_fallback_si_merge_tree_indisponible(tmp_path, monkeypatch):
    repo = _init_repo(tmp_path, monkeypatch)
    shas = _setup_branches(repo)
    vrai_git = mg._git

    def _faux_git(args, cwd=None, env=None):
        if args and args[0] == "merge-tree":
            return 129, "", "error: unknown option `write-tree'"
        return vrai_git(args, cwd=cwd, env=env)

    monkeypatch.setattr(mg, "_git", _faux_git)

    r = mg.reconcilier(
        shas["propre"],
        ["module.py"],
        apply=True,
        agent="agy",
        sujet="fallback ancien git",
        root=repo,
    )
    assert r["applique"] is False
    assert r["decision"].startswith("ABANDON")
    assert "module.py" in r["decision"]
    assert "indisponible" in r["decision"]


def test_predire_conflits_et_cli(tmp_path, monkeypatch, capsys):
    repo = _init_repo(tmp_path, monkeypatch)
    shas = _setup_branches(repo)
    head_avant = _git(repo, "rev-parse", "HEAD")

    res = mg.predire_conflits([shas["conflit"], shas["propre"], shas["autre"]], root=repo)
    assert res["resultats"][shas["conflit"]]["statut"] == "conflit"
    assert "module.py" in res["resultats"][shas["conflit"]]["conflits"]
    assert res["resultats"][shas["propre"]]["statut"] == "propre"
    assert res["resultats"][shas["propre"]]["conflits"] == []
    assert res["resultats"][shas["autre"]]["statut"] == "propre"
    assert res["resultats"][shas["autre"]]["conflits"] == []
    # Propres d'abord
    assert res["ordre_suggere"][:2] == [shas["propre"], shas["autre"]]
    assert res["ordre_suggere"][2] == shas["conflit"]
    assert _git(repo, "rev-parse", "HEAD") == head_avant

    rc = mg.main(["predire", shas["conflit"], shas["propre"], shas["autre"], "--depot", str(repo)])
    assert rc == 0
    sortie = json.loads(capsys.readouterr().out)
    assert sortie["ordre_suggere"] == res["ordre_suggere"]


def test_reconcilier_fusion_3_voies_conflit_hors_plan_ignore(tmp_path, monkeypatch):
    repo = _init_repo(tmp_path, monkeypatch)
    shas = _setup_branches(repo)
    # Creer un conflit sur hors_plan.py dans alpha (hors_plan.py a deja ete modifie dans wip_propre)
    (repo / "hors_plan.py").write_text("alpha_hors_plan_conflit = True\n", encoding="utf-8")
    _git(repo, "add", "hors_plan.py")
    _git(repo, "commit", "-m", "alpha modifie hors_plan")

    r = mg.reconcilier(
        shas["propre"],
        ["module.py"],
        apply=True,
        agent="agy",
        sujet="fusion 3 voies avec conflit hors plan",
        root=repo,
    )
    assert r["applique"] is True
    assert r["decision"] == "INTEGRE"
    assert "hors_plan.py" in r.get("fusion_3_voies", {}).get("conflits_hors_plan_ignores", [])
    assert (repo / "hors_plan.py").read_text(encoding="utf-8") == "alpha_hors_plan_conflit = True\n"
    contenu = (repo / "module.py").read_text(encoding="utf-8")
    assert "ligne_1_alpha" in contenu
    assert "ligne_20_wip_propre" in contenu
