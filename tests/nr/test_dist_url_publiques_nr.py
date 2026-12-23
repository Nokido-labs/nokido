"""Tests de non-regression pour DIST-URL-001 (liste blanche d'URL publiques)."""
from __future__ import annotations

from pathlib import Path
import pytest

from tools.forge_dist_publish import (
    _GEN_URLS_PUBLIQUES_AUTORISEES,
    _generiser_chemins_owner,
    generiser_texte,
)

# 18/12 : AUCUN litteral du nom de compte owner ici. Ce test PART dans l'export public : la generalisation y
# reecrivait la moitie de ses chaines et l'export refusait la release (« generisation refusee, le sens changerait »,
# mesure job_2ec9e6e29c27). URL et nom sont DERIVES de la liste blanche elle-meme.
_URL = _GEN_URLS_PUBLIQUES_AUTORISEES[0]
_OWNER = _URL.rstrip("/").split("/")[-2]


def test_url_publique_declaree_intacte_et_sous_chemins():
    """Positif : l'URL publique declaree et ses sous-chemins survivent intacts."""
    assert _URL.startswith("https://codeberg.org/") and _OWNER and _OWNER != "user"
    src = (
        f"Miroir : {_URL}\n"
        f"Releases : {_URL}/releases/tag/v0.25.0\n"
    )
    out, n = generiser_texte(src)
    assert n == 0
    assert out == src


def test_nom_owner_hors_url_declaree_generalise():
    """Negatif : le nom owner hors URL declaree est generalise."""
    src = (
        f"Auteur : {_OWNER}\n"
        f"Autre forge : https://github.com/{_OWNER}/nokido\n"
        f"Miroir autorise : {_URL}\n"
    )
    out, n = generiser_texte(src)
    assert n == 2
    assert "Auteur : user" in out
    assert "https://github.com/user/nokido" in out
    assert _URL in out


def test_dist_owner_url_declaree_passe_et_url_non_declaree_echoue(tmp_path: Path):
    """Positif + negatif sur _generiser_chemins_owner (fail-closed hors liste)."""
    dist_ok = tmp_path / "dist_ok"
    dist_ok.mkdir()
    (dist_ok / "README.md").write_text(
        f"Voir {_URL}/releases et par {_OWNER}.\n",
        encoding="utf-8",
    )
    _generiser_chemins_owner(dist_ok)
    readme = (dist_ok / "README.md").read_text(encoding="utf-8")
    assert f"{_URL}/releases" in readme
    assert "par user." in readme

    # Fichier epingle (vendor.lock) contenant une URL NON declaree -> echec nomme
    dist_ko = tmp_path / "dist_ko"
    dist_ko.mkdir()
    contenu_ext = f"https://codeberg.org/{_OWNER}/autre-depot\n"
    (dist_ko / "ext.txt").write_text(contenu_ext, encoding="utf-8", newline="\n")
    # vendor.lock au format reel ({"vendored": {chemin: sha256}}) : un lock mal forme ferait echouer l'export
    # pour une AUTRE raison (lock illisible) et ce test ne prouverait plus rien sur les URL.
    import hashlib
    import json
    (dist_ko / "vendor.lock").write_text(json.dumps(
        {"vendored": [{"path": "ext.txt", "sha256": hashlib.sha256(contenu_ext.encode("utf-8")).hexdigest()}]}),
        encoding="utf-8")
    with pytest.raises(RuntimeError, match="donnee owner|chemins owner residuels"):
        _generiser_chemins_owner(dist_ko)
