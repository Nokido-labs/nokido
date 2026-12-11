"""Le banc PPR ensemence par RRF : mecanique verifiee sur base jouet (aucun reseau, aucune base reelle)."""
import importlib.util
from pathlib import Path

_P = Path(__file__).resolve().parents[1] / "tools" / "bancs" / "banc_ppr_graines_rrf.py"
_s = importlib.util.spec_from_file_location("banc_ppr_graines_rrf", _P)
banc = importlib.util.module_from_spec(_s)
_s.loader.exec_module(banc)


def test_selftest_chaines_a_b_c_retrouvees_par_ppr():
    conn, rrf = banc._base_jouet()
    r = banc.mesurer(conn, rrf, n=8, k=5)
    assert r["questions"] >= 4
    t = r["strates"]["tenu_a_part"]
    assert t["rrf"]["rappel"] == 0.0          # le RRF factice ne rend que `a`
    assert t["ppr"]["rappel"] == 1.0          # c est a 2 sauts de a : le PPR le retrouve
    assert t["rrf+ppr"]["rappel"] == 1.0
    assert r["muets_rrf"] == 0


def test_rrf_muet_compte_rate_et_non_ecarte():
    conn, _ = banc._base_jouet()
    r = banc.mesurer(conn, lambda q, pool=50: [], n=8, k=5)
    assert r["muets_rrf"] == r["questions"] > 0
    assert r["strates"]["tenu_a_part"]["rrf+ppr"]["rappel"] == 0.0


def test_mixte_garde_les_premiers_du_rrf():
    assert banc.bras_mixte(["a", "b", "c"], ["c", "d", "e"], 2, 4) == ["a", "b", "c", "d"]
