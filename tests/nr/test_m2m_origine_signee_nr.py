"""NR -- origine signee des messages M2M (spec docs/gouvernance/SPEC_M2M_ORIGINE_SIGNEE_2026-12-16.md).

Lot 2 du noyau de confiance (analyse owner 16/12, P0). Contrat :
- `signer_enveloppe` : JWS compact ES256, typ `nokido-m2m+jwt`, claims iss, aud, iat, exp, jti, instance_id,
  generation, content_fingerprint (SHA-256 hex COMPLET des octets RFC 8785 du payload) -- IDN-M2M-001/002/004 ;
- `verifier_enveloppe` : verifie AVANT persistance ; chaque refus porte un code M2M_ERR_* distinct ;
  cles = forge_agent_keys.cles_acceptees(iss) (liste blanche : revoque = aucune cle) -- IDN-M2M-003/005..008 ;
- anti-rejeu : jti persiste en base (table m2m_jti), survit a une nouvelle connexion -- IDN-M2M-006.
Reutilise forge_signature_hub (emettre_jws / verifier_jws) : aucune crypto recopiee.
"""
from __future__ import annotations

import sqlite3

import pytest

from nokido_agent.app import forge_m2m_protocol as m2m
from nokido_agent.app import forge_signature_hub as fsh

T0 = 1_800_000_000


def _signataire(nom="a"):
    coffre: dict = {}
    return fsh._signataire_logiciel("nr_m2m_" + nom, coffre.get, coffre.__setitem__)


@pytest.fixture()
def base(tmp_path):
    chemin = tmp_path / "m.db"
    c = sqlite3.connect(str(chemin))
    yield chemin, c
    c.close()


def _jwks(s):
    return {s.kid: s.jwk_publique()}


def _signe(s, payload=None, iss="agt_claude", aud="agt_gemini", t=T0, **k):
    return m2m.signer_enveloppe(payload={"x": 1, "y": [1, 2]} if payload is None else payload, iss=iss, aud=aud,
                                instance_id="inst-1", generation=1, signataire=s, maintenant=t, **k)


def _verifie(jeton, c, s=None, payload=None, frm="agt_claude", to="agt_gemini", t=T0 + 1, jwks=None):
    return m2m.verifier_enveloppe(jeton, payload={"x": 1, "y": [1, 2]} if payload is None else payload,
                                  from_agent=frm, to_agent=to, conn=c, maintenant=t,
                                  jwks=jwks if jwks is not None else _jwks(s))


# ---- positifs ----

def test_message_signe_valide_accepte(base):
    _, c = base
    s = _signataire()
    v = _verifie(_signe(s), c, s)
    assert v["ok"] is True and v["code"] is None
    assert v["claims"]["iss"] == "agt_claude" and v["claims"]["aud"] == "agt_gemini"
    for cle in ("iat", "exp", "jti", "instance_id", "generation", "content_fingerprint"):
        assert cle in v["claims"], cle


def test_empreinte_rfc8785_stable_et_complete():
    a = m2m.empreinte_payload({"b": 1, "a": [1, {"d": 2, "c": 3}]})
    b = m2m.empreinte_payload({"a": [1, {"c": 3, "d": 2}], "b": 1})
    assert a == b and len(a) == 64  # SHA-256 hex non tronque
    assert m2m.empreinte_payload({"b": 2, "a": [1, {"c": 3, "d": 2}]}) != a


def test_deux_jti_distincts_deux_acceptations(base):
    _, c = base
    s = _signataire()
    assert _verifie(_signe(s), c, s)["ok"] and _verifie(_signe(s), c, s)["ok"]


# ---- negatifs (chacun un code distinct) ----

def test_signature_d_un_autre_agent_refusee(base):
    _, c = base
    s, intrus = _signataire("a"), _signataire("b")
    v = _verifie(_signe(intrus), c, jwks=_jwks(s))
    assert v["ok"] is False and v["code"] == "M2M_ERR_SIGNATURE"


def test_signature_alteree_refusee(base):
    _, c = base
    s = _signataire()
    e, ch, sig = _signe(s).split(".")
    sig = ("A" if sig[0] != "A" else "B") + sig[1:]
    v = _verifie(".".join((e, ch, sig)), c, s)
    assert v["ok"] is False and v["code"] == "M2M_ERR_SIGNATURE"


def test_payload_altere_refuse(base):
    _, c = base
    s = _signataire()
    v = _verifie(_signe(s), c, s, payload={"x": 2, "y": [1, 2]})
    assert v["ok"] is False and v["code"] == "M2M_ERR_EMPREINTE"


