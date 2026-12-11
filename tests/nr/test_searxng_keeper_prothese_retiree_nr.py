"""NR 19/11 : le gardien SearXNG qui trouve Docker (prothese) retire doit rendre le code PROTHESE_RETIREE du contrat
config/codes_sortie_organes.json, pas 0.

Mesure : NokidoSearxng en quarantaine apres 43 relances. Le gardien sortait 0 « arret propre (reveil a la demande) »,
mais le superviseur classe toute sortie rapide en echec rapide (un 0 dit aussi « rien a faire ») -> rafales, quarantaine,
journal de 926 Ko. BLOQUE_PAR_DEPENDANCE lu DEAD. Le code du contrat est la seule forme que le superviseur distingue.
"""
import importlib.util
import json
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
CONTRAT = RACINE / "config" / "codes_sortie_organes.json"


def _charger_gardien():
    spec = importlib.util.spec_from_file_location("forge_searxng_keeper_nr", RACINE / "tools" / "forge_searxng_keeper.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_le_contrat_declare_prothese_retiree():
    codes = json.loads(CONTRAT.read_text(encoding="utf-8"))
    assert codes.get("PROTHESE_RETIREE") == 69
    assert codes["PROTHESE_RETIREE"] != codes["INSTANCE_DEJA_VIVANTE"]


def test_docker_retire_au_demarrage_rend_le_code_du_contrat(monkeypatch):
    k = _charger_gardien()
    battements = []
    monkeypatch.setattr(k.sys, "argv", ["forge_searxng_keeper.py"])
    monkeypatch.setattr(k, "_docker_daemon_up", lambda: False)
    monkeypatch.setattr(k, "_log", lambda *a, **kw: None)
    monkeypatch.setattr(k, "_heartbeat", lambda d, *a, **kw: battements.append(d))
    rc = k.main()
    assert rc == 69, f"sortie {rc} : le superviseur la compterait en echec rapide"
    assert battements and battements[-1].get("reason") == "docker_endormi"


def test_mode_ponctuel_reste_une_erreur(monkeypatch):
    k = _charger_gardien()
    monkeypatch.setattr(k.sys, "argv", ["forge_searxng_keeper.py", "--once"])
    monkeypatch.setattr(k, "_docker_daemon_up", lambda: False)
    monkeypatch.setattr(k, "_log", lambda *a, **kw: None)
    monkeypatch.setattr(k, "_heartbeat", lambda *a, **kw: None)
    assert k.main() == 2
