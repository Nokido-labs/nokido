"""NR -- une cible de veille AJOUTEE (aucune empreinte precedente) est ingeree une premiere fois.

17/11 : mistral_docs etait suivie depuis le 17/10 et ABSENTE du RAG (inventaire job_906a53a30500) : seule une
empreinte DIFFERENTE declenchait la reingestion, une doc jamais vue ne declenchait rien. Chemin reel :
changement_doc -> domaines_a_reingerer, tels que main() les enchaine.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _w():
    spec = importlib.util.spec_from_file_location("nr_veille_doc_nouvelle", ROOT / "tools/forge_cli_version_watch.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_doc_jamais_vue_declenche_sa_premiere_ingestion():
    w = _w()
    ligne = w.changement_doc("mistral_vibe", {}, {"sha256": "abc", "pages": 550})
    assert ligne and "DOC nouvelle" in ligne
    assert ("mistral_vibe", "https://docs.mistral.ai/llms.txt", "mistral_docs") in w.domaines_a_reingerer([ligne])


def test_doc_inchangee_ne_declenche_rien_et_changee_declenche():
    w = _w()
    assert w.changement_doc("qdrant", {"sha256": "x"}, {"sha256": "x"}) is None
    assert "DOC changee" in w.changement_doc("qdrant", {"sha256": "x"}, {"sha256": "y"})


def test_les_constituants_de_l_inventaire_sont_suivis():
    domaines = {d for _c, _e, _u, d in _w().CIBLES if d}
    for d in ("gemini_docs", "mistral_docs", "github_docs", "gitlab_docs", "tavily_docs", "tailscale_docs", "opencode_docs"):
        assert d in domaines, d
