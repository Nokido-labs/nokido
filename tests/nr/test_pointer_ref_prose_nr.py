"""NR (18/11) : un pointer_ref en PROSE contenant un chemin se juge chemin par chemin.

Faux echec mesure : tache job_3b591873, 2 commits reels classes « failed » --
« fichier declare absent : embed_etat implemente dans app/forge_embed_router.py » : la phrase entiere
etait prise pour un nom de fichier. Un morceau avec des espaces n'est pas un chemin : on en extrait
les jetons qui en sont (contiennent '/' ou '\\' , ou finissent par une extension) et on juge chacun ;
aucun jeton chemin -> None (pointeur d'un autre type, jamais « absent »).
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_task_executor as te  # noqa: E402


def test_prose_chemin_existant_passe(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "x.py").write_text("", encoding="utf-8")
    assert te._ref_declare_absent("embed_etat implemente dans app/x.py", str(tmp_path)) is None


def test_prose_chemin_absent_signale(tmp_path):
    assert te._ref_declare_absent("embed_etat implemente dans app/x.py", str(tmp_path)) == "fichier declare absent : app/x.py"


def test_prose_sans_chemin_passe(tmp_path):
    assert te._ref_declare_absent("travail fait", str(tmp_path)) is None


def test_prose_via_artefact_absent(tmp_path):
    assert "fichier declare absent : app/x.py" in (
        te._artefact_declare_absent('{"intent":"OK_DONE","pointer_ref":"embed_etat implemente dans app/x.py"}', str(tmp_path)) or ""
    )


def test_prose_via_artefact_existant(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "x.py").write_text("", encoding="utf-8")
    assert te._artefact_declare_absent('{"intent":"OK_DONE","pointer_ref":"embed_etat implemente dans app/x.py"}', str(tmp_path)) is None