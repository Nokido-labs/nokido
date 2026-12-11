# -*- coding: utf-8 -*-
"""Non-regression -- deux replis fail-OPEN releves par l'audit du partage owner (08/12), mesures dans
le code vivant (job_72fff8c21898) puis fermes :

F2 -- `forge_pty_widget._ring_allowed` autorisait le PTY quand le RBAC etait illisible
      (`return True, "rbac unavailable"`). Un PTY est une execution de code : UNKNOWN != OUI.
F5 -- `forge_user_layer._enc_secret` stockait le secret EN CLAIR (`PLAIN:`) quand le chiffrement
      manquait. Il refuse desormais ; la LECTURE des anciens blobs `PLAIN:` reste possible.

Les deux pannes sont simulees en masquant le module importe (sys.modules[...] = None -> ImportError),
le chemin reel de l'exception.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

FPW = pytest.importorskip("forge_pty_widget")
FUL = pytest.importorskip("forge_user_layer")


def test_pty_rbac_illisible_refuse(monkeypatch):
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_rbac_mapping", None)
    ok, raison = FPW._ring_allowed("usr_quelconque")
    assert ok is False
    assert "fail-closed" in raison


def test_secret_sans_chiffrement_refuse(monkeypatch):
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_encrypt", None)
    with pytest.raises(RuntimeError, match="fail-closed"):
        FUL._enc_secret("valeur-de-test")


def test_ancien_blob_plain_reste_lisible():
    assert FUL._dec_secret(b"PLAIN:abc") == "abc"


# F4 -- SNMP : plus de communaute `public` en dur ; sans communaute au coffre, la sonde s'abstient.
def test_snmp_sans_communaute_au_coffre_s_abstient(monkeypatch):
    fn = pytest.importorskip("forge_network")
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_secrets", None)
    monkeypatch.setitem(sys.modules, "forge_secrets", None)
    assert fn._snmp_community() is None


def test_aucune_communaute_public_en_dur():
    texte = (ROOT / "app" / "forge_network.py").read_text(encoding="utf-8")
    assert 'CommunityData("public")' not in texte


# F4 -- @scan : aucun scan actif sur une plage supposee.
def test_scan_sans_sous_reseau_ne_scanne_pas(monkeypatch):
    import asyncio

    fdn = pytest.importorskip("forge_dispatch_network")
    ecrit = []

    class _Chat:
        def write(self, t):
            ecrit.append(t)

    class _App:
        def _chat_log(self):
            return _Chat()

    lances = []
    monkeypatch.setattr(fdn.asyncio, "create_task", lambda c: lances.append(c))
    assert asyncio.run(fdn.handle_scan(_App(), "  ")) is None
    assert lances == []
    assert any("explicite" in t for t in ecrit)


# F6 -- la memoire cowork (agent_id partage entre projets) rappelle dans la session du projet seulement.
def test_compose_context_transmet_session_filter():
    fma = pytest.importorskip("forge_memory_archival")
    cls = next(c for c in vars(fma).values() if isinstance(c, type) and hasattr(c, "compose_context"))
    vus = []

    class _Moi:
        main_buffer = []

        def get_core(self):
            return {}

        def recall(self, q, top_k=5, session_filter=False):
            vus.append(session_filter)
            return []

    cls.compose_context(_Moi(), recall_query="x", session_filter=True)
    cls.compose_context(_Moi(), recall_query="x")
    assert vus == [True, False]


def test_cowork_demande_le_filtre_de_session(monkeypatch):
    fc = pytest.importorskip("forge_cowork")
    vus = {}

    class _Mem:
        def compose_context(self, **kw):
            vus.update(kw)
            return ""

        def remember(self, *a, **k):
            pass

    monkeypatch.setattr(fc, "_cowork_memory", lambda pid: _Mem())
    monkeypatch.setattr(fc, "checkpoint", lambda pid, task, content: {"ast_ok": True})
    monkeypatch.setattr(fc, "_digest", lambda pid, cp: None)
    fc.run_task({"id": "p1", "goal": "g"}, {"id": "t1", "description": "d"}, llm=lambda t: "ok")
    assert vus.get("session_filter") is True
