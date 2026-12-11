"""NR 01/12 : la voie 1 donne au modele le CONTEXTE DU VIVANT fourni par l'organe.

Mesure : le LLM local n'a aucun acces au code ; le premier candidat (wj_d373f634a0) avait une NOKIDO_EXISTING sans
aucun fichier:ligne (refusee depuis 325256745). L'organe interroge forge_introspect (fichier:ligne reels) et les
injecte comme SEULES citations autorisees. Fonction de contexte injectable : aucun introspect reel ici."""
from nokido_agent.app import forge_watch_agent as fwa


def _brouillon(tmp_path):
    br = tmp_path / "docs" / "veilles" / "brouillons" / "brouillon_v.md"
    br.parent.mkdir(parents=True)
    br.write_text("# Brouillon Pipeline B — MCP tools conformance\nwj_abcdef1234\n## 1. PATTERNS\n| x | y |\n",
                  encoding="utf-8")
    return br


def test_contexte_du_vivant_injecte_dans_le_prompt(tmp_path, monkeypatch):
    vus = {}
    monkeypatch.setattr(fwa, "_llm_digest_souverain", lambda p, **kw: vus.update(prompt=p) or "")
    fwa.candidat_depuis_brouillon(_brouillon(tmp_path), racine=tmp_path,
                                  contexte_fn=lambda titre: ["app/forge_mcp_registry.py:1004 _handle_ensure_service"])
    assert "CONTEXTE DU VIVANT" in vus["prompt"]
    assert "app/forge_mcp_registry.py:1004" in vus["prompt"]


def test_contexte_vide_est_dit(tmp_path, monkeypatch):
    vus = {}
    monkeypatch.setattr(fwa, "_llm_digest_souverain", lambda p, **kw: vus.update(prompt=p) or "")
    fwa.candidat_depuis_brouillon(_brouillon(tmp_path), racine=tmp_path, contexte_fn=lambda titre: [])
    assert "aucun emplacement" in vus["prompt"].lower()


def test_contexte_par_defaut_vient_d_introspect(monkeypatch):
    appels = {}

    def faux_introspect(query, budget_tokens=2000, **kw):
        appels["q"] = query
        return {"symboles_trouves": [{"symbole": "f", "definitions": [{"file": "app/a.py", "line": 3}]}],
                "litteraux_trouves": [{"terme": "T", "ailleurs": ["tools/b.py:7"]}]}

    import nokido_agent.app.forge_introspect as fi
    monkeypatch.setattr(fi, "introspect", faux_introspect)
    ctx = fwa._contexte_du_vivant("MCP tools conformance")
    assert appels["q"] and "app/a.py:3 f" in ctx and "tools/b.py:7 T" in ctx
