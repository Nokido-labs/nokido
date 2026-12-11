"""NR 23/11 (owner) : « la consultation devrait être un réflexe systématique, et sur tous les ring 1 ! ».
Payé le jour même : « pas d'outil éprouvé pour l'historique ChatGPT sans export » affirmé sans consulter, alors que
l'étude (docs/rapports/etude_outils_historique_chatgpt_20261121.md) et l'audit de l'extension existaient.
Le hook Stop refuse une affirmation d'absence quand aucun outil de consultation n'a servi pendant le tour."""
import sys
from pathlib import Path

OUTILS = Path(__file__).resolve().parents[2] / "tools"
sys.path.insert(0, str(OUTILS))

import hook_stop_attente_passive as S  # noqa: E402

AFFIRMATION = "Historique ChatGPT sans export : je n'ai pas d'outil éprouvé pour ça aujourd'hui."


def test_absence_affirmee_sans_consultation_bloque():
    raison = S.decider_absence_non_consultee(AFFIRMATION, ["mcp__nokido-oauth__run", "Edit"])
    assert raison and "consult" in raison.lower()


def test_absence_affirmee_apres_consultation_passe():
    assert S.decider_absence_non_consultee(AFFIRMATION, ["mcp__nokido-oauth__introspect"]) is None
    assert S.decider_absence_non_consultee(AFFIRMATION, ["mcp__nokido-oauth__rag"]) is None
    assert S.decider_absence_non_consultee(AFFIRMATION, ["Grep"]) is None


def test_texte_sans_affirmation_d_absence_passe():
    assert S.decider_absence_non_consultee("Commit 37b6d4b30, 4 tests verts.", []) is None


def test_incontournable_le_second_arret_ne_passe_pas(tmp_path, monkeypatch):
    """Owner 23/11 : « garde-fous qui DOIVENT être INCONTOURNABLES ». stop_hook_active ne suffit plus à passer :
    seule une consultation (ou le plafond de relances, alors SIGNALÉ) libère l'arrêt."""
    monkeypatch.setattr(S, "ETAT_ABSENCE", tmp_path / "absence.json")
    r1 = S.relance_absence("s1", AFFIRMATION, [], stop_hook_active=False)
    r2 = S.relance_absence("s1", AFFIRMATION, [], stop_hook_active=True)
    assert r1 and r2, "le second arret, sans consultation, doit etre refuse aussi"


def test_plafond_atteint_signale_et_libere(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "ETAT_ABSENCE", tmp_path / "absence.json")
    alertes = []
    monkeypatch.setattr(S, "_alerter_owner", lambda msg: alertes.append(msg))
    raisons = [S.relance_absence("s2", AFFIRMATION, [], stop_hook_active=True) for _ in range(S.MAX_RELANCES_ABSENCE + 1)]
    assert all(raisons[:S.MAX_RELANCES_ABSENCE]) and raisons[-1] is None
    assert alertes, "le plafond atteint doit etre signale a l'owner, jamais avale"


def test_autres_formes_d_absence_reconnues():
    for phrase in ("Aucun organe ne fait cela.", "Ce module n'existe pas.", "Il n'existe aucun moyen de le faire."):
        assert S.decider_absence_non_consultee(phrase, []), phrase
