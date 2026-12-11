# -*- coding: utf-8 -*-
"""NR 05/12 soir : 577f25291 (preservation orphelin Codex, 21/11, sans NR) excluait TOUT resultat tiers du regroupement
pour que le marqueur de contenu tiers atteigne la sortie. Le lexical du registre ne passait pas la source -> tout etait
« tiers » -> plus aucune copie fondue (rouge test_rag_lexical_regroupe_identiques_nr). Contrat : on ne fond qu'a
l'interieur d'une MEME classe de confiance -- une copie tierce n'est jamais cachee sous un porteur fiable (ni
l'inverse), et des copies tierces entre elles se fondent sous un porteur tiers, qui garde son marqueur."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from nokido_agent.app import forge_rag_qualify as Q  # noqa: E402
from nokido_agent.app import forge_prompt_guard as G  # noqa: E402


def _fiable(monkeypatch):
    monkeypatch.setattr(G, "est_source_fiable", lambda s: str(s).startswith("app/"))


def test_copies_tierces_se_fondent_entre_elles(monkeypatch):
    _fiable(monkeypatch)
    ch = [{"text": "Page commune", "source": "docset:a"}, {"text": "page  commune", "source": "docset:b"}]
    gardes, fondus = Q.regrouper_textes_identiques([(0, -2.0), (1, -1.0)], ch)
    assert gardes == [(0, -2.0)] and fondus == {0: [1]}


def test_tiers_jamais_cache_sous_un_fiable(monkeypatch):
    _fiable(monkeypatch)
    ch = [{"text": "meme texte", "source": "app/x.py"}, {"text": "meme texte", "source": "docset:a"}]
    gardes, fondus = Q.regrouper_textes_identiques([(0, -2.0), (1, -1.0)], ch)
    assert gardes == [(0, -2.0), (1, -1.0)] and fondus == {}


def test_fiable_jamais_cache_sous_un_tiers(monkeypatch):
    _fiable(monkeypatch)
    ch = [{"text": "meme texte", "source": "docset:a"}, {"text": "meme texte", "source": "app/x.py"}]
    gardes, fondus = Q.regrouper_textes_identiques([(0, -2.0), (1, -1.0)], ch)
    assert gardes == [(0, -2.0), (1, -1.0)] and fondus == {}
