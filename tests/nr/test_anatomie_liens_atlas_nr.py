"""NR : greffe de l'atlas des communications dans l'anatomie (choix owner 07/12 ~23 h 20).

Decision owner : « Directs + couche recensement ». Les 22 points de la silhouette recoivent les liens PROUVES
entre leurs modules (ou leur port) ; les liens entre organes du RECENSEMENT forment une couche SEPAREE, jamais
projetee sur les points (7 organes pour 16 points : projeter dessinerait chaque lien en triple -- precision
inventee). Mesure job_0c4858274fba : 10 aretes directes / 6 paires, 1 865 aretes / 42 paires au recensement.
Source absente = ABSENT, illisible = ILLISIBLE : jamais une liste vide lue comme une mesure.
"""
# pylint: disable=wrong-import-position  # sys.path avant l'import du module teste (motif du depot)
import inspect
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))

import forge_anatomy_state as A  # noqa: E402

IR = {
    "nodes": [
        {"id": "mod:app/forge_a.py", "kind": "module", "fichier": "app/forge_a.py", "organe": "Organe X"},
        {"id": "mod:app/forge_b.py", "kind": "module", "fichier": "app/forge_b.py", "organe": "Organe Y"},
        {"id": "mod:app/forge_c.py", "kind": "module", "fichier": "app/forge_c.py", "organe": "Organe Y"},
        {"id": "mod:tools/hors_points.py", "kind": "module", "fichier": "tools/hors_points.py", "organe": "Organe Z"},
        {"id": "http:127.0.0.1:8766/mcp", "kind": "http", "label": "127.0.0.1:8766/mcp"},
    ],
    "edges": [
        {"src": "mod:app/forge_a.py", "dst": "mod:app/forge_b.py", "niveau": "STATIC_AST", "resolution": "RESOLVED",
         "preuve": {"fichier": "app/forge_a.py", "ligne": 12}},
        {"src": "mod:app/forge_a.py", "dst": "mod:app/forge_b.py", "niveau": "OBSERVED", "resolution": "RESOLVED",
         "preuve": {"fichier": "logs/x.jsonl", "ligne": 3}},
        {"src": "mod:app/forge_a.py", "dst": "http:127.0.0.1:8766/mcp", "niveau": "STATIC_AST",
         "resolution": "RESOLVED", "preuve": {"fichier": "app/forge_a.py", "ligne": 40}},
        {"src": "mod:tools/hors_points.py", "dst": "mod:app/forge_c.py", "niveau": "STATIC_AST",
         "resolution": "DYNAMIC", "preuve": {"fichier": "tools/hors_points.py", "ligne": 1}},
    ],
}
ORGANS = {"pa": {"module": "forge_a"}, "pb": {"module": "forge_b"}, "hub": {"port": 8766}, "rag": {"port": "embeddings.db"}}


def _ecrire(tmp_path, contenu):
    p = tmp_path / "call_graph.ir.json"
    p.write_text(contenu if isinstance(contenu, str) else json.dumps(contenu), encoding="utf-8")
    return p


def test_liens_directs_par_module_et_par_port(tmp_path):
    """Points relies par leur module ou leur port ; niveaux distincts ; l'exemple porte sa preuve."""
    r = A._liens_atlas(ORGANS, _ecrire(tmp_path, IR))
    assert r["etat"] == "OK", r
    d = {(l["from"], l["to"]): l for l in r["directs"]}
    assert set(d) == {("pa", "pb"), ("pa", "hub")}, d
    niv = d[("pa", "pb")]["niveaux"]
    assert niv["STATIC_AST"]["n"] == 1 and niv["OBSERVED"]["n"] == 1, niv
    assert "forge_a.py" in str(niv["STATIC_AST"]["ex"]), "clic -> preuve : l'exemple porte sa source"


def test_couche_recensement_separee_avec_ses_points(tmp_path):
    """Couche recensement : organes qui portent un point, avec la liste de ces points, jamais projetee."""
    r = A._liens_atlas(ORGANS, _ecrire(tmp_path, IR))
    c = {(l["from"], l["to"]): l for l in r["recensement"]}
    assert ("Organe X", "Organe Y") in c, c
    assert c[("Organe X", "Organe Y")]["points_from"] == ["pa"]
    assert c[("Organe X", "Organe Y")]["points_to"] == ["pb"]
    # Organe Z ne porte aucun point : hors de la couche (owner : organes qui portent un point)
    assert not any("Organe Z" in k for k in c), c
    # jamais projete : les points ne recoivent pas l'arete Y<-Z ni une arete X->Y en double
    assert all(l["from"] in ORGANS and l["to"] in ORGANS for l in r["directs"])


def test_module_partage_par_plusieurs_points_se_dit(tmp_path):
    """Mesure reelle job_6a73da685a8e : 3 silos = 1 module (forge_silo_engine) -> chaque lien x3. Le dire."""
    organs = dict(ORGANS, pa2={"module": "forge_a"})
    r = A._liens_atlas(organs, _ecrire(tmp_path, IR))
    d = {(l["from"], l["to"]): l for l in r["directs"]}
    assert d[("pa", "pb")]["module_partage_par"] == ["pa", "pa2"], d[("pa", "pb")]
    assert d[("pa2", "pb")]["module_partage_par"] == ["pa", "pa2"]
    r = A._liens_atlas(ORGANS, _ecrire(tmp_path, IR))
    assert {(l["from"], l["to"]): l for l in r["directs"]}[("pa", "pb")]["module_partage_par"] == []


def test_source_absente_ou_illisible_jamais_vide_muet(tmp_path):
    """ABSENT et ILLISIBLE se disent : une liste vide n'est jamais une mesure."""
    r = A._liens_atlas(ORGANS, tmp_path / "absent.json")
    assert r["etat"] == "ABSENT" and r["directs"] == [] and r["recensement"] == []
    r = A._liens_atlas(ORGANS, _ecrire(tmp_path, "{pas du json"))
    assert r["etat"] == "ILLISIBLE", r


def test_get_anatomy_state_expose_la_greffe():
    """Le snapshot servi a anatomy.html porte la greffe."""
    assert "liens_atlas" in inspect.getsource(A.get_anatomy_state)
