# -*- coding: utf-8 -*-
"""NR : rendre_prd lit roadmap_arbre.json via le blob commite (pas l'arbre de travail)."""
# pylint: disable=missing-function-docstring,protected-access
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import forge_spec_extractor as S  # noqa: E402


def test_spec_prd_lit_roadmap_commitee_nr(tmp_path: Path):
    # 1. Depot git factice
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    subprocess.run(["git", "init"], cwd=repo_root, check=True)
    subprocess.run(["git", "config", "user.email", "t@t.com"], cwd=repo_root, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=repo_root, check=True)

    # 2. Creer et committer un roadmap_arbre.json avec un item OUVERT
    docs_dir = repo_root / "docs"
    docs_dir.mkdir()
    roadmap_file = docs_dir / "roadmap_arbre.json"

    initial_content = {
        "items": [
            {"cle": "item1", "etat": "OUVERT", "priorite": "P0"}
        ]
    }
    roadmap_file.write_text(json.dumps(initial_content))
    subprocess.run(["git", "add", "."], cwd=repo_root, check=True)
    subprocess.run(["git", "commit", "-m", "Initial commit of roadmap"], cwd=repo_root, check=True)

    initial_sha = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=repo_root, text=True, encoding="utf-8", errors="replace").strip()

    # 3. Modifier le fichier SANS committer (PARTIEL)
    modified_content = {
        "items": [
            {"cle": "item1", "etat": "PARTIEL", "priorite": "P0"}
        ]
    }
    roadmap_file.write_text(json.dumps(modified_content))

    # 4. rendre_prd doit lire la version commitee (OUVERT), jamais la version travail (PARTIEL)
    result = S.rendre_prd(repo_root, initial_sha)

    assert "OUVERT" in result
    assert "PARTIEL" not in result
