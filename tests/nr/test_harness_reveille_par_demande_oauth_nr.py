"""NR 08/12 : la demande des agents qui delegent PAR LE HARNESS (CLAUDE_HEADLESS_OAUTH, CODEX) vaut demande pour
NokidoHarnessWorker.

Paye le 08/12 : apres le restart du superviseur (05:36), le harness est ne AU REPOS ; `_AGENTS_PAR_HARNESS` ne
listait que CLAUDE_HEADLESS et MISTRAL, donc `_demande_du_harness()` rendait False (« absence prouvee ») alors que 21
taches attendaient chez CLAUDE_HEADLESS_OAUTH. Deux delegations (0068ae1a, d58bd48b) ont attendu 1800 s un worker qui
ne demarrait jamais (« harness OCCUPE : job jamais demarre »), puis ont echoue sans rien produire.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2].parent))
from nokido_agent.app import forge_resource_manager as M  # noqa: E402


def test_agents_oauth_et_codex_passent_par_le_harness():
    assert "CLAUDE_HEADLESS_OAUTH" in M._AGENTS_PAR_HARNESS
    assert "CODEX" in M._AGENTS_PAR_HARNESS


def test_taches_oauth_seules_reveillent_le_harness(monkeypatch):
    monkeypatch.setattr(M, "_taches_de_l_agent", lambda a: 19 if a == "CLAUDE_HEADLESS_OAUTH" else 0)
    assert M._demande_du_harness() is True
    assert M._demande_du_service(M._SERVICE_HARNESS) is True


def test_aucune_tache_nulle_part_absence_prouvee(monkeypatch):
    monkeypatch.setattr(M, "_taches_de_l_agent", lambda a: 0)
    assert M._demande_du_harness() is False


def test_illisible_jamais_un_non(monkeypatch):
    monkeypatch.setattr(M, "_taches_de_l_agent", lambda a: None if a == "CLAUDE_HEADLESS_OAUTH" else 0)
    assert M._demande_du_harness() is None
