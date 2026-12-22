"""NR SBOM-INV-001 : chaque Release joint un inventaire SPDX de la wheel ET de la sdist.

Mesure du 17/12 : la release v0.23.1 etait publiee sans aucun SBOM. Deux moities :
  - l'organe (`tools/forge_release_assets.py`) inventorie REELLEMENT les octets des artefacts, et refuse
    un inventaire absent, incomplet ou qui decrit d'autres octets ;
  - `release.yml` l'appelle dans `create-release`, AVANT les empreintes et avant la creation de la Release.
"""
from __future__ import annotations

import hashlib
import io
import json
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_release_assets as fra  # noqa: E402

VERSION = "9.8.7"
META = (
    "Metadata-Version: 2.4\nName: nokido-agent\nVersion: 9.8.7\n"
    "Requires-Dist: httpx>=0.27\n"
    'Requires-Dist: uvicorn[standard]>=0.31; python_version >= "3.10"\n'
    "Requires-Dist: torch>=2; extra == 'ml'\n"
    "\nRequires-Dist: leurre-dans-la-description\n"
)
MODULE = b"x = 1\n"


def _dist(dossier: Path, *, sdist: bool = True, version: str = VERSION) -> Path:
    dossier.mkdir(parents=True, exist_ok=True)
    meta = META.replace(VERSION, version).encode()
    with zipfile.ZipFile(dossier / f"nokido_agent-{version}-py3-none-any.whl", "w") as z:
        z.writestr("nokido/__init__.py", MODULE)
        z.writestr(f"nokido_agent-{version}.dist-info/METADATA", meta)
    if sdist:
        base = f"nokido_agent-{version}"
        with tarfile.open(dossier / f"{base}.tar.gz", "w:gz") as t:
            for nom, octets in (("PKG-INFO", meta), ("src/nokido/__init__.py", MODULE)):
                info = tarfile.TarInfo(f"{base}/{nom}")
                info.size = len(octets)
                t.addfile(info, io.BytesIO(octets))
    return dossier


def _paquet(doc: dict, nom: str) -> dict:
    return next(p for p in doc["packages"] if p["name"] == nom)


def test_inventaire_couvre_wheel_et_sdist(tmp_path):
    d = _dist(tmp_path / "dist")
    chemin = fra.generer_sbom_release(d, VERSION)
    assert chemin == d / f"nokido-{VERSION}.spdx.json"
    doc = json.loads(chemin.read_text(encoding="utf-8"))
    assert doc["spdxVersion"] == "SPDX-2.3"
    assert doc["dataLicense"] == "CC0-1.0"
    for artefact in (*d.glob("*.whl"), *d.glob("*.tar.gz")):
        p = next(p for p in doc["packages"] if p.get("packageFileName") == artefact.name)
        attendu = hashlib.sha256(artefact.read_bytes()).hexdigest()
        assert {"algorithm": "SHA256", "checksumValue": attendu} in p["checksums"]
        contenus = [r for r in doc["relationships"]
                    if r["spdxElementId"] == p["SPDXID"] and r["relationshipType"] == "CONTAINS"]
        assert len(contenus) == 2
    empreintes = {c["checksumValue"] for f in doc["files"] for c in f["checksums"]}
    assert hashlib.sha256(MODULE).hexdigest() in empreintes
    assert hashlib.sha1(MODULE, usedforsecurity=False).hexdigest() in empreintes


def test_dependances_declarees_sans_version_inventee(tmp_path):
    d = _dist(tmp_path / "dist")
    doc = json.loads(fra.generer_sbom_release(d, VERSION).read_text(encoding="utf-8"))
    noms = {p["name"] for p in doc["packages"]}
    assert {"httpx", "uvicorn", "torch"} <= noms
    assert not any("leurre" in n for n in noms), "la description n'est pas une metadonnee"
    # Une contrainte n'est pas une version resolue : elle est dite, jamais transformee en version.
    assert "versionInfo" not in _paquet(doc, "httpx")
    assert ">=0.27" in _paquet(doc, "httpx")["comment"]
    types = {(r["spdxElementId"], r["relationshipType"]) for r in doc["relationships"]}
    assert (_paquet(doc, "torch")["SPDXID"], "OPTIONAL_DEPENDENCY_OF") in types
    assert (_paquet(doc, "httpx")["SPDXID"], "DEPENDENCY_OF") in types


