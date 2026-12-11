"""NR (owner 09/12 « Integrer + verrou ») : un accord lie au patch n'est cree QUE par une confirmation owner."""
import asyncio
import subprocess
from pathlib import Path

import pytest

from nokido_agent.app import forge_mcp_elicitation as eli
from nokido_agent.app import forge_mcp_registry as reg


class _Sentinelle(Exception):
    pass


ARGS = {"action": "integrer", "sha": "abc1234", "allow_critical": True,
        "fichiers": ["tools/nokido_hub.py"], "tests": ["tests/nr/x.py"]}


@pytest.fixture(autouse=True)
def _propre():
    with reg._ACCORDS_PATCH_VERROU:
        reg._ACCORDS_PATCH.clear()
    yield
    with reg._ACCORDS_PATCH_VERROU:
        reg._ACCORDS_PATCH.clear()


def _registre(tmp_path, monkeypatch, accord_id=None):
    r = object.__new__(reg.ToolRegistry)
    r.root = str(tmp_path)
    val = {"allow_critical": True}
    if accord_id is not None:
        val["accord_id"] = accord_id
    monkeypatch.setattr(reg.ToolRegistry, "_valider_args_integrer",
                        staticmethod(lambda a, ag, ri, d: (dict(val), None)))

    def _stop(*a, **k):
        raise _Sentinelle()

    monkeypatch.setattr(subprocess, "run", _stop)
    return r


def _owner_dit_oui(monkeypatch):
    """Simule le dialogue owner au niveau le plus bas : le vrai confirmer_owner emet la preuve."""
    vu = []

    async def _brut(action, detail="", delai=0):
        vu.append(action)
        return {"etat": eli.ACCEPTE}

    monkeypatch.setattr(eli, "_confirmer_owner_brut", _brut)
    return vu


def _appel(r):
    try:
        return asyncio.run(r._handle_integrer(dict(ARGS), "OAUTH_test", 1))
    except Exception as e:  # noqa: BLE001
        return e


def _contenu(tmp_path):
    return reg._contenu_canonique_integrer({"allow_critical": True}, Path(tmp_path).resolve(), dict(ARGS))


def test_creer_accord_sans_preuve_refuse():
    for p in (None, "", "owner-inventee", 42):
        with pytest.raises(ValueError):
            reg.enregistrer_accord_patch("s", "run:integrer", {"a": 1}, preuve_owner=p)
    with pytest.raises(ValueError):
        reg.enregistrer_accord_patch("s", "run:integrer", {"a": 1})
    assert not reg._ACCORDS_PATCH


def test_accord_id_invente_ne_saute_pas_le_dialogue(tmp_path, monkeypatch):
    r = _registre(tmp_path, monkeypatch, accord_id="accord-inventee0123456789")
    vu = _owner_dit_oui(monkeypatch)
    res = _appel(r)
    assert not vu, "le dialogue ne doit pas etre atteint : refus de l'accord inconnu"
    assert isinstance(res, str) and '"applique": false' in res and "REFUS" in res


def test_accord_ne_de_la_confirmation_owner_passe_une_fois(tmp_path, monkeypatch):
    vu = _owner_dit_oui(monkeypatch)
    r0 = asyncio.run(eli.confirmer_owner("integrer abc1234"))
    assert r0["etat"] == eli.ACCEPTE and r0["preuve_owner"]
    session = reg._session_courante("OAUTH_test", dict(ARGS))
    acc = reg.enregistrer_accord_patch(session, "run:integrer", _contenu(tmp_path),
                                       preuve_owner=r0["preuve_owner"])
    # la preuve est a usage unique
    with pytest.raises(ValueError):
        reg.enregistrer_accord_patch(session, "run:integrer", _contenu(tmp_path),
                                     preuve_owner=r0["preuve_owner"])
    vu.clear()
    res = _appel(_registre(tmp_path, monkeypatch, accord_id=acc["accord_id"]))
    assert not vu, "accord valide : pas de nouveau dialogue"
    assert not (isinstance(res, str) and "REFUS" in res)
    # rejeu : accord consomme
    res2 = _appel(_registre(tmp_path, monkeypatch, accord_id=acc["accord_id"]))
    assert isinstance(res2, str) and "REFUS" in res2


def test_refus_owner_n_emet_aucune_preuve(monkeypatch):
    async def _non(action, detail="", delai=0):
        return {"etat": eli.REFUSE}

    monkeypatch.setattr(eli, "_confirmer_owner_brut", _non)
    r = asyncio.run(eli.confirmer_owner("x"))
    assert "preuve_owner" not in r
