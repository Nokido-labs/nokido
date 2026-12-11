# -*- coding: utf-8 -*-
"""NR -- 24/11 modeles.en_traitement_n lit les /slots de TOUS les llama-server connus, pas le seul :8091.

Mesure (job_222626ca6a7f) : _URL_SLOTS vide en production, _url_slots() visait :8091 (coder eteint) -> canal absent,
alors que :8099 (embedder) repond avec is_processing. Contrat : sans URL imposee, on lit :8091 ET :8099 ; les slots
des serveurs qui repondent s'additionnent ; ABSENT seulement si aucun ne repond.
"""
import importlib.util
import io
import json
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _module(monkeypatch, reponses):
    spec = importlib.util.spec_from_file_location("vitals_slots_nr", ROOT / "app" / "forge_vitals_channels.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    monkeypatch.setattr(m, "_URL_SLOTS", "")
    monkeypatch.delenv("LLAMACPP_URL", raising=False)
    monkeypatch.delenv("LLAMACPP_PORT", raising=False)

    def _urlopen(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        for port, slots in reponses.items():
            if (":%d/" % port) in url:
                return io.BytesIO(json.dumps(slots).encode("utf-8"))
        raise urllib.error.URLError("refuse")

    class _Ctx(io.BytesIO):
        pass

    def _ouvrir(req, timeout=None):
        b = _urlopen(req, timeout)
        c = _Ctx(b.getvalue())
        c.__enter__ = lambda s=c: s
        return c

    monkeypatch.setattr(urllib.request, "urlopen", _ouvrir)
    return m


def test_embedder_seul_vivant_compte(monkeypatch):
    m = _module(monkeypatch, {8099: [{"is_processing": True}, {"is_processing": False}]})
    vals, _note = m.grp_modeles({})
    assert vals.get("mdtrt") == 1.0


def test_deux_serveurs_additionnes(monkeypatch):
    m = _module(monkeypatch, {8091: [{"is_processing": True}], 8099: [{"is_processing": True}]})
    vals, _note = m.grp_modeles({})
    assert vals.get("mdtrt") == 2.0


def test_port_impose_par_env_n_exclut_pas_l_embedder(monkeypatch):
    m = _module(monkeypatch, {8099: [{"is_processing": True}]})
    monkeypatch.setenv("LLAMACPP_PORT", "8091")  # cas reel du hub (journal 17:05:39 : seul 8091 tente)
    vals, _note = m.grp_modeles({})
    assert vals.get("mdtrt") == 1.0


def test_aucun_serveur_la_panne_est_dite(monkeypatch, caplog):
    m = _module(monkeypatch, {})
    with caplog.at_level("WARNING"):
        m.grp_modeles({})
    assert any("slots" in r.getMessage() for r in caplog.records), "le hub ne produisait pas mdtrt sans le dire"


def test_aucun_serveur_canal_absent(monkeypatch):
    m = _module(monkeypatch, {})
    vals, _note = m.grp_modeles({})
    assert "mdtrt" not in vals