def test_rejeu_refuse_meme_apres_nouvelle_connexion(base):
    chemin, c = base
    s = _signataire()
    j = _signe(s)
    assert _verifie(j, c, s)["ok"]
    assert _verifie(j, c, s)["code"] == "M2M_ERR_REJEU"
    c2 = sqlite3.connect(str(chemin))
    try:
        assert _verifie(j, c2, s)["code"] == "M2M_ERR_REJEU"
    finally:
        c2.close()


def test_mauvais_destinataire_refuse(base):
    _, c = base
    s = _signataire()
    v = _verifie(_signe(s), c, s, to="agt_codex")
    assert v["ok"] is False and v["code"] == "M2M_ERR_DESTINATAIRE"


def test_emetteur_usurpe_refuse(base):
    _, c = base
    s = _signataire()
    v = _verifie(_signe(s), c, s, frm="agt_gemini", to="agt_gemini")
    assert v["ok"] is False and v["code"] == "M2M_ERR_EMETTEUR"


def test_expire_refuse(base):
    _, c = base
    s = _signataire()
    v = _verifie(_signe(s), c, s, t=T0 + m2m.ENVELOPPE_TTL_MAX_S + m2m.MARGE_HORLOGE_S + 1)
    assert v["ok"] is False and v["code"] == "M2M_ERR_EXPIRE"


def test_iat_futur_refuse(base):
    _, c = base
    s = _signataire()
    v = _verifie(_signe(s, t=T0 + 10_000), c, s, t=T0)
    assert v["ok"] is False and v["code"] == "M2M_ERR_IAT_FUTUR"


def test_ttl_trop_long_refuse(base):
    _, c = base
    s = _signataire()
    v = _verifie(_signe(s, ttl_s=m2m.ENVELOPPE_TTL_MAX_S * 10), c, s)
    assert v["ok"] is False and v["code"] == "M2M_ERR_TTL"


def test_jeton_mal_forme_refuse(base):
    _, c = base
    s = _signataire()
    v = _verifie("pas.un.jws", c, s)
    assert v["ok"] is False and v["code"] in ("M2M_ERR_SIGNATURE", "M2M_ERR_ENVELOPPE")


def test_typ_d_un_autre_usage_refuse(base):
    """Un jeton d'acces at+jwt de la meme cle ne passe jamais pour un message M2M (RFC 8725 §3.11)."""
    _, c = base
    s = _signataire()
    jeton = fsh.emettre_jws({"iss": "agt_claude"}, s, typ="at+jwt")
    v = _verifie(jeton, c, s)
    assert v["ok"] is False and v["code"] == "M2M_ERR_SIGNATURE"


# ---- registre de cles : liste blanche, revocation ----

def test_cles_lues_au_registre_et_revocation(base, monkeypatch):
    from nokido_agent.app import forge_agent_keys as fak
    _, c = base
    s = _signataire()
    actives = {"agt_claude": [{"jkt": s.kid, "public_key": s.jwk_publique(), "status": "ACTIVE"}]}
    monkeypatch.setattr(fak, "cles_acceptees", lambda agent_id: list(actives.get(agent_id, [])))
    j1, j2 = _signe(s), _signe(s)
    assert m2m.verifier_enveloppe(j1, payload={"x": 1, "y": [1, 2]}, from_agent="agt_claude",
                                  to_agent="agt_gemini", conn=c, maintenant=T0 + 1)["ok"]
    actives["agt_claude"] = []  # revoque : cles_acceptees ne rend plus rien
    v = m2m.verifier_enveloppe(j2, payload={"x": 1, "y": [1, 2]}, from_agent="agt_claude",
                               to_agent="agt_gemini", conn=c, maintenant=T0 + 1)
    assert v["ok"] is False and v["code"] == "M2M_ERR_CLE_INCONNUE_OU_REVOQUEE"


def test_verificateur_en_panne_refuse(base, monkeypatch):
    """Fail-closed : une exception du verificateur ne vaut jamais acceptation (IDN-M2M-011)."""
    _, c = base
    s = _signataire()

    def boom(*a, **k):
        raise RuntimeError("panne")

    monkeypatch.setattr(fsh, "verifier_jws", boom)
    v = _verifie(_signe(s), c, s)
    assert v["ok"] is False and v["code"] == "M2M_ERR_VERIFICATEUR"
