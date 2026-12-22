"""NR — l'exclusion de modules prives retire aussi les tests qui les importent.

Verifie que la construction de la distribution (`forge_dist_publish`) s'appuie
sur le juge unique (`forge_git_egress._path_blocked`) pour retirer tout
`tests/**/*.py` dont un import AST (`Import`, `ImportFrom` sur module ou
`from nokido_agent.app import X`) vise un module exclu, et journalise le test
retire avec le module manquant.

Hermetique : arbre factice dans `tmp_path`, aucun reseau, aucun git, aucune DB.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "tools"), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_dist_publish as D  # noqa: E402
import forge_git_egress as EG  # noqa: E402


def _arbre_factice(tmp_path: Path) -> Path:
    d = tmp_path / "dist"
    fichiers = {
        "app/module_prive_demo.py": "SECRET_VAL = 42\n",
        "app/module_public_demo.py": "PUBLIC_VAL = 1\n",
        "tools/outil_prive_demo.py": "TOOL_VAL = 99\n",
        "tests/nr/test_forme_import_nr.py": "import nokido_agent.app.module_prive_demo as m\n",
        "tests/nr/test_forme_from_module_nr.py": "from nokido_agent.app.module_prive_demo import secret_fn\n",
        "tests/nr/test_forme_from_pkg_nr.py": "from nokido_agent.app import module_prive_demo\n",
        "tests/nr/test_dans_fonction_nr.py": "def test_lazy():\n    from tools import outil_prive_demo\n",
        "tests/nr/aide_privee.py": "from nokido_agent.app import module_prive_demo\n",
        "tests/nr/test_sain_nr.py": (
            "from nokido_agent.app import module_public_demo\n"
            "import secrets\n"
            "import pytest\n"
        ),
        "tests/nr/test_optionnel_nr.py": (
            "try:\n"
            "    from nokido_agent.app import module_prive_demo\n"
            "except ImportError:\n"
            "    module_prive_demo = None\n"
        ),
    }
    for rel, contenu in fichiers.items():
        p = d / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(contenu, encoding="utf-8")
    return d


def _manifeste_factice(blocked_paths: list[str]) -> dict:
    return {
        "profiles": {
            "public": {
                "blocked_paths": blocked_paths,
                "ip_clearance": {},
                "max_file_bytes": 5_000_000,
            }
        }
    }


def test_exclut_tests_des_3_formes_garde_sain_et_journalise(tmp_path, monkeypatch, capsys, caplog):
    d = _arbre_factice(tmp_path)
    monkeypatch.setattr(
        EG,
        "load_manifest",
        lambda: _manifeste_factice(["app/module_prive_*.py", "tools/outil_prive_*.py", "**/secrets/**"]),
    )

    with caplog.at_level(logging.INFO):
        D._appliquer_politique_publique(d)

    assert not (d / "app/module_prive_demo.py").exists()
    assert not (d / "tools/outil_prive_demo.py").exists()
    assert (d / "app/module_public_demo.py").exists()

    for rel in (
        "tests/nr/test_forme_import_nr.py",
        "tests/nr/test_forme_from_module_nr.py",
        "tests/nr/test_forme_from_pkg_nr.py",
        "tests/nr/test_dans_fonction_nr.py",
        "tests/nr/aide_privee.py",
    ):
        assert not (d / rel).exists(), f"{rel} aurait du etre exclu"

    assert (d / "tests/nr/test_sain_nr.py").exists()
    assert (d / "tests/nr/test_optionnel_nr.py").exists()

    out = capsys.readouterr().out
    for texte_attendu in (
        "test_forme_import_nr.py",
        "test_forme_from_module_nr.py",
        "test_forme_from_pkg_nr.py",
        "test_dans_fonction_nr.py",
        "aide_privee.py",
        "module_prive_demo",
        "outil_prive_demo",
    ):
        assert texte_attendu in caplog.text, f"Absent du logger : {texte_attendu}"
        assert texte_attendu in out, f"Absent de stdout : {texte_attendu}"


def test_un_seul_juge_suit_la_politique_sans_seconde_liste(tmp_path, monkeypatch):
    def _creer(sous_dossier: str) -> Path:
        d = tmp_path / sous_dossier
        (d / "app").mkdir(parents=True)
        (d / "app/candidat_dynamique.py").write_text("OK = True\n", encoding="utf-8")
        (d / "tests/nr").mkdir(parents=True)
        (d / "tests/nr/test_candidat_nr.py").write_text(
            "from nokido_agent.app import candidat_dynamique\n", encoding="utf-8"
        )
        return d

    d1 = _creer("non_bloque")
    monkeypatch.setattr(EG, "load_manifest", lambda: _manifeste_factice([]))
    D._appliquer_politique_publique(d1)
    assert (d1 / "app/candidat_dynamique.py").exists()
    assert (d1 / "tests/nr/test_candidat_nr.py").exists()

    d2 = _creer("bloque")
    monkeypatch.setattr(EG, "load_manifest", lambda: _manifeste_factice(["app/candidat_dynamique.py"]))
    D._appliquer_politique_publique(d2)
    assert not (d2 / "app/candidat_dynamique.py").exists()
    assert not (d2 / "tests/nr/test_candidat_nr.py").exists()


def test_retirer_tests_orphelins_juge_les_3_formes_directement(tmp_path, monkeypatch, caplog):
    d = _arbre_factice(tmp_path)
    (d / "app/module_prive_demo.py").unlink()
    (d / "tools/outil_prive_demo.py").unlink()
    monkeypatch.setattr(
        EG,
        "load_manifest",
        lambda: _manifeste_factice(["app/module_prive_*.py", "tools/outil_prive_*.py", "**/secrets/**"]),
    )

    with caplog.at_level(logging.INFO):
        retires = D._retirer_tests_orphelins(d)

    assert sorted(retires) == [
        "tests/nr/aide_privee.py",
        "tests/nr/test_dans_fonction_nr.py",
        "tests/nr/test_forme_from_module_nr.py",
        "tests/nr/test_forme_from_pkg_nr.py",
        "tests/nr/test_forme_import_nr.py",
    ]
    assert (d / "tests/nr/test_sain_nr.py").exists()
    assert (d / "tests/nr/test_optionnel_nr.py").exists()
    assert "module_prive_demo" in caplog.text
    assert "outil_prive_demo" in caplog.text
    assert "test_forme_from_pkg_nr.py" in caplog.text
