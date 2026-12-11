"""NR -- une dette d'embeddings qu'on ne VOIT pas n'est pas une dette nulle : UNKNOWN != NO.

Mesure 2026-11-19 (NokidoLlamaKeeper.log, NokidoEmbedTrigger.log) : le drain venait de
vectoriser 503 chunks en 2 min 51 quand le keeper l'a arrete -- « drain NokidoEmbedTrigger ->
stopped :: dette resorbee » -- alors qu'il restait ~701 000 chunks sans vecteur. Meme arret a
07:58:59, juste apres le redemarrage de la machine.

`_dette_embed` lit l'evenement `embed_consolidation_debt` parmi les 30 derniers evenements non
traites. Quand d'autres evenements le poussent hors de cette fenetre, la fonction rendait 0 :
une ABSENCE DE MESURE lue comme une MESURE D'ABSENCE, exactement ce que sa docstring interdit
(« Rend -1 si ILLISIBLE -- jamais 0 »). Seul un evenement portant `hot_null == 0` prouve que la
dette est resorbee.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_llama_keeper as K  # noqa: E402
from nokido_agent.app import forge_critical_events as CE  # noqa: E402


def _evenements(monkeypatch, evts):
    monkeypatch.setattr(CE, "unprocessed", lambda *_a, **_k: evts)


def test_evenement_de_dette_hors_fenetre_est_illisible(monkeypatch):
    _evenements(monkeypatch, [{"kind": "port_reconcile", "payload": {}}] * 30)
    assert K._dette_embed() == -1


def test_aucun_evenement_est_illisible(monkeypatch):
    _evenements(monkeypatch, [])
    assert K._dette_embed() == -1


def test_evenement_sans_compte_est_illisible(monkeypatch):
    _evenements(monkeypatch, [{"kind": "embed_consolidation_debt", "payload": {}}])
    assert K._dette_embed() == -1


def test_dette_mesuree_est_rendue(monkeypatch):
    _evenements(monkeypatch, [{"kind": "embed_consolidation_debt", "payload": {"hot_null": 701734}}])
    assert K._dette_embed() == 701734


def test_seul_un_zero_mesure_dit_dette_resorbee(monkeypatch):
    _evenements(monkeypatch, [{"kind": "embed_consolidation_debt", "payload": {"hot_null": 0}}])
    assert K._dette_embed() == 0
