"""NR famille « pickle non verifie » (Semgrep nokido-pickle-load, decision owner 19/12).

1. CerberusGuard retire de app/forge_meta_tools.py : il depicklait un chemin faux en fail-open et utilisait un modele
   de REUSSITE de mutation comme score de danger. Cliquet : aucun pickle/joblib.load dans ce module.
2. tools/forge_mutation_predictor.py : un seul site de chargement, `charger_modele_verifie`, qui ne depickle que des
   octets dont le sha256 egale l'empreinte epinglee (config/empreintes_modeles.json).
Positif : modele epingle -> charge. Negatif : pickle PIEGE non epingle ou empreinte differente -> jamais execute.
"""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import pickle
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
META = REPO / "app" / "forge_meta_tools.py"
PRED = REPO / "tools" / "forge_mutation_predictor.py"
DECLENCHE: list[str] = []


class _Piege:
    """Depickler cet objet appelle _declencher : preuve directe qu'un depicklage a eu lieu."""

    def __reduce__(self):
        return (_declencher, ("PIEGE",))


def _declencher(x):
    DECLENCHE.append(x)
    return x


def _module_predicteur(tmp_path):
    spec = importlib.util.spec_from_file_location("forge_mutation_predictor_nr", PRED)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.ROOT = tmp_path
    mod.EMPREINTES = tmp_path / "config" / "empreintes_modeles.json"
    (tmp_path / "config").mkdir()
    return mod


def _ecrire(tmp_path, nom, objet):
    p = tmp_path / "ml" / nom
    p.parent.mkdir(exist_ok=True)
    p.write_bytes(pickle.dumps(objet))
    return p


def _epingler(mod, chemin, empreinte=None):
    cle = chemin.resolve().relative_to(mod.ROOT.resolve()).as_posix()
    emp = empreinte or hashlib.sha256(chemin.read_bytes()).hexdigest()
    mod.EMPREINTES.write_text(json.dumps({"sha256": {cle: emp}}), encoding="utf-8")


def test_modele_epingle_est_charge(tmp_path):
    mod = _module_predicteur(tmp_path)
    p = _ecrire(tmp_path, "ok.pkl", {"model": "m", "threshold": 0.45})
    _epingler(mod, p)
    data, motif = mod.charger_modele_verifie(p)
    assert motif == "OK" and data == {"model": "m", "threshold": 0.45}


def test_pickle_piege_non_epingle_jamais_depickle(tmp_path):
    mod = _module_predicteur(tmp_path)
    p = _ecrire(tmp_path, "piege.pkl", _Piege())
    mod.EMPREINTES.write_text(json.dumps({"sha256": {}}), encoding="utf-8")
    DECLENCHE.clear()
    data, motif = mod.charger_modele_verifie(p)
    assert (data, motif) == (None, "NON_EPINGLE") and DECLENCHE == []


def test_pickle_piege_empreinte_differente_jamais_depickle(tmp_path):
    mod = _module_predicteur(tmp_path)
    p = _ecrire(tmp_path, "piege.pkl", _Piege())
    _epingler(mod, p, empreinte="0" * 64)
    DECLENCHE.clear()
    data, motif = mod.charger_modele_verifie(p)
    assert (data, motif) == (None, "EMPREINTE_DIFFERENTE") and DECLENCHE == []


def test_absent_et_hors_depot(tmp_path):
    mod = _module_predicteur(tmp_path)
    assert mod.charger_modele_verifie(tmp_path / "ml" / "rien.pkl") == (None, "ABSENT")
    ailleurs = tmp_path.parent / ("hors_" + tmp_path.name + ".pkl")
    ailleurs.write_bytes(pickle.dumps(1))
    try:
        assert mod.charger_modele_verifie(ailleurs) == (None, "HORS_DEPOT")
    finally:
        ailleurs.unlink()


def _chargements(arbre: ast.AST) -> list[tuple[int, str]]:
    """(ligne, fonction englobante) de chaque appel pickle.load(s) / joblib.load / _pk.load."""
    sites: list[tuple[int, str]] = []

    def visiter(noeud, englobante):
        for enfant in ast.iter_child_nodes(noeud):
            nom = enfant.name if isinstance(enfant, (ast.FunctionDef, ast.AsyncFunctionDef)) else englobante
            if isinstance(enfant, ast.Call) and isinstance(enfant.func, ast.Attribute) \
                    and enfant.func.attr in ("load", "loads") and isinstance(enfant.func.value, ast.Name) \
                    and enfant.func.value.id in ("pickle", "joblib", "_pk", "cPickle"):
                sites.append((enfant.lineno, englobante))
            visiter(enfant, nom)

    visiter(arbre, "<module>")
    return sites


def test_meta_tools_ne_depickle_rien():
    # 20/12 (cliquet CI-HERM-SOURCE-002) : imports lus sur l'ARBRE syntaxique, plus sur une sous-chaine du texte.
    arbre = ast.parse(META.read_text(encoding="utf-8"))
    assert _chargements(arbre) == [], "pickle/joblib.load revenu dans forge_meta_tools"
    assert not any(isinstance(n, ast.Import) and any(a.name.split(".")[0] == "pickle" for a in n.names)
                   or isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[0] == "pickle"
                   for n in ast.walk(arbre)), "import pickle revenu dans forge_meta_tools"


def test_predicteur_un_seul_site_de_chargement():
    sites = _chargements(ast.parse(PRED.read_text(encoding="utf-8")))
    assert sites and all(f == "charger_modele_verifie" for _, f in sites), sites
