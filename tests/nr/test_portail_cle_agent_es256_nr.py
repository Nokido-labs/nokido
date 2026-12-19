"""NR -- lot A M2M (spec §6) : le portail de clé enrôle la clé PUBLIQUE ES256 (P-256) d'un agent NOMMÉ, sous SYSTEM.

Constat 16/12 : `tools/forge_portail_cle.py::enregistrer` n'enrôle qu'un agent fixe (`AGENT`) et n'accepte qu'une
clé Ed25519 ; l'enveloppe M2M est en ES256 (`forge_m2m_protocol.signer_enveloppe`). Le HUB (identité canonique
`HUB`, config/agent_identities.json) doit pouvoir être enrôlé avec la JWK publique de son signataire.
"""
from __future__ import annotations

import base64
import importlib
import json
import pathlib
import sys
import types

import pytest

RACINE = pathlib.Path(__file__).resolve().parents[2]
if str(RACINE / "tools") not in sys.path:
    sys.path.insert(0, str(RACINE / "tools"))
portail = importlib.import_module("forge_portail_cle")


def _b(n):
    return base64.urlsafe_b64encode(bytes([7]) * n).rstrip(b"=").decode()


EC_PUB = {"kty": "EC", "crv": "P-256", "x": _b(32), "y": _b(32)}


@pytest.fixture
def registre(monkeypatch):
    appels = []
    faux = types.ModuleType("nokido_agent.app.forge_agent_keys")
    faux.enregistrer = lambda agent, jwk: appels.append((agent, jwk)) or {"jkt": "t", "generation": 1}
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_agent_keys", faux)
    monkeypatch.setattr(portail, "_sous_system", lambda: True)
    return appels


def _ecrire(tmp_path, jwk):
    p = tmp_path / "pub.json"
    p.write_text(json.dumps(jwk), encoding="utf-8")
    return p


def test_enrole_cle_es256_d_un_agent_nomme(tmp_path, registre):
    portail.main(["--enregistrer", "--agent", "HUB", "--pub", str(_ecrire(tmp_path, EC_PUB))])
    assert registre == [("HUB", EC_PUB)]


# Les refus passent par `enregistrer(..., agent=)` DIRECTEMENT : par la CLI, une option `--agent` inconnue leverait
# deja SystemExit (argparse) et ferait passer ces tests pour une mauvaise raison (constate au 1er rouge, 16/12).
def test_cle_privee_refusee(tmp_path, registre):
    with pytest.raises(SystemExit):
        portail.enregistrer(_ecrire(tmp_path, {**EC_PUB, "d": _b(32)}), agent="HUB")
    assert registre == []


def test_courbe_ou_longueur_invalides_refusees(tmp_path, registre):
    for mauvaise in ({**EC_PUB, "crv": "P-384"}, {**EC_PUB, "x": _b(31)}, {"kty": "EC", "crv": "P-256", "x": _b(32)}):
        with pytest.raises(SystemExit):
            portail.enregistrer(_ecrire(tmp_path, mauvaise), agent="HUB")
    assert registre == []


def test_ed25519_de_l_agent_par_defaut_inchange(tmp_path, registre):
    ed = {"kty": "OKP", "crv": "Ed25519", "x": _b(32)}
    portail.main(["--enregistrer", "--pub", str(_ecrire(tmp_path, ed))])
    assert registre == [(portail.AGENT, ed)]


def test_hors_system_refuse(tmp_path, registre, monkeypatch):
    monkeypatch.setattr(portail, "_sous_system", lambda: False)
    with pytest.raises(SystemExit):
        portail.enregistrer(_ecrire(tmp_path, EC_PUB), agent="HUB")
    assert registre == []
