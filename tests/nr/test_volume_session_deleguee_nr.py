"""NR 09/12 (job_c3572163 : lot CI-3 bloque, 0 commit) : le budget de volume de la session INTERACTIVE (50 000
caracteres, rouvert par une fiche memoire) s'appliquait aussi aux sessions DELEGUEES (claude -p dans un worktree
nokido_worktrees/taches/...), qui ont leur propre plafond `PLAFOND_VOLUME_HEADLESS`. Une tache de code etait bloquee
a 76 784 caracteres, sans voie de reprise. Le verdict utilisateur doit appliquer le plafond headless a ces sessions."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _c in (ROOT, ROOT / "tools"):
    if str(_c) not in sys.path:
        sys.path.insert(0, str(_c))
import hook_tool_budget_gate as G  # noqa: E402

pytestmark = pytest.mark.timeout(30)

_WT = r"C:\Users\x\Script python IA\nokido_worktrees\taches\claude_headless_c3572163c866"


def _ev(cwd):
    return {"hook_event_name": "PreToolUse", "tool_name": "Read", "cwd": cwd,
            "transcript_path": str(Path(cwd) / "t.jsonl"), "session_id": "nr"}


@pytest.fixture
def volume(monkeypatch):
    monkeypatch.delenv("LAFORGE_VOLUME_PLAFOND", raising=False)
    monkeypatch.setattr(G, "volume_demande", lambda _chemin: 76_784)


def test_session_deleguee_au_plafond_headless(volume):
    bloque, raison = G.verdict_volume(_ev(_WT), "Read", {"file_path": "x.py"})
    assert not bloque, raison


def test_session_interactive_garde_son_plafond(volume):
    """Preuve negative : la session de l'owner reste bornee a 50 000."""
    bloque, raison = G.verdict_volume(_ev(r"C:\Users\x\Script python IA"), "Read", {"file_path": "x.py"})
    assert bloque and "BUDGET_VOLUME" in raison


def test_session_deleguee_bornee_au_dela_du_plafond_headless(monkeypatch):
    """Le plafond headless n'est pas une absence de plafond."""
    monkeypatch.delenv("LAFORGE_VOLUME_PLAFOND", raising=False)
    monkeypatch.setattr(G, "volume_demande", lambda _chemin: G.PLAFOND_VOLUME_HEADLESS + 1)
    bloque, _ = G.verdict_volume(_ev(_WT), "Read", {"file_path": "x.py"})
    assert bloque
