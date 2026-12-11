# -*- coding: utf-8 -*-
"""NR -- forge_lean_verify.verifier construit dans une copie temporaire HORS du projet partage.

Defaut mesure (job_89986129b3e4) : `lake build` lance dans `formel/` echoue sous un compte autre que owner
quand `formel/.lake/build` appartient a owner. Le juge doit etre hermetique : copie temporaire sans
`.lake/build`, `.lake/packages` copie si present, `projet/.lake` intact, et nettoyage apres le build.
"""
from __future__ import annotations

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_lean_verify as lv  # noqa: E402

SORTIE_OK = (
    "info: Formel.lean:13:0: 'Formel.T1' depends on axioms: [propext]\n"
    "Build completed successfully (1 jobs).\n"
)


def _projet_avec_lake(tmp_path: Path, avec_packages: bool = False) -> Path:
    projet = tmp_path / "formel"
    (projet / "Formel").mkdir(parents=True)
    (projet / "lakefile.toml").write_text('name = "formel"\n', encoding="utf-8")
    (projet / "Formel" / "A.lean").write_text("theorem t : True := trivial\n", encoding="utf-8")
    build_lib = projet / ".lake" / "build" / "lib"
    build_lib.mkdir(parents=True)
    (build_lib / "Formel.olean").write_text("artefact_owner_intouchable", encoding="utf-8")
    if avec_packages:
        pkg = projet / ".lake" / "packages" / "dep"
        pkg.mkdir(parents=True)
        (pkg / "Lib.lean").write_text("-- dependance lecture seule\n", encoding="utf-8")
    return projet


def test_verifier_construit_dans_copie_hors_projet_sans_lake_build(tmp_path):
    projet = _projet_avec_lake(tmp_path)
    vu = {}

    def faux_lancer(cmd, cwd):
        cwd_path = Path(cwd).resolve()
        vu["cmd"] = list(cmd)
        vu["cwd"] = cwd_path
        assert cwd_path != projet.resolve()
        assert projet.resolve() not in cwd_path.parents
        assert (cwd_path / "lakefile.toml").is_file()
        assert (cwd_path / "Formel" / "A.lean").is_file()
        assert not (cwd_path / ".lake" / "build").exists()
        # Simule l'ecriture du build dans la copie isolee.
        (cwd_path / ".lake" / "build").mkdir(parents=True)
        (cwd_path / ".lake" / "build" / "Formel.olean").write_text("build_isole", encoding="utf-8")
        return 0, SORTIE_OK

    verdict = lv.verifier(projet, lancer=faux_lancer, lake="faux_lake")
    assert verdict["etat"] == "PROUVE", verdict
    assert vu["cmd"] == ["faux_lake", "build"]
    assert (projet / ".lake" / "build" / "lib" / "Formel.olean").read_text(
        encoding="utf-8"
    ) == "artefact_owner_intouchable"
    assert not vu["cwd"].exists()


def test_verifier_copie_lake_packages_mais_jamais_lake_build(tmp_path):
    projet = _projet_avec_lake(tmp_path, avec_packages=True)
    vu = {}

    def faux_lancer(cmd, cwd):
        cwd_path = Path(cwd).resolve()
        vu["cwd"] = cwd_path
        assert cwd_path != projet.resolve()
        assert projet.resolve() not in cwd_path.parents
        assert (cwd_path / ".lake" / "packages" / "dep" / "Lib.lean").read_text(
            encoding="utf-8"
        ) == "-- dependance lecture seule\n"
        assert not (cwd_path / ".lake" / "build").exists()
        return 0, SORTIE_OK

    verdict = lv.verifier(projet, lancer=faux_lancer)
    assert verdict["etat"] == "PROUVE", verdict
    assert (projet / ".lake" / "build" / "lib" / "Formel.olean").read_text(
        encoding="utf-8"
    ) == "artefact_owner_intouchable"
    assert (projet / ".lake" / "packages" / "dep" / "Lib.lean").is_file()
    assert not vu["cwd"].exists()


def test_verifier_nettoie_copie_meme_si_build_echoue(tmp_path):
    projet = _projet_avec_lake(tmp_path)
    vu = {}

    def faux_lancer_echec(cmd, cwd):
        vu["cwd"] = Path(cwd).resolve()
        assert vu["cwd"] != projet.resolve()
        return 1, "error: build failed"

    verdict = lv.verifier(projet, lancer=faux_lancer_echec)
    assert verdict["etat"] == "REFUSE" and "lake build rc 1" in verdict["raison"]
    assert (projet / ".lake" / "build" / "lib" / "Formel.olean").is_file()
    assert not vu["cwd"].exists()
