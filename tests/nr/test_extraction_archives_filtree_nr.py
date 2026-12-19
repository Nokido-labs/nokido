# -*- coding: utf-8 -*-
"""NR cliquet (famille tarslip) : toute extraction tar dans app/ et tools/ passe `filter=...`.

Premiere analyse CodeQL publique (19/12, run 50446076284) : 2 alertes py/tarslip (forge_docset_sync,
forge_dist_install_probe) ; recensement de la famille : + shutil.unpack_archive dans launch_public_mirror.
Sans filtre, un membre `../x`, absolu ou lien sortant ecrit hors du dossier cible (Python < 3.14 par defaut).
Les zipfile.extract/extractall ne sont pas vises : zipfile neutralise deja `..` et les chemins absolus.
"""
from __future__ import annotations

import ast
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _extractions_sans_filtre(source: str) -> list[int]:
    lignes = []
    for n in ast.walk(ast.parse(source)):
        if not isinstance(n, ast.Call) or not isinstance(n.func, ast.Attribute):
            continue
        nom = n.func.attr
        est_tar = nom == "extractall" and not (isinstance(n.func.value, ast.Call)
                                               and "ZipFile" in ast.unparse(n.func.value.func))
        est_unpack = nom == "unpack_archive"
        if (est_tar or est_unpack) and not any(k.arg == "filter" for k in n.keywords):
            lignes.append(n.lineno)
    return lignes


def test_detecteur_voit_le_trou_et_le_correctif():
    assert _extractions_sans_filtre("t.extractall(d)\nshutil.unpack_archive(a, b)\n") == [1, 2]
    assert _extractions_sans_filtre("t.extractall(d, filter='data')\nzipfile.ZipFile(a).extractall(b)\n") == []


def test_aucune_extraction_tar_sans_filtre_dans_app_et_tools():
    fautes = []
    for base in ("app", "tools"):
        for p in (ROOT / base).rglob("*.py"):
            try:
                src = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if "extractall" not in src and "unpack_archive" not in src:
                continue
            try:
                lignes = _extractions_sans_filtre(src)
            except SyntaxError:
                continue
            fautes += ["%s:%d" % (p.relative_to(ROOT).as_posix(), l) for l in lignes]
    assert fautes == [], "extraction d'archive sans filter= : %s" % fautes


def test_filtre_data_refuse_un_membre_qui_sort(tmp_path):
    arch = tmp_path / "a.tar"
    with tarfile.open(arch, "w") as t:
        info = tarfile.TarInfo("../evade.txt")
        info.size = 0
        t.addfile(info)
    cible = tmp_path / "cible"
    cible.mkdir()
    with tarfile.open(arch) as t, pytest.raises(tarfile.FilterError):
        t.extractall(cible, filter="data")
    assert not (tmp_path / "evade.txt").exists()
