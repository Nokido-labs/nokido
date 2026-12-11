"""NR 07/12 -- Atlas vivant des communications, lot 3 : forge_signal_atlas agrege les communications.

Contrat (mission owner « Atlas vivant ») : chaque arete porte un NIVEAU de preuve (DECLARED | STATIC_AST | OBSERVED |
TEST_VERIFIED) et un ETAT de resolution (RESOLVED | AMBIGUOUS | DYNAMIC | UNKNOWN | UNREADABLE), jamais fusionnes ;
une preuve (fichier:ligne, ou source de trace) ; un appel LLM porte has_tools_definition a TROIS etats (true |
false | null) et tools_definition_status (PRESENT | ABSENT | DYNAMIC | UNKNOWN). Une absence d'observation n'est pas
une absence ; un fichier illisible est DIT, jamais tu. Sources injectables : le NR ne lit pas le vivant.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_signal_atlas as SA  # noqa: E402


def test_cli_communications_ecrit_ir_et_page(monkeypatch, tmp_path):
    """Lot 5 : la CLI EXISTANTE ecrit les deux livrables (IR + page autonome), sans script parallele."""
    import json as _json
    ir = {"schema": "nokido.atlas.communications/1", "nodes": [], "edges": [], "findings": [], "stats": {"aretes": 0}}
    vus = {}
    monkeypatch.setattr(SA, "atlas", lambda: {"signaux": []})
    monkeypatch.setattr(SA, "atlas_communications", lambda **kw: vus.update(kw) or ir)

    class _GE:
        @staticmethod
        def page_autonome(x):
            return "<html>%d</html>" % len(x["edges"])
    monkeypatch.setattr(SA, "_module_ou_local", lambda nom: _GE)
    assert SA._main(["--communications", str(tmp_path), "--junit", "j.xml"]) == 0
    assert _json.loads((tmp_path / "call_graph.ir.json").read_text(encoding="utf-8"))["schema"] == ir["schema"]
    assert (tmp_path / "nokido_live_call_graph.html").read_text(encoding="utf-8") == "<html>0</html>"
    assert vus["junit"] == "j.xml" and vus["signaux"] == {"signaux": []}


def test_organe_vient_du_recensement_la_couleur_n_est_qu_un_repli():
    """Mesure 07/12 : __FORGE_COLOR__ est du texte libre (BLUE, 3b82f6, descriptions, sn-vegetatif/SN_vegetatif) ->
    ~200 « organes » dans les vues. L'autorite est le recensement (organ_map_full.json, 15 organes)."""
    census = {"forge_a.py": "SNC (cerveau/moelle/SNP)"}
    texte = "__FORGE_COLOR__ = 'BLUE'\n"
    assert SA._organe_module("app/forge_a.py", texte, census) == ("SNC (cerveau/moelle/SNP)", "census")
    assert SA._organe_module("app/forge_b.py", texte, census) == ("BLUE", "__FORGE_COLOR__")
    assert SA._organe_module("app/forge_c.py", "x = 1\n", census) == (None, None)


def test_agent_oauth_un_seul_noeud_quelle_que_soit_la_casse():
    """Mesure 07/12 (job_ca934975f024) : actes_agents ecrit OAUTH_nkc_..., mcp_clients OAUTH_NKC_... -- le meme
    client sortait en DEUX agents. L'identite agent est insensible a la casse."""
    assert SA._agent_id("OAUTH_nkc_nB_cVTqrBw29x") == SA._agent_id("OAUTH_NKC_NB_CVTQRBW29X")
    assert SA._agent_id("tray") == SA._agent_id("TRAY") == "agent:TRAY"


def test_fenetre_des_outils_est_celle_reellement_couverte():
    """Mesure 07/12 (job_48dbef8ee059) : 168 h demandees, journal actes_agents couvrant 38,2 h (rotation) et
    10 outils seulement journalises. Le constat doit citer la fenetre COUVERTE, jamais la demandee."""
    src = {"observations:actes_agents": {"producteur": "actes_agents", "etendue_h": 38.2}}
    assert SA._fenetre_outils(src, 168.0) == (38.2, "mesuree")
    assert SA._fenetre_outils({}, 168.0) == (168.0, "demandee, non mesuree")
    assert SA._fenetre_outils({"observations:actes_agents": {"etendue_h": 500.0}}, 168.0) == (168.0, "mesuree")

SRC = (
    "__FORGE_COLOR__ = 'metabolisme/llm'\n"
    "import subprocess, requests, sqlite3\n"
    "def f(client, port, opts, m):\n"
    "    client.messages.create(model='x', tools=[], messages=[])\n"
    "    client.messages.create(model='x', **opts)\n"
    "    client.messages.create(model='x', messages=[])\n"
    "    requests.post('https://api.anthropic.com/v1/messages', json=opts)\n"
    "    subprocess.run(['git', 'status'])\n"
    "    getattr(m, 'x')()\n"
    "    requests.get(f'http://127.0.0.1:{port}/health')\n"
    "    requests.get('http://127.0.0.1:8766/mcp')\n"
    "    sqlite3.connect('%NOKIDO_DATA%\embeddings.db')\n"
)


def _atlas(tmp_path, **kw):
    (tmp_path / "app").mkdir(exist_ok=True)
    fp = tmp_path / "app" / "forge_comm.py"
    fp.write_text(SRC, encoding="utf-8")
    casse = tmp_path / "app" / "forge_casse.py"
    casse.write_text("def (:\n", encoding="utf-8")
    base = dict(racine=tmp_path, fichiers=["app/forge_comm.py", "app/forge_casse.py"], outils_declares=[],
                observations=[], signaux={"signaux": [], "sources": {}}, serveurs_mcp={})
    base.update(kw)
    return SA.atlas_communications(**base)


