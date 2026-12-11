"""NR 24/11 (owner : « Portee dediee », « conforme RFC ») : POST /api/resource/request depuis le bac passe par un jeton
ECHANGE (RFC 8693) lie DPoP (RFC 9449) portant la portee `resource:request`, verifiee par le hub (RFC 6750 §3.1).

Mesure 24/11 : ci_local -> forge_resource_manager.demander_bail -> entetes_organe lisait FORGE_TOKEN_CI_REFERENCE au
coffre et le presentait en Bearer statique, sans portee ; un jeton echange pour `task:status` aurait eu le meme ring 3.
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE))
from app import forge_hub_client as HC  # noqa: E402
from app import forge_oauth_route as OR  # noqa: E402
from app import forge_token_exchange as TX  # noqa: E402


def test_politique_job_porte_resource_request():
    assert "resource:request" in OR.POLITIQUE_DEFAUT["JOB"]["scopes"]


def test_hub_refuse_un_jeton_echange_sans_la_portee():
    jeton = TX.PORTEES_REQUETE.set(["task:status"])
    try:
        assert TX.refus_portee("resource:request") == "insufficient_scope"
    finally:
        TX.PORTEES_REQUETE.reset(jeton)


def test_hub_accepte_la_portee_et_laisse_le_bearer_statique():
    jeton = TX.PORTEES_REQUETE.set(["resource:request"])
    try:
        assert TX.refus_portee("resource:request") is None
    finally:
        TX.PORTEES_REQUETE.reset(jeton)
    assert TX.refus_portee("resource:request") is None  # pas de jeton echange : chemin d'avant (progressif)


def _sous_jeton_de_job(monkeypatch, echange):
    monkeypatch.setattr(HC, "_jeton_sujet", lambda: "sujet-temoin")
    monkeypatch.setattr(HC, "_echange_arme", lambda: True)
    monkeypatch.setenv("NOKIDO_JOB_ID", "sbx_temoin")
    monkeypatch.setattr(HC.HubClient, "_echanger_portee", lambda self, p: echange(p))
    monkeypatch.setattr(HC, "_journaliser_repli_portee", lambda a, p: None)


def test_entetes_organe_echange_et_dpop_sans_lire_le_coffre(monkeypatch):
    from app.forge_coffre_cloisonne import cle_ephemere
    cle, vues = cle_ephemere(), []
    _sous_jeton_de_job(monkeypatch, lambda p: (vues.append(p) or ("acces-temoin", cle, 300)))
    import app.forge_secrets as FS
    monkeypatch.setattr(FS, "get_secret", lambda *a, **k: (_ for _ in ()).throw(AssertionError("coffre lu")))
    h = HC.entetes_organe("CI_REFERENCE", "POST", "http://127.0.0.1:8766/api/resource/request", "resource:request")
    assert vues == ["resource:request"]
    assert h["Authorization"] == "DPoP acces-temoin" and h.get("DPoP")


def test_entetes_organe_echange_refuse_retombe_sur_le_chemin_d_avant(monkeypatch):
    _sous_jeton_de_job(monkeypatch, lambda p: None)
    lus = []
    import app.forge_secrets as FS
    import nokido_agent.app.forge_secrets as NFS
    for mod in (FS, NFS):
        monkeypatch.setattr(mod, "get_secret", lambda k, *a, **kw: (lus.append(k) or "statique"))
    h = HC.entetes_organe("CI_REFERENCE", "POST", "http://127.0.0.1:8766/api/resource/request", "resource:request")
    assert h["Authorization"] == "Bearer statique" and lus
