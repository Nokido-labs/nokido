"""NR: les bundles vendored epingles par vendor.lock ne sont jamais reecrits."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest


def _charger_forge_dist_publish():
    racine = Path(__file__).resolve().parents[2]
    chemin = racine / "tools" / "forge_dist_publish.py"
    spec = importlib.util.spec_from_file_location("forge_dist_publish_nr", chemin)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_vendored_epingle_exporte_octet_pour_octet(tmp_path: Path) -> None:
    """Positif : un bundle epingle contenant localhost est exporte octet pour octet."""
    fdp = _charger_forge_dist_publish()
    dist = tmp_path / "dist"
    bundle = dist / "app" / "web_hub" / "static" / "dummy.min.js"
    bundle.parent.mkdir(parents=True, exist_ok=True)
    contenu = b'var v="localhost";\n'
    bundle.write_bytes(contenu)
    sha = hashlib.sha256(contenu).hexdigest()

    (dist / "vendor.lock").write_text(
        json.dumps({"vendored": [{"path": "app/web_hub/static/dummy.min.js", "sha256": sha}]}),
        encoding="utf-8",
    )

    fdp._generiser_chemins_owner(dist)
    assert bundle.read_bytes() == contenu


def test_fichier_non_epingle_ip_remplacee(tmp_path: Path) -> None:
    """Negatif : un fichier non epingle voit son IP privee remplacee par localhost."""
    fdp = _charger_forge_dist_publish()
    dist = tmp_path / "dist"
    cible = dist / "app" / "config.py"
    cible.parent.mkdir(parents=True, exist_ok=True)
    cible.write_text('HOST = "localhost"\n', encoding="utf-8")

    (dist / "vendor.lock").write_text(
        json.dumps({"vendored": [{"path": "app/web_hub/static/dummy.min.js", "sha256": "0" * 64}]}),
        encoding="utf-8",
    )

    fdp._generiser_chemins_owner(dist)
    assert cible.read_text(encoding="utf-8") == 'HOST = "localhost"\n'


def test_controler_lot_final_refuse_sha256_different(tmp_path: Path) -> None:
    """Negatif : _controler_lot_final echoue si un fichier epingle a un sha256 different."""
    fdp = _charger_forge_dist_publish()
    lot = tmp_path / "lot"
    bundle = lot / "app" / "web_hub" / "static" / "dummy.min.js"
    bundle.parent.mkdir(parents=True, exist_ok=True)
    bundle.write_bytes(b"modified")

    racine = tmp_path / "repo"
    racine.mkdir(parents=True, exist_ok=True)
    (racine / "vendor.lock").write_text(
        json.dumps({"vendored": [{"path": "app/web_hub/static/dummy.min.js", "sha256": "a" * 64}]}),
        encoding="utf-8",
    )

    with pytest.raises(SystemExit) as exc_info:
        fdp._controler_lot_final(lot, racine=racine)
    assert "app/web_hub/static/dummy.min.js" in str(exc_info.value)


def test_vendored_epingle_avec_chemin_owner_echoue(tmp_path: Path) -> None:
    """Negatif : un bundle epingle contenant un chemin owner ou user leve RuntimeError."""
    fdp = _charger_forge_dist_publish()
    dist = tmp_path / "dist"
    bundle = dist / "app" / "web_hub" / "static" / "dummy.min.js"
    bundle.parent.mkdir(parents=True, exist_ok=True)
    contenu = b'var p="%USERPROFILE%\\\\Nokido";\n'
    bundle.write_bytes(contenu)
    sha = hashlib.sha256(contenu).hexdigest()

    (dist / "vendor.lock").write_text(
        json.dumps({"vendored": [{"path": "app/web_hub/static/dummy.min.js", "sha256": sha}]}),
        encoding="utf-8",
    )

    with pytest.raises(RuntimeError):
        fdp._generiser_chemins_owner(dist)


def test_charger_vendored_lock_corrompu_echoue(tmp_path: Path) -> None:
    """Negatif : vendor.lock JSON invalide ou entree sans sha256 leve RuntimeError."""
    fdp = _charger_forge_dist_publish()
    (tmp_path / "vendor.lock").write_text("{corrompu", encoding="utf-8")
    with pytest.raises(RuntimeError):
        fdp._charger_vendored_lock(tmp_path)

    (tmp_path / "vendor.lock").write_text(
        json.dumps({"vendored": [{"path": "a.js"}]}),
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError):
        fdp._charger_vendored_lock(tmp_path)


def test_controler_lot_final_archives_tar_et_zip(tmp_path: Path) -> None:
    """Negatif : _controler_lot_final verifie aussi les archives .tar.gz et .zip."""
    import io
    import tarfile
    import zipfile

    fdp = _charger_forge_dist_publish()
    racine = tmp_path / "repo"
    racine.mkdir(parents=True, exist_ok=True)
    (racine / "vendor.lock").write_text(
        json.dumps({"vendored": [{"path": "app/web_hub/static/dummy.min.js", "sha256": "a" * 64}]}),
        encoding="utf-8",
    )

    lot_tar = tmp_path / "lot_tar"
    lot_tar.mkdir()
    tar_path = lot_tar / "nokido-0.23.0.tar.gz"
    with tarfile.open(tar_path, "w:gz") as t:
        data = b"modified"
        info = tarfile.TarInfo("nokido-0.23.0/app/web_hub/static/dummy.min.js")
        info.size = len(data)
        t.addfile(info, io.BytesIO(data))

    with pytest.raises(SystemExit) as exc_tar:
        fdp._controler_lot_final(lot_tar, racine=racine)
    assert "dummy.min.js" in str(exc_tar.value)

    lot_zip = tmp_path / "lot_zip"
    lot_zip.mkdir()
    zip_path = lot_zip / "nokido-0.23.0.zip"
    with zipfile.ZipFile(zip_path, "w") as z:
        z.writestr("nokido-0.23.0/app/web_hub/static/dummy.min.js", b"modified")

    with pytest.raises(SystemExit) as exc_zip:
        fdp._controler_lot_final(lot_zip, racine=racine)
    assert "dummy.min.js" in str(exc_zip.value)
