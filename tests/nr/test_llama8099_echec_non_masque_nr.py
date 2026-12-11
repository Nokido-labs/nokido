"""NR : un echec de :8099 rend None avec sa vraie cause, meme si le reveil (declare_embed_wanted) leve.

Mesure 17/11 (job_4b05c3a3cf82, job_5dd0337587d8) : :8099 tombait (ConnectionResetError 10054 puis
HTTP 503) ; l'`except` de `_llama8099_call` appelait `declare_embed_wanted()`, qui levait une
ValueError -- l'appelant ne voyait que « llama8099:ValueError », la cause reelle etait masquee.
"""

from nokido_agent.app import forge_embed_router as fer


def test_reveil_qui_leve_ne_masque_pas_l_echec(monkeypatch):
    def _tombe(texts, timeout):
        raise ConnectionResetError(10054, "connexion fermee par l'hote distant")

    def _reveil_casse(*a, **k):
        raise ValueError("battement de campagne illisible")

    monkeypatch.setattr(fer, "_role_embed_local_autorise", lambda: True)
    monkeypatch.setattr(fer, "_post_embeddings_8099", _tombe)
    monkeypatch.setattr(fer, "declare_embed_wanted", _reveil_casse)
    assert fer._llama8099_call(["un texte"]) is None
