# -*- coding: utf-8 -*-
"""NR 05/12 soir (owner « MCP d'abord, puis tout ») : digerer UNE veille precise sans reprendre le rattrapage des 191.
L'organe n'avait aucun geste « candidat d'un brouillon » : `candidat_cli(brouillon, fiche)` (CLI --candidat) redige
par GRAND modele (owner 05/12 : redaction = grand modele gratuit d'abord, jamais un petit local), ecrit en zone
candidats et ne promeut PAS (la promotion reste --promouvoir, jury compris)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from nokido_agent.app import forge_watch_agent as W  # noqa: E402


def test_candidat_cli_redige_par_grand_modele_sans_promouvoir(monkeypatch):
    vus = {}

    def _grand(prompt, *, fournisseurs, **k):
        vus["fournisseurs"] = tuple(fournisseurs)
        return "corps"

    def _candidat(br, *, llm_fn=None, fiche=None, **k):
        vus["br"], vus["fiche"] = str(br), fiche
        vus["sortie"] = llm_fn("prompt", timeout=10)
        return {"statut": "CANDIDAT", "candidat": "docs/veilles/candidats/x.md"}

    monkeypatch.setattr(W, "_llm_grand_modele", _grand)
    monkeypatch.setattr(W, "candidat_depuis_brouillon", _candidat)
    monkeypatch.setattr(W, "promouvoir_candidat", lambda *a, **k: (_ for _ in ()).throw(AssertionError("promu")))
    r = W.candidat_cli("docs/veilles/brouillons/b.md", fiche="fiche_mcp_2026-12-05.md")
    assert r["statut"] == "CANDIDAT"
    assert vus["fournisseurs"] == tuple(W._REDACTION_DEFAUT) and vus["sortie"] == "corps"  # palier L, owner 06/12
    assert vus["fiche"] == "fiche_mcp_2026-12-05.md"
    # 05/12 soir : trusted_script ne tourne pas depuis la racine -> « brouillon introuvable » ; relatif = au depot
    assert Path(vus["br"]).is_absolute() and vus["br"].replace("\\", "/").endswith("docs/veilles/brouillons/b.md")