def _par_ligne(ir):
    return {e["preuve"].get("ligne"): e for e in ir["edges"] if e["niveau"] == "STATIC_AST"}


def test_trois_etats_de_tools_sur_les_appels_llm(tmp_path):
    e = _par_ligne(_atlas(tmp_path))
    assert (e[4]["has_tools_definition"], e[4]["tools_definition_status"]) == (True, "PRESENT")
    assert (e[5]["has_tools_definition"], e[5]["tools_definition_status"]) == (None, "DYNAMIC")
    assert (e[6]["has_tools_definition"], e[6]["tools_definition_status"]) == (False, "ABSENT")
    assert e[7]["protocol"] == "llm_http" and e[7]["dst"] == "ext:api.anthropic.com"
    assert (e[7]["has_tools_definition"], e[7]["tools_definition_status"]) == (None, "DYNAMIC")


def test_cibles_resolues_dynamiques_et_preuve_fichier_ligne(tmp_path):
    e = _par_ligne(_atlas(tmp_path))
    assert (e[8]["dst"], e[8]["protocol"], e[8]["resolution"]) == ("proc:git", "subprocess", "RESOLVED")
    assert e[8]["preuve"]["fichier"] == "app/forge_comm.py" and e[8]["preuve"]["expr"] == "subprocess.run"
    assert e[9]["resolution"] == "DYNAMIC"
    assert e[10]["resolution"] == "DYNAMIC" and e[10]["dst"].startswith("svc:127.0.0.1")
    assert (e[11]["dst"], e[11]["resolution"]) == ("svc:127.0.0.1:8766", "RESOLVED")
    assert (e[12]["dst"], e[12]["protocol"]) == ("db:embeddings.db", "sqlite")


def test_chaque_arete_porte_niveau_resolution_et_preuve(tmp_path):
    ir = _atlas(tmp_path)
    assert ir["edges"]
    for e in ir["edges"]:
        assert e["niveau"] in SA.NIVEAUX and e["resolution"] in SA.RESOLUTIONS and e["preuve"], e


def test_fichier_illisible_dit_jamais_tu(tmp_path):
    ir = _atlas(tmp_path)
    assert "app/forge_casse.py" in ir["perimetre"]["illisibles"]
    n = next(n for n in ir["nodes"] if n["id"] == "mod:app/forge_casse.py")
    assert n["resolution"] == "UNREADABLE"


def test_niveaux_jamais_fusionnes_et_absence_d_observation_n_est_pas_absence(tmp_path):
    obs = [{"producteur": "actes_agents", "ts": 1796668000.0,
            "data": {"agent": "NOD", "outil": "run", "statut": "OK", "latence_ms": 40, "sens": "REPONSE"}},
           {"producteur": "actes_agents", "ts": 1796668100.0,
            "data": {"agent": "NOD", "outil": "fantome", "statut": "ERREUR", "latence_ms": 5, "sens": "REPONSE"}}]
    ir = _atlas(tmp_path, outils_declares=["run", "rag"], observations=obs)
    niveaux = {(e["src"], e["dst"], e["niveau"]) for e in ir["edges"] if e["dst"] == "mcp:run"}
    assert ("hub:mcp", "mcp:run", "DECLARED") in niveaux and ("agent:NOD", "mcp:run", "OBSERVED") in niveaux
    run_obs = next(e for e in ir["edges"] if e["dst"] == "mcp:run" and e["niveau"] == "OBSERVED")
    assert run_obs["preuve"]["call_count"] == 1 and run_obs["preuve"]["source_trace"] == "actes_agents"
    verdicts = {(f["verdict"], f["sujet"]) for f in ir["findings"]}
    assert ("OUTIL_ANNONCE_NON_OBSERVE", "rag") in verdicts
    assert ("OUTIL_OBSERVE_NON_DECLARE", "fantome") in verdicts
    f = next(f for f in ir["findings"] if f["verdict"] == "OUTIL_ANNONCE_NON_OBSERVE")
    assert "pas une preuve d'absence" in f["raison"]


def test_signaux_gardent_leur_provenance_traduite(tmp_path):
    sig = {"sources": {}, "signaux": [{"signal": "docker.wanted", "kind": "drapeau",
                                       "emetteurs": {"app/forge_a.py": {"preuve": SA.STATIQUE}},
                                       "consommateurs": {"app/forge_b.py": {"preuve": SA.CONSTATE}}}]}
    ir = _atlas(tmp_path, signaux=sig)
    s = {(e["src"], e["dst"]): e["niveau"] for e in ir["edges"] if e["kind"] in ("emet", "consomme")}
    assert s[("mod:app/forge_a.py", "sig:docker.wanted")] == "STATIC_AST"
    assert s[("sig:docker.wanted", "mod:app/forge_b.py")] == "OBSERVED"


def test_organe_lu_dans_forge_color(tmp_path):
    ir = _atlas(tmp_path)
    assert next(n for n in ir["nodes"] if n["id"] == "mod:app/forge_comm.py")["organe"] == "metabolisme/llm"


def test_ast_index_garde_la_ligne_de_chaque_import(tmp_path):
    import forge_ast_index as AI
    fp = tmp_path / "x.py"
    fp.write_text("import os\nfrom a.b import c\n", encoding="utf-8")
    lignes = {}
    imps, _calls = AI._parse_one(fp, lignes)
    assert imps == ["os", "a.b.c"] and lignes == {"os": [1], "a.b.c": [2]}
