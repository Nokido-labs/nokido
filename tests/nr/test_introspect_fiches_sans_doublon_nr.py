"""Mesure 16/12 (hub pid 19616, question des stubs) : introspect servait 3 fiches memory:* EN DOUBLE. find_fiches rend
un fragment par chunk ; le dedoublonnage par source ne se faisait qu'entre la passe « termes » et la passe « tiges »,
jamais a l'interieur d'une passe."""
from nokido_agent.app import forge_introspect, forge_keeper_base


def test_une_fiche_n_est_servie_qu_une_fois(monkeypatch):
    def faux(pattern, limit=4, plafond_s=None):
        return [{"source": "memory:a", "text": "1"}, {"source": "memory:a", "text": "2"},
                {"source": "memory:b", "text": "3"}]
    monkeypatch.setattr(forge_keeper_base, "find_fiches", faux)
    monkeypatch.setattr(forge_introspect, "_dossier_fiches", lambda: None)  # GRC-006 : pas le vrai dossier memoire
    res = forge_introspect._fiches_memory("question grille cognitive", [], graines=["app/forge_x.py"])
    sources = [f["source"] for f in res]
    assert sources == ["memory:a", "memory:b"], sources


def test_deux_fiches_distinctes_restent_deux(monkeypatch):
    monkeypatch.setattr(forge_keeper_base, "find_fiches",
                        lambda pattern, limit=4, plafond_s=None: [{"source": "memory:a"}, {"source": "memory:b"}])
    res = forge_introspect._fiches_memory("question grille", [])
    assert [f["source"] for f in res] == ["memory:a", "memory:b"]
