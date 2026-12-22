"""NR 20/12 -- un refus du PARE-FEU SEMANTIQUE n'est pas une panne fournisseur : il ne declenche aucune reaffectation.

Mesure 20/12 15 h 07 et 15 h 11 (logs/task_executor_opencode_{nemotron,gptoss}.log) : la requalification identite est
coupee par « Internal error: blocked by semantic firewall » (ACP -32603) ; `_panne_cli` lisait tout -32603 comme
« PANNE FOURNISSEUR » -> REAFFECTEE vers ANTIGRAVITY puis CODEX (slot gratuit externe) : un contenu REFUSE par le
pare-feu tournait de surface en surface au lieu de revenir a l'integrateur."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "app"), str(ROOT)]

import forge_task_executor as E  # noqa: E402

REFUS = ("Error: erreur ACP OpenCode (RuntimeError): session/prompt -> {'code': -32603, 'message': 'Internal error: "
         "blocked by semantic firewall (categorie X)'}")


def test_refus_pare_feu_n_est_pas_une_panne_fournisseur():
    assert E._panne_cli(REFUS) is None


def test_refus_pare_feu_reconnu_comme_tel():
    assert E.est_refus_pare_feu(REFUS)
    assert E.est_refus_pare_feu("Error: requete bloquee par le pare-feu semantique")
    assert not E.est_refus_pare_feu("Error: 429 Too Many Requests")


def test_temoins_les_vraies_pannes_restent_des_pannes():
    assert E._panne_cli("Error: erreur ACP OpenCode : {'code': -32603, 'message': 'Internal error: upstream timeout'}")
    assert E._panne_cli("Error: Client error '429 Too Many Requests'")
    assert E._panne_cli("rapport qui PARLE de 429 et de -32603") is None   # seul le debut compte (19/10)
