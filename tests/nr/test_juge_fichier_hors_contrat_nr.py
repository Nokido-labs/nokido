"""NR 21/11 : le juge de livraison refuse tout fichier AJOUTE hors contrat (sauf NR apportes sous tests/)."""
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]


@pytest.fixture()
def ex(tmp_path, monkeypatch):
    if str(RACINE) not in sys.path:
        sys.path.insert(0, str(RACINE))
    spec = importlib.util.spec_from_file_location(
        "forge_task_executor_nr_hors_contrat",
        RACINE / "tools" / "forge_task_executor.py",
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "ROOT", tmp_path / "racine_vide")
    monkeypatch.setattr(mod, "_racine_worktrees_taches", lambda: tmp_path / "taches_vides")
    monkeypatch.setattr(mod, "_rejouer_contrat_tests", lambda *a, **k: ("VERT", "1 tests passes"))
    return mod


def _git(d, *a):
    subprocess.run(
        ["git", "-C", str(d), "-c", "user.email=t@t", "-c", "user.name=t", *a],
        check=True,
        capture_output=True,
    )


def _ecrire(wd, rel, contenu="x = 1\n"):
    p = Path(wd) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(contenu, encoding="utf-8")


def _depot(tmp_path):
    d = tmp_path / "depot"
    d.mkdir()
    _git(d, "init", "-q")
    _ecrire(d, "existant.py", "x = 1\n")
    _git(d, "add", "-A")
    _git(d, "commit", "-q", "-m", "init")
    return str(d)


def _committer(wd, msg="livraison"):
    _git(wd, "add", "-A")
    _git(wd, "commit", "-q", "-m", msg)


def test_ajout_hors_contrat_refuse(ex, tmp_path):
    wd = _depot(tmp_path)
    avant = ex._etat_git(wd)
    _ecrire(wd, "tools/livrable.py", "def f():\n    return 1\n")
    _ecrire(wd, "WORKTREE_FINISH.json", '{"done": true}\n')
    _committer(wd)
    desc = 'Tache\n[LIVRABLE_CONTRAT] {"livrable": {"type": "commit", "chemins": ["tools/livrable.py"]}}'
    detail = '{"intent":"OK_DONE","pointer_ref":"tools/livrable.py"}'
    ok, effet, _r = ex._juger_livraison(True, detail, wd, avant, desc=desc)
    assert ok is False
    assert "[HORS_CONTRAT]" in effet
    assert "WORKTREE_FINISH.json" in effet


def test_ajout_contrat_et_nr_accepte(ex, tmp_path):
    wd = _depot(tmp_path)
    avant = ex._etat_git(wd)
    _ecrire(wd, "tools/livrable.py", "def f():\n    return 1\n")
    _ecrire(wd, "tests/nr/test_x_nr.py", "def test_ok():\n    assert True\n")
    _committer(wd)
    desc = 'Tache\n[LIVRABLE_CONTRAT] {"livrable": {"type": "commit", "chemins": ["tools/livrable.py"]}}'
    detail = '{"intent":"OK_DONE","pointer_ref":"tools/livrable.py; tests/nr/test_x_nr.py"}'
    ok, effet, _r = ex._juger_livraison(True, detail, wd, avant, desc=desc)
    assert ok is True
    assert "[HORS_CONTRAT]" not in effet


def test_sans_contrat_avertissement_sans_refus(ex, tmp_path):
    wd = _depot(tmp_path)
    avant = ex._etat_git(wd)
    _ecrire(wd, "tools/livrable.py", "def f():\n    return 1\n")
    _ecrire(wd, "WORKTREE_FINISH.json", '{"done": true}\n')
    _committer(wd)
    desc = "Tache sans contrat structure"
    detail = '{"intent":"OK_DONE","pointer_ref":"tools/livrable.py"}'
    ok, effet, _r = ex._juger_livraison(True, detail, wd, avant, desc=desc)
    assert ok is True
    assert "[HORS_CONTRAT]" not in effet
    assert "AVERTISSEMENT" in effet.upper()


