"""NR — gateway : l'autorite exige une identite PROUVEE (revue Copilot 12/12, constat #1, prouve sur le code).

Avant : `X-Agent-ID` (une annonce) suffisait a prendre MASTER_DEV, et /authority/transfer le cedait sans verifier le
detenteur. Voie HTTP REELLE (TestClient sur l'app FastAPI) et VRAI `forge_videur.resolve_identity` ; seuls le coffre
(jetons de test), le fichier d'etat et le journal d'authentification sont isoles."""
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for p in (RACINE, RACINE / "app", RACINE / "tools"):
    sys.path.insert(0, str(p))

fastapi_testclient = pytest.importorskip("fastapi.testclient")
import forge_router_gateway as gw  # noqa: E402
import forge_videur  # noqa: E402

JETONS = {"CLAUDE": "jeton-test-claude-0123456789", "GEMINI": "jeton-test-gemini-0123456789"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(gw, "STATE_PATH", tmp_path / "authority_state.json")
    monkeypatch.setattr(gw, "ROOT", tmp_path)  # journal authority.log hors du depot
    monkeypatch.setattr(gw, "_jetons_agents", lambda: dict(JETONS))
    monkeypatch.setattr(gw, "_mode_dev_atteste", lambda: False)
    monkeypatch.setattr(forge_videur, "_emettre_evenement_auth", lambda *a, **k: None)
    return fastapi_testclient.TestClient(gw.app)


def _h(jeton=None, annonce=None):
    h = {}
    if jeton:
        h["Authorization"] = "Bearer " + jeton
    if annonce:
        h["X-Agent-ID"] = annonce
    return h


def _detenteur():
    return gw._read_state().get("master_dev", {}).get("agent_id")


def test_anonyme_refuse_et_etat_intact(client):
    r = client.post("/authority/acquire", json={}, headers=_h())
    assert r.status_code == 401 and _detenteur() is None


def test_annonce_sans_jeton_refusee(client):
    r = client.post("/authority/acquire", json={}, headers=_h(annonce="CLAUDE"))
    assert r.status_code == 401 and _detenteur() is None


def test_jeton_faux_refuse(client):
    r = client.post("/authority/acquire", json={}, headers=_h("jeton-forge", "CLAUDE"))
    assert r.status_code == 401 and _detenteur() is None


def test_jeton_valide_acquiert(client):
    r = client.post("/authority/acquire", json={"ttl": 600}, headers=_h(JETONS["CLAUDE"]))
    assert r.status_code == 200 and _detenteur() == "CLAUDE"


def test_annonce_ne_vole_pas_l_identite_du_jeton(client):
    """Jeton de CLAUDE + annonce GEMINI : l'autorite va au porteur PROUVE, jamais a l'annonce."""
    r = client.post("/authority/acquire", json={}, headers=_h(JETONS["CLAUDE"], "GEMINI"))
    assert r.status_code == 200 and _detenteur() == "CLAUDE"


def test_transfert_par_non_detenteur_refuse(client):
    client.post("/authority/acquire", json={}, headers=_h(JETONS["CLAUDE"]))
    r = client.post("/authority/transfer", json={"new_agent_id": "GEMINI"}, headers=_h(JETONS["GEMINI"]))
    assert r.status_code == 403 and _detenteur() == "CLAUDE"


def test_transfert_par_detenteur_admis(client):
    client.post("/authority/acquire", json={}, headers=_h(JETONS["CLAUDE"]))
    r = client.post("/authority/transfer", json={"new_agent_id": "gemini"}, headers=_h(JETONS["CLAUDE"]))
    assert r.status_code == 200 and _detenteur() == "GEMINI"


def test_preemption_seulement_sous_mode_dev_atteste(client, monkeypatch):
    client.post("/authority/acquire", json={}, headers=_h(JETONS["CLAUDE"]))
    monkeypatch.setattr(gw, "_mode_dev_atteste", lambda: True)
    r = client.post("/authority/transfer", json={"new_agent_id": "GEMINI"}, headers=_h(JETONS["GEMINI"]))
    assert r.status_code == 200 and _detenteur() == "GEMINI"


def test_destinataire_inconnu_refuse(client):
    client.post("/authority/acquire", json={}, headers=_h(JETONS["CLAUDE"]))
    r = client.post("/authority/transfer", json={"new_agent_id": "PIRATE"}, headers=_h(JETONS["CLAUDE"]))
    assert r.status_code == 422 and _detenteur() == "CLAUDE"


def test_ttl_et_max_tokens_bornes(client):
    assert client.post("/authority/acquire", json={"ttl": 999999}, headers=_h(JETONS["CLAUDE"])).status_code == 422
    assert client.post("/authority/acquire", json={"ttl": 1}, headers=_h(JETONS["CLAUDE"])).status_code == 422
    assert _detenteur() is None
    r = client.post("/generate", json={"prompt": "x", "max_tokens": 10 ** 7}, headers=_h(JETONS["CLAUDE"]))
    assert r.status_code == 422


def test_generate_sans_preuve_refuse(client):
    r = client.post("/generate", json={"prompt": "x"}, headers=_h(annonce="CLAUDE"))
    assert r.status_code == 401


def test_panne_du_videur_vaut_refus(client, monkeypatch):
    def _boom(*a, **k):
        raise RuntimeError("videur indisponible")
    monkeypatch.setattr(forge_videur, "resolve_identity", _boom)
    r = client.post("/authority/acquire", json={}, headers=_h(JETONS["CLAUDE"]))
    assert r.status_code == 401 and _detenteur() is None


def test_release_par_non_detenteur_refuse(client):
    client.post("/authority/acquire", json={}, headers=_h(JETONS["CLAUDE"]))
    assert client.post("/authority/release", headers=_h(JETONS["GEMINI"])).status_code == 403
    assert client.post("/authority/release", headers=_h(annonce="CLAUDE")).status_code == 401
    assert _detenteur() == "CLAUDE"
