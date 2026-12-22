"""NR 19/12 (OSPS-QA-05.02, famille « actions sensibles ») : aucun np.load n'ouvre le pickle.

Mesure du 19/12 (job_8c92ef4221b6) : les deux .npz SUIVIS (config/pca_64.npz, tools/forge_embed_bridge.npz) ne
portent que des tableaux numeriques et une chaine <U10 -- ce sont des DONNEES, pas des artefacts executables -- mais
trois lecteurs les chargeaient avec allow_pickle=True : un .npz altere aurait execute du code au chargement.
"""
import ast
import sys
from pathlib import Path

import numpy as np

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "tools"))

SUIVIS = ("config/pca_64.npz", "tools/forge_embed_bridge.npz")


import pytest  # noqa: E402

# Lent par nature : depasser les 30 s de la CI tue le bloc entier (22/12, job_565e3d862ae7).
pytestmark = pytest.mark.timeout(120)


def _sites_pickle(racine: Path) -> list:
    sites = []
    for dossier in ("app", "tools"):
        for f in (racine / dossier).rglob("*.py"):
            try:
                arbre = ast.parse(f.read_text(encoding="utf-8", errors="replace"))
            except SyntaxError:
                continue
            for n in ast.walk(arbre):
                if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "load"
                        and any(k.arg == "allow_pickle" and not (isinstance(k.value, ast.Constant)
                                                                 and k.value.value is False) for k in n.keywords)):
                    sites.append("%s:%d" % (f.relative_to(racine).as_posix(), n.lineno))
    return sites


def test_aucun_load_n_ouvre_le_pickle():
    assert _sites_pickle(RACINE) == []


def test_temoin_negatif_le_scanner_voit_allow_pickle_true(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "tools").mkdir()
    (tmp_path / "app" / "x.py").write_text("import numpy as np\nd = np.load('a.npz', allow_pickle=True)\n",
                                           encoding="utf-8")
    assert _sites_pickle(tmp_path) == ["app/x.py:2"]


def test_binaires_suivis_sont_des_donnees_sans_pickle():
    for rel in SUIVIS:
        with np.load(RACINE / rel, allow_pickle=False) as z:
            assert z.files, rel
            assert all(z[k].dtype != object for k in z.files), rel


def test_lecteur_pca_charge_le_suivi_et_refuse_un_tableau_objet(tmp_path):
    import forge_soif_pertinence as fsp

    pca = fsp.charger_pca_cache(RACINE / "config/pca_64.npz")
    assert pca is not None and pca["components"].shape == (1024, 64)
    piege = tmp_path / "piege.npz"
    np.savez(piege, components=np.zeros((2, 2)), mean=np.array([{"x": 1}], dtype=object))
    assert fsp.charger_pca_cache(piege) is None, "un tableau objet exige le pickle : refuse (UNKNOWN), jamais ouvert"