def test_fichier_existant_modifie_hors_contrat_avertissement_seul(ex, tmp_path):
    wd = _depot(tmp_path)
    avant = ex._etat_git(wd)
    _ecrire(wd, "tools/livrable.py", "def f():\n    return 1\n")
    _ecrire(wd, "existant.py", "x = 2\n")
    _committer(wd)
    desc = 'Tache\n[LIVRABLE_CONTRAT] {"livrable": {"type": "commit", "chemins": ["tools/livrable.py"]}}'
    detail = '{"intent":"OK_DONE","pointer_ref":"tools/livrable.py"}'
    ok, effet, _r = ex._juger_livraison(True, detail, wd, avant, desc=desc)
    assert ok is True
    assert "[HORS_CONTRAT]" not in effet
    assert "AVERTISSEMENT" in effet.upper()
    assert "existant.py" in effet


def _depot_gitignore(tmp_path):
    wd = _depot(tmp_path)
    _ecrire(wd, "sandbox/.gitignore", "workspace/\n")
    _committer(wd, "gitignore")
    return wd


def test_gitignore_modifie_hors_contrat_refuse(ex, tmp_path):
    """27/11 : AGY (panel B) a ajoute une exception a sandbox/.gitignore pour suivre un candidat du take-home ;
    integree, la branche l'aurait PUBLIE au push. Une regle d'ignorance touchee hors contrat est un REFUS."""
    wd = _depot_gitignore(tmp_path)
    avant = ex._etat_git(wd)
    _ecrire(wd, "tools/livrable.py", "def f():\n    return 1\n")
    _ecrire(wd, "sandbox/.gitignore", "workspace/\n!workspace/defi/candidat.py\n")
    _committer(wd)
    desc = 'Tache\n[LIVRABLE_CONTRAT] {"livrable": {"type": "commit", "chemins": ["tools/livrable.py"]}}'
    detail = '{"intent":"OK_DONE","pointer_ref":"tools/livrable.py"}'
    ok, effet, _r = ex._juger_livraison(True, detail, wd, avant, desc=desc)
    assert ok is False
    assert "[HORS_CONTRAT]" in effet
    assert "sandbox/.gitignore" in effet


def test_gitignore_modifie_sans_contrat_refuse(ex, tmp_path):
    wd = _depot_gitignore(tmp_path)
    avant = ex._etat_git(wd)
    _ecrire(wd, "sandbox/.gitignore", "")
    _committer(wd)
    ok, effet, _r = ex._juger_livraison(True, '{"intent":"OK_DONE","pointer_ref":"sandbox/.gitignore"}', wd, avant,
                                        desc="Tache sans contrat structure")
    assert ok is False
    assert ".gitignore" in effet


def test_gitignore_nomme_au_contrat_accepte(ex, tmp_path):
    wd = _depot_gitignore(tmp_path)
    avant = ex._etat_git(wd)
    _ecrire(wd, "sandbox/.gitignore", "workspace/\nredteam/\n")
    _committer(wd)
    desc = 'Tache\n[LIVRABLE_CONTRAT] {"livrable": {"type": "commit", "chemins": ["sandbox/.gitignore"]}}'
    ok, effet, _r = ex._juger_livraison(True, '{"intent":"OK_DONE","pointer_ref":"sandbox/.gitignore"}', wd, avant,
                                        desc=desc)
    assert ok is True
    assert "[HORS_CONTRAT]" not in (effet or "")


def test_git_illisible_dit_sans_refus_invente(ex, tmp_path, monkeypatch):
    wd_invalide = tmp_path / "pas_un_depot"
    wd_invalide.mkdir()
    monkeypatch.setattr(ex, "_effet_observe", lambda w, a: "[effet observe] commits produits : 1 (aaa..bbb) ; fichiers non commites : 0")
    monkeypatch.setattr(ex, "_verdict_contrat", lambda c, d, w, e: None)
    monkeypatch.setattr(ex, "_artefact_declare_absent", lambda *a, **k: None)
    monkeypatch.setattr(ex, "_nr_apportes", lambda *a, **k: [])
    desc = 'Tache\n[LIVRABLE_CONTRAT] {"livrable": {"type": "commit", "chemins": ["tools/livrable.py"]}}'
    detail = '{"intent":"OK_DONE","pointer_ref":"tools/livrable.py"}'
    ok, effet, _r = ex._juger_livraison(True, detail, str(wd_invalide), ("a" * 40, 0), desc=desc)
    assert ok is True
    assert ex._MARQUE_ILLISIBLE in effet
    assert "[HORS_CONTRAT]" not in effet
