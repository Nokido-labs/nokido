"""NR SEC-COF-020 : NokidoRSSWatcher sans repli sur le credential statique FORGE_TOKEN_*."""

import io
import json
import urllib.request

import pytest

from nokido_agent.app import forge_agent_credential as AC
from nokido_agent.app import forge_hub_client as HC
from nokido_agent.app import forge_rss_watcher as R
from nokido_agent.app import forge_secrets as FS


def _interdit(*a, **k):
    raise AssertionError("get_secret ne doit jamais etre appele par _ingest")


def test_pont_a_bail_qui_leve_et_echange_desarme_refuse_sans_lire_coffre(monkeypatch):
    monkeypatch.setattr(HC, "_echange_arme", lambda: False)
    monkeypatch.setattr(FS, "get_secret", _interdit)

    def _pont_ko(_identite):
        raise RuntimeError("pont indisponible")

    monkeypatch.setattr(AC, "jeton_pour", _pont_ko)

    def _urlopen_interdit(*a, **k):
        raise AssertionError("urllib.request.urlopen ne doit pas etre appele sans jeton")

    monkeypatch.setattr(urllib.request, "urlopen", _urlopen_interdit)

    statut, n, detail = R._ingest("texte", "rss:test", "veille", "doc", "auteur", "resume")
    assert statut == R.REJETE
    assert n == 0
    assert "credential absent" in detail


def test_pont_a_bail_vide_refuse_sans_lire_coffre(monkeypatch):
    monkeypatch.setattr(HC, "_echange_arme", lambda: False)
    monkeypatch.setattr(FS, "get_secret", _interdit)
    monkeypatch.setattr(AC, "jeton_pour", lambda _identite: "")

    statut, n, detail = R._ingest("texte", "rss:test", "veille", "doc", "auteur", "resume")
    assert statut == R.REJETE
    assert n == 0
    assert "credential absent" in detail


def test_pont_a_bail_qui_rend_un_jeton_appelle_le_hub_avec_ce_jeton(monkeypatch):
    monkeypatch.setattr(HC, "_echange_arme", lambda: False)
    monkeypatch.setattr(FS, "get_secret", _interdit)
    monkeypatch.setattr(AC, "jeton_pour", lambda _identite: "jeton-bail-test")

    vus = []

    class _FakeResp(io.BytesIO):
        def __init__(self, payload: bytes):
            super().__init__(payload)

    def _fake_urlopen(req, timeout=None):
        vus.append(req.get_header("Authorization"))
        # Format REEL de rag(action=ingest) lu par _verdict_reponse (un JSON invente rendait INCONNU).
        return _FakeResp(json.dumps({"result": {"content": [{"type": "text",
                                                              "text": "ingest OK: 1 chunks -> 1 inseres"}]}}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

    statut, n, _detail = R._ingest("texte", "rss:test", "veille", "doc", "auteur", "resume")
    assert vus == ["Bearer jeton-bail-test"]
    assert statut == R.INSERE
    assert n == 1


def test_voie_d_echange_armee_inchangee(monkeypatch):
    monkeypatch.setenv("NOKIDO_JOB_SUBJECT_TOKEN", "sujet-factice")
    monkeypatch.setenv("NOKIDO_JOB_ID", "job_factice")
    monkeypatch.setattr(HC, "_echange_arme", lambda: True)
    monkeypatch.setattr(AC, "jeton_pour", _interdit)
    monkeypatch.setattr(FS, "get_secret", _interdit)
    vus = []

    def _appel_outil(self, name, args, timeout=None):
        vus.append((self.agent, name, args.get("action")))
        return {"result": {"content": [{"type": "text", "text": "{}"}]}}

    monkeypatch.setattr(HC.HubClient, "appel_outil", _appel_outil)

    verdict = R._ingest("texte", "rss:test", "veille", "doc", "auteur", "resume")
    assert vus == [("RSS_WATCHER", "rag", "ingest")]
    assert isinstance(verdict, tuple) and len(verdict) == 3
