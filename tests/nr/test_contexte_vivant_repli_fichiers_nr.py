# -*- coding: utf-8 -*-
"""NR 05/12 soir (veille MCP wj_9c4ae5cb11) : candidat refuse « aucune confrontation au vivant » -- introspect sur un
titre en prose ne rend aucun SYMBOLE, mais designe des FICHIERS (fichiers_procedures, modules_trouves) que
_contexte_du_vivant jetait. Repli : les definitions REELLES (AST, niveau module) de ces fichiers, jamais inventees ;
fichier illisible ou hors app/tools ignore."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from nokido_agent.app import forge_watch_agent as W  # noqa: E402
from nokido_agent.app import forge_introspect as FI  # noqa: E402


def test_repli_sur_les_definitions_des_fichiers_designes(tmp_path, monkeypatch):
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "mcp_http.py").write_text(
        '"""doc"""\nimport os\n\nclass Session:\n    pass\n\ndef ouvrir_session():\n    return 1\n', encoding="utf-8")
    monkeypatch.setattr(W, "_racine_depot", lambda: tmp_path)
    monkeypatch.setattr(FI, "introspect", lambda q, **k: {
        "symboles_trouves": [], "litteraux_trouves": [],
        "fichiers_procedures": ["tools/mcp_http.py", "tests/nr/test_x.py", "tools/absent.py"],
        "modules_trouves": [{"chemin": "tools/mcp_http.py"}]})
    ctx = W._contexte_du_vivant("Roadmap MCP : transport HTTP natif")
    assert "tools/mcp_http.py:4 Session" in ctx and "tools/mcp_http.py:7 ouvrir_session" in ctx
    assert not any("test_x" in c or "absent" in c for c in ctx)


def test_repli_priorise_les_modules_nommes_et_les_noms_pertinents(tmp_path, monkeypatch):
    # 05/12 soir : le 1er fichier designe (sans rapport) remplissait les 12 places ; le module NOMME dans le titre
    # passe d'abord, au plus 3 definitions par fichier, celles dont le nom porte un terme du titre en tete.
    (tmp_path / "tools").mkdir()
    (tmp_path / "app").mkdir()
    (tmp_path / "tools" / "hors_sujet.py").write_text(
        "".join("def f%d():\n    pass\n\n" % i for i in range(15)), encoding="utf-8")
    (tmp_path / "app" / "forge_mcp_reg.py").write_text(
        "def a():\n    pass\n\ndef b():\n    pass\n\ndef c():\n    pass\n\ndef d():\n    pass\n\n"
        "def route_oauth():\n    pass\n", encoding="utf-8")
    monkeypatch.setattr(W, "_racine_depot", lambda: tmp_path)
    monkeypatch.setattr(FI, "introspect", lambda q, **k: {"fichiers_procedures": ["tools/hors_sujet.py"]})
    ctx = W._contexte_du_vivant("Roadmap MCP : identite OAuth (forge_mcp_reg, transport)")
    assert ctx[0] == "app/forge_mcp_reg.py:13 route_oauth"
    assert sum(1 for c in ctx if c.startswith("app/forge_mcp_reg.py")) == 2
    assert sum(1 for c in ctx if c.startswith("tools/hors_sujet.py")) == 2


def test_repli_trouve_le_fichier_par_terme_rare_du_titre(tmp_path, monkeypatch):
    # 05/12 soir : la fiche MCP disait « pas de DPoP » alors que tools/forge_patch_login_dpop.py existe -- introspect
    # ne l'avait pas designe. Un terme RARE du titre (porte par <= 2 noms de fichier) designe le fichier.
    (tmp_path / "tools").mkdir()
    (tmp_path / "app").mkdir()
    (tmp_path / "tools" / "forge_patch_login_dpop.py").write_text("def preuve_dpop():\n    pass\n", encoding="utf-8")
    for i in range(9):
        (tmp_path / "app" / ("forge_agent_%d.py" % i)).write_text("def x():\n    pass\n", encoding="utf-8")
    monkeypatch.setattr(W, "_racine_depot", lambda: tmp_path)
    monkeypatch.setattr(FI, "introspect", lambda q, **k: {})
    ctx = W._contexte_du_vivant("Roadmap : identite d'agent DPoP")
    assert ctx[0] == "tools/forge_patch_login_dpop.py:1 preuve_dpop"
    assert not any("forge_agent_" in c for c in ctx)  # « agent » : mot vide, et porte par 9 fichiers


def test_repli_classe_par_couverture_du_contenu(tmp_path, monkeypatch):
    # 05/12 soir : classe par rarete du NOM, forge_llm_transport (transport des LLM) passait devant le transport MCP ;
    # 3 fichiers portent « dpop » : le seuil <= 2 ecartait forge_patch_login_dpop. Rang = termes du titre dans le CODE.
    (tmp_path / "tools").mkdir()
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "forge_llm_transport.py").write_text("def LLMTransport():\n    pass\n", encoding="utf-8")
    (tmp_path / "tools" / "forge_mcp_http.py").write_text(
        '"""transport HTTP, jeton OAuth lie DPoP"""\ndef serveur():\n    pass\n', encoding="utf-8")
    for n in ("forge_dpop.py", "forge_dpop_cli.py", "forge_patch_login_dpop.py"):
        (tmp_path / "tools" / n).write_text('"""dpop oauth"""\ndef f():\n    pass\n', encoding="utf-8")
    monkeypatch.setattr(W, "_racine_depot", lambda: tmp_path)
    monkeypatch.setattr(FI, "introspect", lambda q, **k: {"fichiers_procedures": ["tools/forge_mcp_http.py"]})
    ctx = W._contexte_du_vivant("transport HTTP natif, identite DPoP, OAuth")
    fichiers = list(dict.fromkeys(c.split(":")[0] for c in ctx))
    assert fichiers[0] == "tools/forge_mcp_http.py"
    assert "tools/forge_patch_login_dpop.py" in fichiers
    assert fichiers.index("app/forge_llm_transport.py") > fichiers.index("tools/forge_patch_login_dpop.py")


def test_a_ecarter_avec_lacunes_est_une_contradiction(tmp_path):
    corps = ("## EVIDENCE\n- [DECLARED] a (preuve: E1)\n## GAPS\n- [UNKNOWN] manque X\n## DECISION\nvaleur: A_ECARTER\n")
    assert any("A_ECARTER" in m for m in W._controles_promotion(corps, tmp_path))
    sans = corps.replace("- [UNKNOWN] manque X\n", "- [UNKNOWN] Néant\n")
    assert not any("A_ECARTER" in m for m in W._controles_promotion(sans, tmp_path))
    # tri deterministe (hors_sujet -> A_ECARTER) : ses GAPS sont des mots-cles orphelins NON qualifies, pas des
    # lacunes affirmees par la veille (test_candidat_deterministe_nr::test_hors_sujet_jamais_escalade)
    det = corps.replace("- [UNKNOWN] manque X\n", "- mot-cle « x » sans emplacement correspondant dans le code cite\n")
    assert not any("A_ECARTER" in m for m in W._controles_promotion(det, tmp_path))


def test_symboles_trouves_restent_prioritaires(monkeypatch):
    monkeypatch.setattr(FI, "introspect", lambda q, **k: {
        "symboles_trouves": [{"symbole": "f", "definitions": [{"file": "app/a.py", "line": 3}]}],
        "fichiers_procedures": ["tools/autre.py"]})
    assert W._contexte_du_vivant("f") == ["app/a.py:3 f"]
