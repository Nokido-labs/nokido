"""NR 02/12 : un appel servi par l'echange RFC 8693 DIT sa voie (`_src_courante` = "echange_rfc8693").

Constat (job_2475aecb49bc) : `task:status` servi par jeton echange laissait la voie VIDE, seul le repli statique se
disait -- la preuve positive de l'echange ne pouvait se lire que par un silence. Un silence ne prouve rien."""
import logging

try:
    from nokido_agent.app import forge_hub_client as HC
except ImportError:  # pragma: no cover
    from app import forge_hub_client as HC


class _Rep:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return b'{"ok": true}'


def _client(monkeypatch, echange):
    c = HC.HubClient.__new__(HC.HubClient)
    c.base_url, c.timeout, c.agent = "http://127.0.0.1:1", 1, "ORGANE_TEST"
    c.token, c.token_src, c._token_explicite = "", "echange_job", False
    c._src_courante, c._echange_job, c._jeton_sujet_present = "", True, False
    c.derniere_erreur, c._derniere_panne = "", ""
    monkeypatch.setattr(c, "_entetes_echange", lambda url, body: dict(echange) if echange else None)
    monkeypatch.setattr(c, "_jeton_courant", lambda: ("statique", "coffre:FORGE_TOKEN_ORGANE_TEST"))
    monkeypatch.setattr(HC, "_jeton_sujet", lambda: "")
    monkeypatch.setattr(HC.urllib.request, "urlopen", lambda req, timeout=None: _Rep())
    return c


def test_appel_echange_dit_sa_voie(monkeypatch):
    c = _client(monkeypatch, {"Authorization": "DPoP a", "DPoP": "p"})
    assert c._req("POST", "/mcp", {"method": "tools/call", "params": {"name": "task"}}) == {"ok": True}
    assert c._src_courante == "echange_rfc8693"


def test_appel_statique_garde_sa_voie(monkeypatch):
    c = _client(monkeypatch, None)
    assert c._req("POST", "/mcp", {"method": "tools/call", "params": {"name": "rag"}}) == {"ok": True}
    assert c._src_courante == "coffre:FORGE_TOKEN_ORGANE_TEST"


def test_bascule_statique_vers_echange_journalisee(monkeypatch, caplog):
    c = _client(monkeypatch, None)
    c._req("POST", "/mcp", {"method": "tools/call", "params": {"name": "rag"}})
    monkeypatch.setattr(c, "_entetes_echange", lambda url, body: {"Authorization": "DPoP a", "DPoP": "p"})
    with caplog.at_level(logging.INFO):
        c._req("POST", "/mcp", {"method": "tools/call", "params": {"name": "task"}})
    assert any("coffre:FORGE_TOKEN_ORGANE_TEST -> echange_rfc8693" in r.getMessage() for r in caplog.records)
