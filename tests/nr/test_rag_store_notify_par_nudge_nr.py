# -*- coding: utf-8 -*-
"""NR cartographie ZMQ P1 (db20b6736), ecart 5 : QdrantStore._notify_brain ouvrait un PUSH brut vers :5557 sans
verifier l'ecouteur (un PUSH vers un port ferme est ACCEPTE sans erreur), ni la politique (:5557 retire), et sans
fermer le socket. Il passe desormais par forge_nudge_embed.nudge_embed, qui porte ces controles une seule fois."""
import sys
import types

from nokido_agent.app import forge_nudge_embed
from nokido_agent.app import forge_rag_store


def _store():
    s = forge_rag_store.QdrantStore.__new__(forge_rag_store.QdrantStore)

    class _Cfg:
        collection = "nr_collection"

    s.config = _Cfg()
    return s


def test_notify_delegue_a_nudge_embed(monkeypatch):
    appels = []
    monkeypatch.setattr(forge_nudge_embed, "nudge_embed",
                        lambda **kw: appels.append(kw) or {"delivre": False, "etat": "desactive_par_politique"})
    _store()._notify_brain(7)
    assert len(appels) == 1
    kw = appels[0]
    assert kw["port"] == 5557 and kw["source"] == "forge_rag_store"
    assert kw["payload"]["event"] == "rag_upsert" and kw["payload"]["count"] == 7
    assert kw["payload"]["collection"] == "nr_collection"


def test_aucun_socket_brut_dans_notify(monkeypatch):
    zmq_appels = []
    nudge_appels = []

    class _FakeContext:
        def __init__(self):
            zmq_appels.append("Context")

        def socket(self, kind):
            zmq_appels.append(("socket", kind))
            raise AssertionError("socket brut interdit")

    monkeypatch.setitem(sys.modules, "zmq", types.SimpleNamespace(PUSH=1, Context=_FakeContext))
    monkeypatch.setattr(forge_nudge_embed, "nudge_embed",
                        lambda **kw: nudge_appels.append(kw) or {"delivre": False, "etat": "ok"})
    _store()._notify_brain(5)
    assert zmq_appels == []
    assert len(nudge_appels) == 1


def test_echec_du_nudge_ne_casse_pas_l_upsert(monkeypatch):
    def _leve(**kw):
        raise RuntimeError("nudge en panne")

    monkeypatch.setattr(forge_nudge_embed, "nudge_embed", _leve)
    _store()._notify_brain(1)  # ne doit pas lever
