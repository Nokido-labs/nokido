"""NR -- check_oauth : l'ancien fichier Gemini CLI (~/.gemini/oauth_creds.json) absent alors que le profil AGY CLI
(~/.gemini/antigravity-cli) existe = sonde PERIMEE (INCERTAIN), jamais « login manquant » (fausse alerte
oauth_cli_atrophy du 28/11 : Gemini CLI remplace par AGY CLI le 23/10). Et pas de faux OK : un profil n'est pas un login.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "app"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import forge_remediation as RM  # noqa: E402


def _home(tmp_path, monkeypatch, *, ancien=False, agy=False, gh=True):
    h = tmp_path / "owner"
    (h / ".gemini").mkdir(parents=True)
    if ancien:
        (h / ".gemini" / "oauth_creds.json").write_text("{}", encoding="utf-8")
    if agy:
        (h / ".gemini" / "antigravity-cli").mkdir()
    if gh:
        g = h / "AppData" / "Roaming" / "GitHub CLI"
        g.mkdir(parents=True)
        (g / "hosts.yml").write_text("x", encoding="utf-8")
    monkeypatch.setenv("LAFORGE_OWNER_HOME", str(h))
    monkeypatch.setattr(RM, "_signal", lambda *a, **k: True)


def test_profil_agy_sans_ancien_fichier_est_perime_pas_manquant(tmp_path, monkeypatch):
    _home(tmp_path, monkeypatch, agy=True)
    out = RM.check_oauth(armed=False)
    assert "gemini_cli" not in out["missing_login"], out
    assert "gemini_cli" in out.get("sonde_perimee", []), out
    assert "signaled" not in out, out


def test_ni_ancien_ni_agy_reste_manquant(tmp_path, monkeypatch):
    _home(tmp_path, monkeypatch)
    assert "gemini_cli" in RM.check_oauth(armed=False)["missing_login"]


def test_ancien_fichier_present_ok(tmp_path, monkeypatch):
    _home(tmp_path, monkeypatch, ancien=True)
    out = RM.check_oauth(armed=False)
    assert "gemini_cli" not in out["missing_login"] and "gemini_cli" not in out.get("sonde_perimee", []), out
