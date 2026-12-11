"""NR 01/12 : le gate cognitif refusait 3 fois une edition apres introspect + sweep (« PERIMEE »).

Cause prouvee : le hub (forge_mcp_registry handle_introspect) note la consultation sur le resultat RENDU, donc apres le
rognage par budget (forge_introspect.introspect) ; `modules_trouves` retire = domaine jamais note. Preuve : meme edition
acceptee des qu'un introspect a budget 3000 n'a rien rogne. Correctif : `budget.vus` garde les chemins trouves AVANT le
rognage (ils restent rendus au client, la regle « seuls les domaines RENDUS comptent » tient) et noter_consultation les lit.
"""
import app.forge_introspect as fi

AGENT = "OAUTH_nr_rognage"
REL = "tools/cli_capture_lib.py"
CONTENU = "def symbole_neuf_nr_rognage():\n    return 1\n"


def _isoler(monkeypatch, tmp_path):
    monkeypatch.setattr(fi, "TRACE", tmp_path / "trace.json")


def test_domaine_rogne_mais_vu_couvre_l_edition(monkeypatch, tmp_path):
    _isoler(monkeypatch, tmp_path)
    rogne = {"symboles_trouves": [], "modules_trouves": [],
             "budget": {"tronque": True, "retire": {"modules_trouves": 1}, "vus": [REL]}}
    fi.noter_consultation(AGENT, "record_turn surrogates", rogne)
    assert fi.verdict_cognitif(AGENT, REL, CONTENU) is None


def test_sans_vus_le_refus_reste(monkeypatch, tmp_path):
    _isoler(monkeypatch, tmp_path)
    fi.noter_consultation(AGENT, "record_turn surrogates", {"symboles_trouves": [], "modules_trouves": []})
    assert "sans consultation" in (fi.verdict_cognitif(AGENT, REL, CONTENU) or "")


def test_introspect_rogne_rend_les_chemins_vus():
    res = fi.introspect("cli_capture_lib record_turn", budget_tokens=60)
    assert res["budget"]["tronque"] is True
    assert REL in (res["budget"].get("vus") or []), res["budget"]
