"""NR : le Codex delegue active le bac Windows, sinon `-s workspace-write` se rabat en LECTURE SEULE.

20/12 (job_1c3ed37f, session 03 h 02) : turn_context `sandbox_policy: read-only` malgre `-s workspace-write` ;
apply_patch « writing is blocked by read-only sandbox », livrable perdu, tache reaffectee. Source codex-rs
(cli/src/debug_sandbox.rs) : « workspace-write downgrades to read-only when the Windows sandbox » n'est pas actif.
Le profil owner interactif porte `[windows] sandbox = 'unelevated'` ; le profil delegue ne le portait pas.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import forge_task_executor as M  # noqa: E402

CLE = 'windows.sandbox="unelevated"'


def _paires(args):
    return [args[i + 1] for i, a in enumerate(args[:-1]) if a == "-c"]


def test_bac_windows_actif_avec_ou_sans_tache():
    for tache in (None, "job_89c69b58_1797731902_oauth_nkc_b9stzo_handoff_next"):
        args = M._args_codex(Path("C:/wt"), taille="S", tache=tache)
        assert "workspace-write" in args
        assert CLE in _paires(args), args
        assert args[-1] == "-"
