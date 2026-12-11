"""NR 21/11 -- le slot AGY autorise SEULEMENT les outils MCP du serveur nokido-oauth (permissions.allow du profil).

Mesure : en `--sandbox --mode accept-edits --print`, AGY met les outils MCP en « ask » et refuse faute de reponse.
Regle posee dans <profil>/.gemini/antigravity-cli/settings.json : `mcp(nokido-oauth/*)`, jamais `mcp(*)`.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app"), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_task_executor as T  # noqa: E402

REGLE = "mcp(nokido-oauth/*)"


@pytest.fixture
def bac(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "_PROFILS_HEADLESS", tmp_path)
    monkeypatch.setattr(T, "PROFILS_HEADLESS", tmp_path)
    return tmp_path


def _settings(bac):
    f = bac / "agy_1" / ".gemini" / "antigravity-cli" / "settings.json"
    assert f.is_file()
    return json.loads(f.read_text(encoding="utf-8"))


def test_preparation_pose_la_regle_unique(bac):
    T.preparer_slot_et_commande("agy", "1")
    allow = _settings(bac)["permissions"]["allow"]
    assert allow.count(REGLE) == 1
    assert "mcp(*)" not in allow


def test_idempotent_et_fusion_des_cles_existantes(bac):
    f = bac / "agy_1" / ".gemini" / "antigravity-cli" / "settings.json"
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({"theme": "dark", "permissions": {"allow": ["read(*)", "mcp(*)"], "deny": ["x"]}}),
                 encoding="utf-8")
    T.preparer_slot_et_commande("agy", "1")
    T.preparer_slot_et_commande("agy", "1")
    s = _settings(bac)
    # 28/11 : la gouvernance (24/11) borne `allow` et pose ses `deny` ; une interdiction DEJA posee n'est jamais perdue.
    deny = s["permissions"]["deny"]
    assert s["theme"] == "dark" and "x" in deny and "command(*)" in deny
    assert len(deny) == len(set(deny))
    allow = s["permissions"]["allow"]
    assert REGLE in allow and "mcp(*)" not in allow and len(allow) == len(set(allow))


def test_env_agy_ecrit_la_regle(bac):
    try:
        T._env_agy("1")
    except T.SlotHeadlessNonAutorise:
        pass  # pas de magasin de jetons : la regle doit etre posee avant ce refus
    # 28/11 : depuis la gouvernance du 24/11 le slot recoit aussi les lectures/ecritures bornees ; la regle MCP nokido-oauth
    # doit y etre, jamais mcp(*), et command(*) reste refuse.
    p = _settings(bac)["permissions"]
    assert REGLE in p["allow"] and "mcp(*)" not in p["allow"]
    assert "command(*)" in p.get("deny", [])
