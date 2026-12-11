"""NR 25/11 (choix owner « elicitation ») : run action=integrer, ring 1 + allow_critical -> l'owner confirme par
elicitation MCP (forge_mcp_elicitation.confirmer_owner) au lieu d'une commande tray a copier-coller. Seul ACCEPTE
laisse passer ; ring 0 n'est pas questionne ; ring > 1 reste refuse. Avant : refus sec
« allow_critical reserve au ring 0 » (cmd-1f4ebffff371, cmd-ec636f896a59 lancees a la main par l'owner)."""
import asyncio
import subprocess

from nokido_agent.app import forge_mcp_elicitation as eli
from nokido_agent.app import forge_mcp_registry as reg


class _Sentinelle(Exception):
    pass


def _registre(tmp_path, monkeypatch):
    r = object.__new__(reg.ToolRegistry)
    r.root = str(tmp_path)
    monkeypatch.setattr(reg.ToolRegistry, "_valider_args_integrer",
                        staticmethod(lambda a, ag, ri, d: ({"allow_critical": True}, None)))

    def _stop(*a, **k):
        raise _Sentinelle()

    monkeypatch.setattr(subprocess, "run", _stop)
    return r


def _elicitation(monkeypatch, etat):
    vu = []

    async def _faux(action, detail="", delai=0):
        vu.append((action, detail))
        return {"etat": etat}

    monkeypatch.setattr(eli, "confirmer_owner", _faux)
    return vu


def _appel(r, ring):
    args = {"action": "integrer", "sha": "abc1234", "allow_critical": True,
            "fichiers": ["tools/nokido_hub.py"], "tests": ["tests/nr/x.py"]}
    try:
        return asyncio.run(r._handle_integrer(args, "OAUTH_test", ring))
    except Exception as e:  # noqa: BLE001 -- au-dela de la garde, le gate (faux) s'arrete sur la sentinelle
        return e


def test_ring1_sans_accord_refuse_sans_rien_lancer(tmp_path, monkeypatch):
    r = _registre(tmp_path, monkeypatch)
    vu = _elicitation(monkeypatch, "REFUSE")
    res = _appel(r, 1)
    assert vu, "l'owner doit etre questionne"
    assert isinstance(res, str) and "non confirmee" in res and '"applique": false' in res


def test_ring1_accord_owner_passe_la_garde(tmp_path, monkeypatch):
    r = _registre(tmp_path, monkeypatch)
    vu = _elicitation(monkeypatch, eli.ACCEPTE)
    res = _appel(r, 1)
    assert vu and "abc1234" in vu[0][0]
    assert not (isinstance(res, str) and "non confirmee" in res)


def test_ring0_jamais_questionne(tmp_path, monkeypatch):
    r = _registre(tmp_path, monkeypatch)
    vu = _elicitation(monkeypatch, "REFUSE")
    _appel(r, 0)
    assert not vu


def test_validation_ring1_ne_refuse_plus_sec_ring2_refuse(tmp_path):
    args = {"action": "integrer", "sha": "abc1234", "allow_critical": True,
            "fichiers": ["tools/nokido_hub.py"], "tests": ["tests/nr/x.py"]}
    _, err1 = reg.ToolRegistry._valider_args_integrer(dict(args), "a", 1, tmp_path)
    assert not (err1 and "reserve au ring 0" in err1)
    _, err2 = reg.ToolRegistry._valider_args_integrer(dict(args), "a", 2, tmp_path)
    assert err2 and "ring <= 1" in err2
