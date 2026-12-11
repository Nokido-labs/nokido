"""NR 06/12 (5e critique ChatGPT, item 5 : CITED_IN_ANSWER n'a jamais d'emetteur pour une fiche H:).

reutilisation_fiches (forge_watch_agent) range une fiche CITED_IN_ANSWER quand le journal d'usage porte une citation
(forge_rag_usage_signal.marquer_cite) dont le chunk_id contient la cle docs_veilles_<fiche>_md ; les ids fiche_h_*
de H: la portent (forge_veille_index_e._cle_fiche). Mais la seule reponse dont le hub voit le texte -- `ask` -- ne
recevait que des morceaux de V: (_get_rag_context) : une fiche H: n'etait jamais SERVIE a ask, donc jamais citable.
L'outil `rag` sert bien H:, mais la reponse finale s'ecrit cote client, hors de vue.
"""
from __future__ import annotations

import asyncio

from nokido_agent.app import forge_agent_proxy as P
from nokido_agent.app import forge_rag_usage_signal as S
from nokido_agent.tools import forge_veille_index_e as VX

FICHE_ID = "fiche_h_docs_veilles_fiche_torpeur_md_p0_abc123def456"
TEXTE_FICHE = ("la torpeur journaliere abaisse le metabolisme de base par une depression metabolique active "
               "avant toute chute de temperature corporelle")


class _Rag:
    async def search(self, query, k=3, reorder_mid=True):
        return [{"id": "v_1", "source": "web:exemple", "content": "un morceau de V: sans rapport", "domain": "x"}]


def _preparer(monkeypatch, notes, cites):
    import nokido_agent.app.forge_app_context as ctx
    import nokido_agent.app.forge_epistemic_retrieve as er
    monkeypatch.setenv("NOKIDO_RAG_SIGNAL", "1")
    monkeypatch.setenv("NOKIDO_RAG_FICHES_H", "1")
    monkeypatch.setattr(ctx, "get_rag", lambda: _Rag())
    monkeypatch.setattr(er, "qualifier_resultats", lambda r: {"retenus": r})
    monkeypatch.setattr(VX, "chercher_fiches", lambda q, **kw: {
        "etat": "MESUREE", "dense": "NON_DEMANDE",
        "resultats": [{"id": FICHE_ID, "fiche": "fiche_torpeur.md", "part": 0, "extrait": TEXTE_FICHE}]})
    monkeypatch.setattr(S, "noter", lambda req, ids, **kw: notes.append(list(ids)) or {"id": "rid_nr"})
    monkeypatch.setattr(S, "marquer_cite", lambda rid, cid, par="": cites.append((rid, cid)) or {"ok": True})


def test_ask_sert_et_note_les_fiches_h(monkeypatch):
    notes, cites = [], []
    _preparer(monkeypatch, notes, cites)
    texte = asyncio.run(P._get_rag_context("torpeur metabolisme"))
    assert "depression metabolique active" in texte, texte
    assert notes and FICHE_ID in notes[-1], notes


def test_une_reponse_qui_reprend_la_fiche_h_la_marque_citee(monkeypatch):
    notes, cites = [], []
    _preparer(monkeypatch, notes, cites)

    async def _tour():
        await P._get_rag_context("torpeur metabolisme")
        P._citer_reponse("Selon la veille, la torpeur journaliere abaisse le metabolisme de base par une "
                         "depression metabolique active.", "nr")

    asyncio.run(_tour())
    assert ("rid_nr", FICHE_ID) in cites, cites
