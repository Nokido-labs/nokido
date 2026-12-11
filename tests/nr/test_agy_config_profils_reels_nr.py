# -*- coding: utf-8 -*-
"""NR 16/11 -- l'outil hub `agy_config` ecrit dans les profils AGY REELS, jamais dans le HOME du processus hub.

Mesure : la decision owner « useG1Credits=false » (aucun repli facture) a ete ecrite par agy_config dans
Path.home()/.gemini/antigravity-cli/settings.json = profil du COMPTE DU HUB, qu'aucun AGY ne lit. L'executeur lance
agy avec HOME=LAFORGE_AGY_HOME (<owner>/agy_exec) ; l'owner lit <owner>/.gemini/... -> decision non appliquee.
Le chemin reste calcule cote serveur : aucun argument MCP ne choisit le fichier (sinon ecriture arbitraire).
"""
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_mcp_registry as reg  # noqa: E402


def _cfg(home: Path) -> Path:
    return home / ".gemini" / "antigravity-cli" / "settings.json"


def _appel(args):
    return asyncio.run(reg.ToolRegistry.handle_agy_config(object.__new__(reg.ToolRegistry), args, "OWNER", 0))


def test_ecriture_dans_owner_et_executeur_jamais_le_home_du_hub(monkeypatch, tmp_path):
    owner, hub = tmp_path / "owner", tmp_path / "hub_service"
    (owner / "agy_exec").mkdir(parents=True)
    hub.mkdir()
    monkeypatch.setenv("LAFORGE_OWNER_HOME", str(owner))
    monkeypatch.delenv("LAFORGE_AGY_HOME", raising=False)
    monkeypatch.setattr(reg.Path, "home", classmethod(lambda cls: hub))
    r = _appel({"action": "write", "key": "useG1Credits", "value": False})
    assert r["success"] is True
    for home in (owner, owner / "agy_exec"):
        assert json.loads(_cfg(home).read_text(encoding="utf-8"))["useG1Credits"] is False
    assert not _cfg(hub).exists()


def test_lecture_dit_la_valeur_de_chaque_profil(monkeypatch, tmp_path):
    owner = tmp_path / "owner"
    (owner / "agy_exec").mkdir(parents=True)
    monkeypatch.setenv("LAFORGE_OWNER_HOME", str(owner))
    monkeypatch.delenv("LAFORGE_AGY_HOME", raising=False)
    _cfg(owner).parent.mkdir(parents=True)
    _cfg(owner).write_text(json.dumps({"useG1Credits": False}), encoding="utf-8")
    r = _appel({"action": "read", "key": "useG1Credits"})
    par = r["par_profil"]
    assert par[str(_cfg(owner))] is False
    assert par[str(_cfg(owner / "agy_exec"))] is None  # absent = inconnu, jamais « false »
