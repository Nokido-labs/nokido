"""NR audit Cloudflare 18/12, F-3d49f19e02 (primitive, confirme sur alpha) : verifier_enveloppe commitait toujours,
coupant la transaction d'un appelant ecrire_message(valider=False). Sous valider=False, aucun commit ; par defaut, commit."""
import sqlite3
import sys
import types

try:
    from nokido_agent.app import forge_m2m_protocol as P
except ImportError:  # pragma: no cover
    import forge_m2m_protocol as P

PAYLOAD = {"intent": "OK_DONE", "pointer_ref": "a"}


class _Conn:
    def __init__(self):
        self.c = sqlite3.connect(":memory:")
        self.commits = 0

    def execute(self, *a):
        return self.c.execute(*a)

    def commit(self):
        self.commits += 1
        self.c.commit()


def _claims():
    c = {k: "x" for k in P._CLAIMS_ENVELOPPE}
    c.update(iss="claude", aud="gemini", iat=1000, exp=1060, jti="jti-1",
             content_fingerprint=P.empreinte_payload(PAYLOAD))
    return c


def _verifier(monkeypatch, **kw):
    faux = types.SimpleNamespace(verifier_jws=lambda jeton, jwks, typ_attendu=None: (_claims(), None))
    monkeypatch.setitem(sys.modules, "forge_signature_hub", faux)
    conn = _Conn()
    v = P.verifier_enveloppe("jws", payload=PAYLOAD, from_agent="claude", to_agent="gemini", conn=conn,
                             maintenant=1010, jwks={"keys": []}, **kw)
    return v, conn


def test_valider_false_ne_commite_pas(monkeypatch):
    v, conn = _verifier(monkeypatch, valider=False)
    assert v["ok"] is True and conn.commits == 0


def test_defaut_commite_le_jti(monkeypatch):
    v, conn = _verifier(monkeypatch)
    assert v["ok"] is True and conn.commits == 1
