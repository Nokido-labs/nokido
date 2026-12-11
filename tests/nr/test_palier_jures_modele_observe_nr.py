# -*- coding: utf-8 -*-
"""NR owner 06/12 (« tu es sur que ce sont ces modeles ? » ; « il faut adapter model et effort a la tache, deja dit ! ») :
le jury de veille affichait claude-opus-4-8 / gemini-3.1 -- ETIQUETTES EN DUR (forge_agent_proxy, « la CLI ne recoit
PAS --model »), jamais le modele servi ; aucun --model ni --effort n'etait passe, quel que soit le travail.
Contrat : (1) le palier modele+effort vient de l'organe forge_palier_effort.resoudre(surface, taille) ; (2) il traverse
ask -> ClaudeCLI/GeminiCLI -> relais :8770 ; (3) le modele SERVI se lit dans la sortie (claude : modelUsage) et sa
source se dit : OBSERVE | DEMANDE | DECLARE -- jamais une etiquette presentee comme observee."""
import asyncio
import io
import json

from nokido_agent.app import forge_agent_proxy as fap
from nokido_agent.app import forge_watch_agent as W
from nokido_agent.tools import forge_agy_relay as relais


def test_modele_servi_lu_dans_la_sortie_claude():
    out = json.dumps({"result": "x", "modelUsage": {"claude-haiku-5-5": {"outputTokens": 30},
                                                    "claude-sonnet-5-5": {"outputTokens": 5}}})
    assert fap.modele_servi_cli(out) == "claude-haiku-5-5"
    assert fap.modele_servi_cli(json.dumps({"status": "SUCCESS", "response": "x"})) is None  # enveloppe AGY : ILLISIBLE
    assert fap.modele_servi_cli("pas du json") is None


def test_relais_transmet_palier_et_rend_le_modele_servi():
    vus = {}

    def demander(p, sp, **kw):
        vus.update(kw)
        return {"response": "r", "modele_servi": "claude-haiku-5-5"}
    r = relais.traiter({"prompt": "p", "model": "claude-haiku-5-5", "effort": "low"}, demander)
    assert vus == {"model": "claude-haiku-5-5", "effort": "low"} and r["modele_servi"] == "claude-haiku-5-5"
    assert relais.traiter({"prompt": "p"}, lambda p, sp: "ancien")["response"] == "ancien"  # demandeur d'avant


def test_claude_cli_passe_le_palier_au_relais(monkeypatch):
    monkeypatch.delenv("LAFORGE_AGY_RELAY_INTERNE", raising=False)
    envoye = {}

    class _R(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def _urlopen(req, timeout=None):
        envoye.update(json.loads(req.data))
        return _R(json.dumps({"response": "ok", "modele_servi": "claude-haiku-5-5"}).encode())
    monkeypatch.setattr("urllib.request.urlopen", _urlopen)
    c = fap.ClaudeCLI()
    c.model, c.effort = "claude-haiku-5-5", "low"
    assert asyncio.run(c.ask("q", [], None, 100, 10)) == "ok"
    assert envoye["model"] == "claude-haiku-5-5" and envoye["effort"] == "low"
    assert c.modele_observe == "claude-haiku-5-5"


def test_palier_du_jure_vient_de_l_organe(monkeypatch):
    pe = W._organe_palier()
    monkeypatch.setattr(pe, "resoudre", lambda s, t, **k: {"modele": "M-%s-%s" % (s, t), "effort": "low"})
    assert W._palier_jure("gemini_cli", "S") == ("M-agy-S", "low")
    assert W._palier_jure("claude_cli", "M") == ("M-claude-M", "low")
    assert W._palier_jure("cohere", "S") == (None, None)  # pas de palier connu : rien d'invente


def test_organe_palier_joignable_hors_tools(monkeypatch):
    # rejeu v22 (job_2ddf240b823a) : « palier claude/M refuse : No module named 'forge_task_executor' » -- resoudre
    # importe forge_task_executor (tools/), absent du sys.path d'un job : le jure Claude partait sans palier (opus)
    import sys
    from pathlib import Path
    tools = str(Path(W.__file__).resolve().parents[1] / "tools")
    monkeypatch.setattr(sys, "path", [p for p in sys.path if Path(p or ".").resolve() != Path(tools).resolve()])
    W._organe_palier()
    assert any(Path(p or ".").resolve() == Path(tools).resolve() for p in sys.path)


def test_redaction_par_grand_modele_choisi_au_palier_L(monkeypatch, tmp_path):
    # decision owner 06/12 (fiche v22 : « Re-rediger par un grand modele ») : la redaction peut etre confiee
    # EXPLICITEMENT a Claude/AGY, en taille L (palier de redaction) ; sans choix, la chaine gratuite reste le defaut
    vus = []
    monkeypatch.setattr(W, "_llm_grand_modele", lambda p, **k: vus.append(k) or "ok")
    monkeypatch.setattr(W, "candidat_depuis_brouillon", lambda br, **k: k["llm_fn"]("p") and {"statut": "CANDIDAT"})
    br = tmp_path / "b.md"
    br.write_text("x", encoding="utf-8")
    W.candidat_cli(br, redacteurs=("claude_cli", "gemini_cli"))
    W.candidat_cli(br)
    assert vus[0]["fournisseurs"] == ("claude_cli", "gemini_cli") and vus[0]["taille"] == "L", vus[0]
    # 06/12 ~21 h 15 (decision owner « Palier L par defaut » ; 21/30 candidats ecrits par un PETIT modele) : sans choix,
    # Claude puis AGY au palier L, la chaine gratuite seulement en repli
    assert vus[1]["fournisseurs"][:2] == ("claude_cli", "gemini_cli") and vus[1]["taille"] == "L", vus[1]
    assert vus[1]["fournisseurs"][2:] == tuple(W._GRANDS_REDACTION), vus[1]


def test_jure_recoit_le_palier_et_trace_la_source(monkeypatch):
    vus = {}

    async def _ask(f, prompt, **kw):
        vus.update(kw, f=f)
        return {"ok": True, "text": "[]", "model": "claude-opus-4-8", "modele_servi": "claude-haiku-5-5",
                "modele_source": "OBSERVE"}
    monkeypatch.setattr(W, "_palier_jure", lambda f, t: ("claude-haiku-5-5", "low") if t == "S" else (None, None))
    monkeypatch.setattr(fap, "ask", _ask)
    m = {}
    W._llm_grand_modele("p", fournisseurs=("claude_cli",), taille="S", meta=m)
    assert vus["model"] == "claude-haiku-5-5" and vus["effort"] == "low", vus
    assert m["modele_servi"] == "claude-haiku-5-5" and m["modele_source"] == "OBSERVE", m
