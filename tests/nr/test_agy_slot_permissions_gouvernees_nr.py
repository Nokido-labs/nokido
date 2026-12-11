"""NR 24/11 : le profil d'un SLOT headless AGY recoit les permissions gouvernees de l'installeur.

Mesure (sandbox/jobs/agy_job_647117a0_1795542844_oauth_nkc_nb_cvt_handoff_next.json, stderr jetski) : « a tool
required the "read_file" permission that headless mode cannot prompt for, so it was auto-denied. Add an allow-rule
under permissions.allow ». Depuis les profils par slot (21/11), `_ecrire_permission_mcp_agy` ne posait QUE
`mcp(nokido-oauth/*)` : les regles de `forge_connect_clients.govern_config("agy")` (decision owner 30/10 : lecture
bornee a nokido_worktrees, ecriture aux seuls worktrees de tache, command(*) refuse) n'atteignaient plus l'executeur.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _c in (ROOT, ROOT / "tools", ROOT / "app"):
    if str(_c) not in sys.path:
        sys.path.insert(0, str(_c))

import forge_task_executor as T  # noqa: E402

pytestmark = pytest.mark.timeout(60)


def _perms(tmp_path):
    T._ecrire_permission_mcp_agy(tmp_path)
    f = tmp_path / ".gemini" / "antigravity-cli" / "settings.json"
    return json.loads(f.read_text(encoding="utf-8"))["permissions"]


def test_slot_lit_et_ecrit_ses_worktrees_de_tache(tmp_path):
    p = _perms(tmp_path)
    lectures = [r for r in p["allow"] if r.startswith("read_file(")]
    ecritures = [r for r in p["allow"] if r.startswith(("write_file(", "edit_file("))]
    assert any("nokido_worktrees" in r for r in lectures), lectures
    assert ecritures and all("nokido_worktrees" in r and "taches" in r for r in ecritures), ecritures


def test_slot_garde_le_mcp_du_hub_et_refuse_le_shell(tmp_path):
    p = _perms(tmp_path)
    assert "mcp(nokido-oauth/*)" in p["allow"]
    assert "mcp(*)" not in p["allow"]
    assert "command(*)" in p.get("deny", [])
    assert not any(r.startswith("command") for r in p["allow"])


def test_slot_jamais_d_ecriture_sur_le_depot_principal(tmp_path):
    p = _perms(tmp_path)
    for r in p["allow"]:
        if r.startswith(("write_file(", "edit_file(")):
            assert "taches" in r and not r.rstrip(")").rstrip("\\*/").endswith("Nokido"), r


def test_slot_idempotent_et_cles_conservees(tmp_path):
    f = tmp_path / ".gemini" / "antigravity-cli" / "settings.json"
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({"theme": "dark", "trustedWorkspaces": ["X"]}), encoding="utf-8")
    T._ecrire_permission_mcp_agy(tmp_path)
    premier = f.read_text(encoding="utf-8")
    T._ecrire_permission_mcp_agy(tmp_path)
    assert f.read_text(encoding="utf-8") == premier
    s = json.loads(premier)
    assert s["theme"] == "dark" and s["trustedWorkspaces"] == ["X"]
    assert len(s["permissions"]["allow"]) == len(set(s["permissions"]["allow"]))
