"""NR E-003 (16/12) -- les clients des pouls passent par le lecteur unique `forge_heartbeat.lire_pouls` / `lire_tous`.

Etude : docs/gouvernance/ETUDE_E003_LECTEUR_UNIQUE_POULS_2026-12-16.md. Cinq fonctions relisaient et parsaient
`sandbox/*.heartbeat` chacune a sa facon (cles de ts, illisible = « mort » chez certains). Seul le PARSE migre : chaque
client garde sa politique (seuils, champs, fenetre). Constitution : un pouls ILLISIBLE reste inconnu, jamais « mort ».

(1) lecture du source (AST) : plus de `<json>.loads(<x>.read_text(...))` ni de motif « *.heartbeat » dans ces fonctions ;
(2) comportement, racine monkeypatchee vers un tmp : un pouls illisible ne donne pas un verdict « mort ».

Exception documentee : `forge_process_inventory._battements_par_pid_avec_perimes` lit la racine des DONNEES
(`_donnees()`, cliquet racine_donnees 20/10) alors que le canon lit `Path(__file__).parent.parent`. Le migrer ferait
regresser ce cliquet ; deplacer le canon sort du perimetre (aucun autre fichier de production). xfail STRICT : le jour
ou le canon lit la racine des donnees, ce test passe et l'xfail casse -- la migration devient alors obligatoire.
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools", ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

CLIENTS = (
    ("app/forge_anatomy_state.py", "_read_heartbeats"),
    ("app/forge_resource_manager.py", "_heartbeat_keeper"),
    ("app/forge_supervisor_diag.py", "scan_heartbeats"),
    ("tools/forge_organ_pulse.py", "_check_daemon_heartbeats"),
)
INVENTAIRE = ("tools/forge_process_inventory.py", "_battements_par_pid_avec_perimes")


def _fonction(rel: str, nom: str) -> ast.AST:
    arbre = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
    for n in ast.walk(arbre):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == nom:
            return n
    raise AssertionError("%s::%s introuvable" % (rel, nom))


def _parse_inline(fn: ast.AST) -> list[str]:
    fautes = []
    for n in ast.walk(fn):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and "*.heartbeat" in n.value:
            fautes.append("motif *.heartbeat L%d" % n.lineno)
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "loads"
                and n.args and isinstance(n.args[0], ast.Call) and isinstance(n.args[0].func, ast.Attribute)
                and n.args[0].func.attr == "read_text"):
            fautes.append("loads(read_text) L%d" % n.lineno)
    return fautes


@pytest.mark.parametrize("rel,nom", CLIENTS)
def test_plus_de_parse_inline_des_pouls(rel, nom):
    assert _parse_inline(_fonction(rel, nom)) == [], (rel, nom)


@pytest.mark.xfail(strict=True, reason="racine des donnees (_donnees) != racine du canon : migration bloquee, voir docstring")
def test_inventaire_process_plus_de_parse_inline():
    assert _parse_inline(_fonction(*INVENTAIRE)) == []


@pytest.fixture()
def bac(tmp_path, monkeypatch):
    from nokido_agent.app import forge_heartbeat as fhb  # noqa: PLC0415
    (tmp_path / "sandbox").mkdir()
    monkeypatch.setattr(fhb, "_ROOT", tmp_path)
    return tmp_path / "sandbox"


def test_anatomie_pouls_illisible_jamais_mort(bac, monkeypatch):
    from nokido_agent.app import forge_anatomy_state as an  # noqa: PLC0415
    monkeypatch.setattr(an, "_SANDBOX", bac)
    (bac / "illisible.heartbeat").write_text("{pas du json", encoding="utf-8")
    ligne = {r["name"]: r for r in an._read_heartbeats(600)}["illisible"]
    assert ligne["alive"] is not False, ligne


def test_anatomie_pouls_frais_vivant(bac, monkeypatch):
    import time  # noqa: PLC0415
    from nokido_agent.app import forge_anatomy_state as an  # noqa: PLC0415
    monkeypatch.setattr(an, "_SANDBOX", bac)
    (bac / "frais.heartbeat").write_text(json.dumps({"ts": time.time(), "session_errors": 2}), encoding="utf-8")
    ligne = {r["name"]: r for r in an._read_heartbeats(600)}["frais"]
    assert ligne["alive"] is True and ligne["errors"] == 2, ligne


def test_keeper_lu_par_le_canon(bac):
    from nokido_agent.app import forge_resource_manager as rm  # noqa: PLC0415
    (bac / "llama_keeper.heartbeat").write_text(json.dumps({"ts": 1.0, "marque": "tmp"}), encoding="utf-8")
    assert rm._heartbeat_keeper().get("marque") == "tmp"


def test_keeper_illisible_vide(bac):
    from nokido_agent.app import forge_resource_manager as rm  # noqa: PLC0415
    (bac / "llama_keeper.heartbeat").write_text("{pas du json", encoding="utf-8")
    assert rm._heartbeat_keeper() == {}


def test_diag_pouls_illisible_garde_sa_politique_d_age(bac, monkeypatch):
    from nokido_agent.app import forge_supervisor_diag as sd  # noqa: PLC0415
    monkeypatch.setattr(sd, "SANDBOX", bac)
    (bac / "illisible.heartbeat").write_text("{pas du json", encoding="utf-8")
    ligne = sd.scan_heartbeats()["illisible"]
    assert "error" not in ligne and ligne["content_preview"] is None, ligne
    assert str(ligne["status"]).lower() not in ("dead", "mort"), ligne
