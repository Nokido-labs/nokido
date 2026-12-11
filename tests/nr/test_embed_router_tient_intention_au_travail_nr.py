"""NR 19/11 : un appel REUSSI a l'embedder :8099 entretient l'intention `embed.wanted`.

Mesure : le routeur ne posait `embed.wanted` qu'en cas d'ECHEC (forge_embed_router._embed_llama8099, except). Pendant
un travail reussi l'intention expirait (TTL 900 s) ; la quarantaine GPU du superviseur, qui epargne desormais un organe
dont l'intention est fraiche, aurait donc recommence a endormir l'embedder en plein travail. Un client qui travaille
TIENT l'organe : la pose est bornee par le cooldown de declare_embed_wanted (300 s).
"""
import importlib.util
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]


@pytest.fixture()
def routeur(monkeypatch):
    spec = importlib.util.spec_from_file_location("forge_embed_router_nr_intention", RACINE / "app" / "forge_embed_router.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    poses = []
    monkeypatch.setattr(mod, "declare_embed_wanted", lambda *a, **kw: poses.append(1) or True)
    monkeypatch.setattr(mod, "_limite_8099", lambda: 10 ** 6)
    monkeypatch.setattr(mod, "_borner_textes_8099", lambda textes, limite: textes)
    return mod, poses


def test_appel_reussi_tient_l_intention(routeur):
    mod, poses = routeur
    mod._appel_8099 = lambda chemin, corps, timeout: {"data": [{"embedding": [0.1] * 1024}]}
    d = mod._post_embeddings_8099(["texte"], 1.0)
    assert d["data"][0]["embedding"]
    assert poses == [1], "un appel reussi doit entretenir embed.wanted"


def test_appel_en_echec_ne_passe_pas_par_le_succes(routeur):
    mod, poses = routeur

    def _boom(*a, **kw):
        raise ConnectionError("injoignable")

    mod._appel_8099 = _boom
    with pytest.raises(ConnectionError):
        mod._post_embeddings_8099(["texte"], 1.0)
    assert poses == [], "l'echec garde son propre chemin (_embed_llama8099 pose l'intention)"


def test_une_pose_qui_echoue_ne_casse_pas_l_embedding(routeur, monkeypatch):
    mod, _ = routeur

    def _pose_ko(*a, **kw):
        raise OSError("sandbox illisible")

    monkeypatch.setattr(mod, "declare_embed_wanted", _pose_ko)
    mod._appel_8099 = lambda chemin, corps, timeout: {"data": [{"embedding": [0.2] * 1024}]}
    assert mod._post_embeddings_8099(["texte"], 1.0)["data"][0]["embedding"][0] == 0.2
