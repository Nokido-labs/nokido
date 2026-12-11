"""NR : le routeur ne relit le recensement free tier que si le fichier a change.

Audit externe v0.21.0 : `injoignables_prouves` relisait et reanalysait
`free_tier_census.json` a chaque appel. Le cache est tenu par l'EMPREINTE du fichier
(mtime_ns, taille) : ce NR fige les deux moities du contrat, « pas de relecture inutile »
ET « jamais de valeur perimee », plus les replis d'incertitude d'origine.
"""
import json
import os
import sys
import time

import pytest

_APP = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "app")
if _APP not in sys.path:
    sys.path.insert(0, _APP)

routeur = pytest.importorskip("forge_llm_router", reason="routeur non importable")


def _motif_definitif():
    m = routeur._MOTIFS_DEFINITIFS
    return m if isinstance(m, str) else m[0]


def _ecrire(chemin, cles):
    maintenant = time.strftime("%Y-%m-%dT%H:%M:%S")
    verdicts = {c: {"joignable": False, "motif": _motif_definitif(), "mesure_le": maintenant} for c in cles}
    chemin.write_text(json.dumps({"verdicts": verdicts}), encoding="utf-8")


@pytest.fixture
def analyses(monkeypatch):
    """Compte les analyses JSON reelles : c'est le cout que le cache supprime."""
    routeur._CENSUS_CACHE.clear()
    compte = []
    vrai = json.loads

    def espion(*a, **k):
        compte.append(1)
        return vrai(*a, **k)

    monkeypatch.setattr(json, "loads", espion)
    yield compte
    routeur._CENSUS_CACHE.clear()


def test_deux_appels_une_seule_analyse(tmp_path, analyses):
    f = tmp_path / "census.json"
    _ecrire(f, ["p:a"])
    assert routeur.injoignables_prouves(f) == {"p:a"}
    assert routeur.injoignables_prouves(f) == {"p:a"}
    assert len(analyses) == 1


def test_fichier_modifie_relu(tmp_path, analyses):
    f = tmp_path / "census.json"
    _ecrire(f, ["p:a"])
    assert routeur.injoignables_prouves(f) == {"p:a"}
    _ecrire(f, ["p:a", "p:bien-plus-long"])
    assert routeur.injoignables_prouves(f) == {"p:a", "p:bien-plus-long"}, "valeur perimee servie"
    assert len(analyses) == 2


def test_une_seule_entree_par_chemin(tmp_path, analyses):
    f = tmp_path / "census.json"
    for n in range(1, 6):
        _ecrire(f, [f"p:{'x' * n}"])
        routeur.injoignables_prouves(f)
    assert len(routeur._CENSUS_CACHE) == 1, "le cache grossit a chaque ecriture du fichier"


def test_fichier_absent_incertitude(tmp_path, analyses):
    assert routeur.injoignables_prouves(tmp_path / "absent.json") == set()


def test_fichier_illisible_puis_repare(tmp_path, analyses):
    f = tmp_path / "census.json"
    f.write_text("{pas du json", encoding="utf-8")
    assert routeur.injoignables_prouves(f) == set()
    _ecrire(f, ["p:a"])
    assert routeur.injoignables_prouves(f) == {"p:a"}, "l'echec de lecture a ete mis en cache"


@pytest.mark.parametrize("contenu", ["[1, 2]", '{"verdicts": [1, 2]}'])
def test_forme_inattendue_incertitude(tmp_path, analyses, contenu):
    f = tmp_path / "census.json"
    f.write_text(contenu, encoding="utf-8")
    assert routeur.injoignables_prouves(f) == set()
