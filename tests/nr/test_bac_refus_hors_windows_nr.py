"""NR R3 (audit externe z.ai 12/12, bilan docs/audits/BILAN_ZAI_V0220_2026-12-15.md) -- le bac a sable repose sur
LogonUser / CreateProcessAsUser / AppContainer (Windows seul). Hors Windows : refus DIT (SandboxError) AVANT tout
effet, jamais un ModuleNotFoundError tardif ni un lancement sans confinement."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

_RACINE = Path(__file__).resolve().parents[2]
for _p in (str(_RACINE), str(_RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_sandbox_exec as S  # noqa: E402


@pytest.mark.parametrize("plateforme", ["linux", "darwin"])
@pytest.mark.parametrize("lanceur", ["spawn_as_sandbox", "spawn_as_sandbox_jobbed"])
def test_refus_hors_windows_avant_tout_effet(monkeypatch, plateforme, lanceur):
    monkeypatch.setattr(sys, "platform", plateforme)
    effets = []
    monkeypatch.setattr(S, "check_bios_access", lambda *a, **k: effets.append("bios"), raising=False)
    with pytest.raises(S.SandboxError, match="Windows seulement"):
        getattr(S, lanceur)("echo x")
    assert effets == [], "un effet a precede le refus"


def test_windows_n_est_pas_refuse(monkeypatch):
    """Positif : sous win32 la garde laisse passer (le reste du lanceur decide)."""
    monkeypatch.setattr(sys, "platform", "win32")
    assert S._refus_hors_windows("spawn_as_sandbox") is None
