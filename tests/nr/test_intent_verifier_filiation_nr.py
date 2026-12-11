"""NR : filiation chronologique des enonces owner (arbre des reflexions)."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.forge_intent_verifier import IDF_MIN_CORPUS, _filiation, _fils_de_reflexion


def test_filiation_chronologique_et_fils():
    res = [
        {"texte": "A roadmap goap mcts", "vu_le": 1, "termes_rares": ["roadmap", "goap", "mcts"],
         "surfaces": ["conv_claude"], "verdict": "PARTIEL", "recouverte_par": None},
        {"texte": "B roadmap goap vagues", "vu_le": 2, "termes_rares": ["roadmap", "goap", "vagues"],
         "surfaces": ["conv_agy"], "verdict": "ABSENT", "recouverte_par": None},
        {"texte": "C ollama cloud", "vu_le": 3, "termes_rares": ["ollama", "cloud"],
         "surfaces": ["conv_codex"], "verdict": "PRESENT", "recouverte_par": None},
        {"texte": "D sans recouvrement", "vu_le": 0.5, "termes_rares": ["alpha", "beta"],
         "surfaces": ["conv_claude"], "verdict": "ANCRE", "recouverte_par": None},
    ]

    _filiation(res)

    assert res[1]["parent"] == 0
    assert res[1]["recouvrement"] == 2
    assert res[0]["parent"] is None
    assert res[2]["parent"] is None
    assert res[3]["parent"] is None

    for r in res:
        if r["parent"] is not None:
            assert res[r["parent"]]["vu_le"] < r["vu_le"]

    fils = _fils_de_reflexion(res)
    tailles = sorted(f["n"] for f in fils)
    assert tailles == [1, 1, 2]
    fil_ab = next(f for f in fils if f["n"] == 2)
    assert set(fil_ab["indices"]) == {0, 1}
    assert fil_ab["surfaces"] == ["conv_agy", "conv_claude"]
    assert fil_ab["racine"].startswith("A roadmap")


def test_filiation_part_min_et_garde_anti_derive():
    # A(6) et B(6) ne partagent que 2/6 termes (< 50%) -> B sans parent
    res_part = [
        {"texte": "A", "vu_le": 1,
         "termes_rares": ["roadmap", "goap", "mcts", "puct", "vagues", "keeper"]},
        {"texte": "B", "vu_le": 2,
         "termes_rares": ["roadmap", "goap", "ollama", "cloud", "quota", "tftp"]},
    ]
    _filiation(res_part)
    assert res_part[1]["parent"] is None

    # Derive : R -> X (2/3 >= 50%), mais Y partage 2 termes avec X et 1 seul avec R -> Y sans parent
    res_derive = [
        {"texte": "R", "vu_le": 1, "termes_rares": ["roadmap", "goap", "mcts"]},
        {"texte": "X", "vu_le": 2, "termes_rares": ["goap", "mcts", "ollama"]},
        {"texte": "Y", "vu_le": 3, "termes_rares": ["ollama", "cloud", "mcts"]},
    ]
    _filiation(res_derive)
    assert res_derive[1]["parent"] == 0
    assert res_derive[2]["parent"] is None


def test_filiation_idf_filtre_et_seuil_corpus():
    # Petit corpus (< IDF_MIN_CORPUS) : idf=False conserve les termes communs, idf=True les filtre
    petit = [
        {"texte": "E0", "vu_le": 1, "termes_rares": ["commun_a", "commun_b", "rare_0"]},
        {"texte": "E1", "vu_le": 2, "termes_rares": ["commun_a", "commun_b", "rare_1"]},
        {"texte": "E2", "vu_le": 3, "termes_rares": ["commun_a", "commun_b", "rare_2"]},
    ]
    _filiation(petit, idf=False)
    assert petit[1]["parent"] == 0

    _filiation(petit, idf=True)
    assert petit[1]["parent"] is None
    assert petit[2]["parent"] is None

    # Grand corpus (>= IDF_MIN_CORPUS) : filtre IDF actif meme avec idf=False
    grand = [
        {"texte": "G0", "vu_le": 1, "termes_rares": ["commun_a", "commun_b", "spec_x", "spec_y"]},
        {"texte": "G1", "vu_le": 2, "termes_rares": ["commun_a", "commun_b", "spec_x", "spec_y"]},
    ]
    for k in range(2, IDF_MIN_CORPUS):
        grand.append({"texte": f"G{k}", "vu_le": k + 1, "termes_rares": ["commun_a", "commun_b", f"uniq_{k}"]})

    _filiation(grand, idf=False)
    assert grand[1]["parent"] == 0
    assert grand[2]["parent"] is None