def test_identifiants_uniques_et_references_resolues(tmp_path):
    d = _dist(tmp_path / "dist")
    doc = json.loads(fra.generer_sbom_release(d, VERSION).read_text(encoding="utf-8"))
    ids = [e["SPDXID"] for e in (*doc["packages"], *doc["files"])]
    assert len(ids) == len(set(ids))
    connus = {*ids, "SPDXRef-DOCUMENT"}
    for r in doc["relationships"]:
        assert {r["spdxElementId"], r["relatedSpdxElement"]} <= connus


def test_reproductible_sous_source_date_epoch(tmp_path, monkeypatch):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1700000000")
    d = _dist(tmp_path / "dist")
    premier = fra.generer_sbom_release(d, VERSION).read_bytes()
    assert fra.generer_sbom_release(d, VERSION).read_bytes() == premier


def test_refuse_sdist_absente(tmp_path):
    with pytest.raises(ValueError, match="sdist"):
        fra.generer_sbom_release(_dist(tmp_path / "dist", sdist=False), VERSION)


def test_refuse_version_differente(tmp_path):
    with pytest.raises(ValueError, match="version"):
        fra.generer_sbom_release(_dist(tmp_path / "dist", version="1.0.0"), VERSION)


def test_verification_refuse_un_inventaire_d_autres_octets(tmp_path):
    d = _dist(tmp_path / "dist")
    chemin = fra.generer_sbom_release(d, VERSION)
    assert fra.verifier_sbom_release(chemin, d) == []
    with zipfile.ZipFile(next(d.glob("*.whl")), "a") as z:
        z.writestr("nokido/ajout.py", b"y = 2\n")
    assert fra.verifier_sbom_release(chemin, d)


def test_verification_refuse_un_fichier_retire_de_l_inventaire(tmp_path):
    d = _dist(tmp_path / "dist")
    chemin = fra.generer_sbom_release(d, VERSION)
    doc = json.loads(chemin.read_text(encoding="utf-8"))
    doc["files"].pop()
    chemin.write_text(json.dumps(doc), encoding="utf-8")
    assert fra.verifier_sbom_release(chemin, d)


def test_cli_genere_et_refuse(tmp_path):
    organe = str(ROOT / "tools" / "forge_release_assets.py")
    bon, mauvais = _dist(tmp_path / "bon"), _dist(tmp_path / "mauvais", sdist=False)
    base = [sys.executable, organe, "--sbom-release", "--version", VERSION, "--out"]
    r = subprocess.run([*base, str(bon)], capture_output=True, text=True, errors="replace", timeout=120)
    assert r.returncode == 0, r.stderr
    assert (bon / f"nokido-{VERSION}.spdx.json").is_file()
    r = subprocess.run([*base, str(mauvais)], capture_output=True, text=True, errors="replace", timeout=120)
    assert r.returncode == 1
    assert not list(mauvais.glob("*.spdx.json"))


def test_release_yml_joint_le_sbom_avant_les_empreintes():
    yaml = pytest.importorskip("yaml")
    doc = yaml.safe_load((ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8"))
    etapes = [str(e.get("run", "")) for e in doc["jobs"]["create-release"]["steps"]]

    def rang(motif: str) -> int:
        trouves = [i for i, run in enumerate(etapes) if motif in run]
        assert trouves, f"aucune etape de create-release ne contient {motif!r}"
        return trouves[0]

    sbom = rang("--sbom-release")
    assert "--out dist" in etapes[sbom]
    assert "|| true" not in etapes[sbom]
    assert sbom < rang("SHA256SUMS.txt") < rang("gh release create")
    assert "dist/*" in etapes[rang("gh release create")]
