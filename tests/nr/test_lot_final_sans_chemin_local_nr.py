"""NR -- le lot FINAL (manifeste compris) est controle contre le chemin du checkout.

Trou mesure le 15/12 (v0.23.0) : `forge_release_assets.verifier_lot` refusait tout chemin du checkout dans le lot,
mais il tourne DANS `build_assets`, AVANT `write_dist_manifest`. Le premier lot est donc sorti avec un
dist-manifest.json portant le chemin absolu local (job_072fa903aec7) ; la reconstruction suivante a ete refusee
par le MEME controle sur le manifeste PERIME du premier essai (job_a761f808ef24), jamais sur celui qu'elle allait
ecrire. Contrat : le manifeste perime est retire avant la construction, et le controle est rejoue APRES le
manifeste, avant tout push.
"""
import ast
import importlib.util
import json
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]


def _charger(nom):
    spec = importlib.util.spec_from_file_location(nom + "_lot_final_nr", RACINE / "tools" / (nom + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture(scope="module")
def fra():
    return _charger("forge_release_assets")


@pytest.fixture(scope="module")
def fdp():
    return _charger("forge_dist_publish")


def _lot(tmp_path, contenu):
    lot = tmp_path / "lot"
    lot.mkdir()
    (lot / "dist-manifest.json").write_text(json.dumps(contenu), encoding="utf-8")
    return lot


def test_chemins_du_checkout_voit_le_chemin_echappe_json(fra, tmp_path):
    racine = tmp_path / "checkout" / "Nokido"
    lot = _lot(tmp_path, {"verdict_preuve": {"chemin": str(racine / "sandbox" / "preuve")}})
    erreurs = fra.chemins_du_checkout(lot, racine)
    assert len(erreurs) == 1 and erreurs[0].startswith("dist-manifest.json : porte le chemin du checkout")


def test_chemins_du_checkout_lot_propre(fra, tmp_path):
    lot = _lot(tmp_path, {"verdict_preuve": {"preuve": "ci-reference-x/artefacts"}})
    assert fra.chemins_du_checkout(lot, tmp_path / "checkout" / "Nokido") == []


def test_controle_final_refuse_un_manifeste_qui_fuit(fdp, tmp_path):
    racine = tmp_path / "checkout" / "Nokido"
    lot = _lot(tmp_path, {"chemin": str(racine)})
    with pytest.raises(SystemExit) as e:
        fdp._controler_lot_final(lot, racine)
    assert "dist-manifest.json" in str(e.value)


def test_controle_final_laisse_passer_un_lot_propre(fdp, tmp_path):
    lot = _lot(tmp_path, {"preuve": "ci-reference-x/artefacts"})
    assert fdp._controler_lot_final(lot, tmp_path / "checkout" / "Nokido") is None


def test_manifeste_perime_retire_et_absence_toleree(fdp, tmp_path):
    lot = _lot(tmp_path, {"chemin": "perime"})
    fdp._retirer_manifeste_perime(lot)
    assert not (lot / "dist-manifest.json").exists()
    fdp._retirer_manifeste_perime(lot)  # absent : aucune erreur


def _ordre_des_appels(fdp):
    arbre = ast.parse(Path(fdp.__file__).read_text(encoding="utf-8"))
    main = next(n for n in arbre.body if isinstance(n, ast.FunctionDef) and n.name == "main")
    ordre = []
    for n in ast.walk(main):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            ordre.append((n.lineno, n.func.id))
    return [nom for _l, nom in sorted(ordre)]


def test_main_retire_avant_build_et_controle_apres_manifeste_avant_push(fdp):
    o = _ordre_des_appels(fdp)
    for nom in ("_retirer_manifeste_perime", "build_assets", "write_dist_manifest", "_controler_lot_final",
                "push_remotes"):
        assert nom in o, nom
    assert o.index("_retirer_manifeste_perime") < o.index("build_assets")
    assert o.index("write_dist_manifest") < o.index("_controler_lot_final") < o.index("push_remotes")
