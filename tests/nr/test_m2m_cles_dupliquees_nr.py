"""NR audit Cloudflare 18/12, F-e1796b0d6b (primitive, controle Mammouth check-003) : sous enveloppe, un payload a cles
dupliquees (signe sur l'objet parse, persiste brut) n'est plus tenu pour valide."""
import sqlite3

try:
    from nokido_agent.app import forge_m2m_protocol as P
except ImportError:  # pragma: no cover
    import forge_m2m_protocol as P

DOUBLON = '{"intent": "OK_DONE", "pointer_ref": "a", "pointer_ref": "b"}'


def _conn():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE agent_messages (id TEXT PRIMARY KEY, from_agent TEXT, to_agent TEXT, correlation_id TEXT,"
              " method TEXT, payload TEXT, result TEXT, status TEXT, created_at TEXT, enveloppe TEXT)")
    return c


def _ecrire(c, payload, mode, enveloppe="jws.factice.x"):
    return P.ecrire_message(c, id="m1", from_agent="claude", to_agent="gemini", method="notify", payload=payload,
                            enveloppe=enveloppe, mode=mode, maintenant=1.0)


def test_cles_dupliquees_sous_enveloppe_refusees_en_mode_error():
    c = _conn()
    r = _ecrire(c, DOUBLON, "error")
    assert r["ecrit"] is False and r["verdict"] == "M2M_CLES_DUPLIQUEES"


def test_cles_dupliquees_en_observe_ecrites_sans_enveloppe():
    c = _conn()
    r = _ecrire(c, DOUBLON, "observe")
    assert r["verdict"] == "M2M_CLES_DUPLIQUEES"
    assert c.execute("SELECT enveloppe FROM agent_messages").fetchone()[0] is None


def test_payload_sain_passe_par_la_verification_d_enveloppe(monkeypatch):
    vus = []
    monkeypatch.setattr(P, "verifier_enveloppe", lambda env, **kw: vus.append(kw["payload"]) or {"ok": True})
    r = _ecrire(_conn(), '{"intent": "OK_DONE", "pointer_ref": "a"}', "error")
    assert r["verdict"] == "OK" and vus == [{"intent": "OK_DONE", "pointer_ref": "a"}]
