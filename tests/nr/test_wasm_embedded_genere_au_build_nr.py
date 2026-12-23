# -*- coding: utf-8 -*-
"""NR OSPS-QA-05.01 (17/12) : le composant Spin embarque n'est plus versionne.

`components/spin.toml` declare une commande de build qui regenere
`health_embedded.wasm` depuis le WAT. On execute la commande EXACTE du manifeste,
depuis une copie du depot reduite (meme arborescence relative), comme `spin build`
le fait depuis le dossier du manifeste. Le CLI spin n'est pas requis : la preuve
porte sur la chaine de generation, pas sur Spin lui-meme.
"""
from __future__ import annotations

import hashlib
import shlex
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
# Empreinte du binaire versionne jusqu'au 17/12 (job_ce752807827c), reproduit bit a bit.
SHA_ATTENDU = "ec875c8575740905aa371569fcd26d9937775bf244a232cafd731dbbdbe11192"

# Pas d'importorskip : sans wasmtime la chaine de build est cassee, ce n'est pas un saut.
import wasmtime  # noqa: E402,F401


def _manifeste() -> dict:
    return tomllib.loads((ROOT / "components" / "spin.toml").read_text(encoding="utf-8"))


def _arbre_reduit(tmp_path: Path) -> Path:
    comp = tmp_path / "components"
    comp.mkdir()
    shutil.copy(ROOT / "components" / "spin.toml", comp / "spin.toml")
    gen = tmp_path / "sandbox" / "spin_pilot"
    gen.mkdir(parents=True)
    shutil.copy(ROOT / "sandbox" / "spin_pilot" / "compile_embedded_wat.py", gen / "compile_embedded_wat.py")
    return comp


def _commande(comp: Path) -> list[str]:
    cmd = shlex.split(_manifeste()["component"]["health-embedded"]["build"]["command"])
    assert cmd[0] == "python"
    return [sys.executable, *cmd[1:]]


def test_build_regenere_le_wasm_consomme_bit_a_bit(tmp_path):
    comp = _arbre_reduit(tmp_path)
    source = _manifeste()["component"]["health-embedded"]["source"]
    assert not (comp / source).exists()

    p = subprocess.run(_commande(comp), cwd=comp, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=120)

    assert p.returncode == 0, p.stderr
    sortie = comp / source
    assert sortie.is_file(), "la commande de build doit ecrire le fichier que lit `source`"
    assert hashlib.sha256(sortie.read_bytes()).hexdigest() == SHA_ATTENDU


def test_echec_de_generation_rend_un_code_non_nul_sans_sortie(tmp_path):
    comp = _arbre_reduit(tmp_path)
    source = _manifeste()["component"]["health-embedded"]["source"]
    (comp / source).mkdir()  # la sortie est un dossier : ecriture impossible

    p = subprocess.run(_commande(comp), cwd=comp, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=120)

    assert p.returncode != 0
    assert not (comp / source).is_file()


def test_le_binaire_n_est_plus_versionne():
    p = subprocess.run(["git", "-c", "safe.directory=*", "ls-files", "--", "components/health_embedded.wasm",
                        "sandbox/spin_pilot/health_embedded.wasm", "sandbox/spin_pilot/health_poc.wasm",
                        "sandbox/demo.wasm", "sandbox/demo.js"], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if p.returncode != 0:
        pytest.skip("git indisponible : " + p.stderr[:80])
    assert p.stdout.strip() == ""
