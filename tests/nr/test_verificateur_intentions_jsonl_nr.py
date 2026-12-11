"""NR L2-quater : `_enonces` ne retient que ce que l'owner a TAPE -- exclusion par STRUCTURE (balise, prefixe de
bloc, role), jamais par mots-cles de prose. Les tours sont des JSONL factices rendus comme l'indexeur les rend.
"""
# pylint: disable=wrong-import-position,protected-access,import-error
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_intent_verifier as V  # noqa: E402

_PHRASE = "Corrige la regle de quota dans le routeur"


def _lire_jsonl(chemin):
    """Entrees JSON d'un fichier JSONL (lignes vides ou invalides ignorees)."""
    entrees = []
    for ligne in Path(chemin).read_text(encoding="utf-8").splitlines():
        ligne = ligne.strip()
        if not ligne:
            continue
        try:
            entrees.append(json.loads(ligne))
        except json.JSONDecodeError:
            continue
    return entrees


def _textes(bloc):
    """Enonces retenus par le chemin reel `_traiter_tour_owner` pour un tour owner."""
    vus: dict = {}
    V._traiter_tour_owner(vus, bloc, None, re.compile(r"(?!x)x"), surface="conv_claude", session="s1")
    return [v["texte"] for v in vus.values()]


def test_lire_jsonl_ignore_lignes_invalides(tmp_path):
    p = tmp_path / "s.jsonl"
    p.write_text('{"a": 1}\n\nnon json\n{"b": 2}\n', encoding="utf-8")
    assert _lire_jsonl(p) == [{"a": 1}, {"b": 2}]


def test_phrase_owner_simple_conservee():
    assert any(_PHRASE in t for t in _textes(_PHRASE + "."))


def test_system_reminder_exclu_phrase_autour_gardee():
    bloc = "<system-reminder>Note: hub is checking, Je vérifie par task_id</system-reminder>\n" + _PHRASE + "."
    out = _textes(bloc)
    assert any(_PHRASE in t for t in out)
    assert not any("hub is checking" in t for t in out)


def test_system_reminder_seul_ne_donne_rien():
    assert _textes("<system-reminder>Je vérifie que ce n'est pas ma requête qui tronque</system-reminder>") == []


def test_task_notification_exclue():
    assert _textes("<task-notification>Je vérifie par task_id terminé avec succes</task-notification>") == []


def test_sortie_de_hook_exclue():
    bloc = ("<user-prompt-submit-hook>anchor_solution -> {'ok': True, 'rien': 1}</user-prompt-submit-hook>\n"
            + _PHRASE + ".")
    out = _textes(bloc)
    assert any(_PHRASE in t for t in out)
    assert not any("anchor_solution" in t for t in out)


def test_balise_non_fermee_coupe_jusqu_a_la_fin():
    assert _textes("<system-reminder>Réponse réelle du hub : GATE_DENIED: ring:ring 4 <= requis") == []


def test_recap_exclu():
    assert _textes("※ recap: Objectif : faire passer la suite de tests du routeur") == []


def test_resume_de_compaction_exclu():
    assert _textes("This session is being continued from a previous conversation that ran out of context.") == []


def test_questions_repondues_garde_seulement_la_reponse():
    bloc = 'Your questions have been answered: "Veux-tu vraiment relancer le service maintenant ?"="Mets le service en production"'
    out = _textes(bloc)
    assert any("Mets le service en production" in t for t in out)
    assert not any("Veux-tu vraiment" in t for t in out)


def test_questions_repondues_plusieurs_paires():
    bloc = ('Your questions have been answered: "Quelle branche utiliser pour ce correctif ?"="Garde la branche alpha", '
            '"Quel niveau de log activer ?"="Mets le niveau debug partout"')
    out = _textes(bloc)
    assert any("Garde la branche alpha" in t for t in out)
    assert any("Mets le niveau debug partout" in t for t in out)
    assert not any("Quelle branche" in t or "Quel niveau" in t for t in out)


def test_epurer_ne_filtre_pas_la_prose_par_mots_cles():
    """Une phrase d'owner qui dit « Je vérifie » reste conservee : exclusion par structure seulement."""
    phrase = "Je vérifie que tu as bien corrigé le routeur de quota avant de fusionner"
    assert any("Je vérifie que tu as bien" in t for t in _textes(phrase + "."))


def test_pasted_content_garde_la_phrase_owner_autour():
    bloc = _PHRASE + ". <pasted_content>anchor_solution -> {'ok': True}</pasted_content>"
    out = _textes(bloc)
    assert any(_PHRASE in t for t in out)
    assert not any("anchor_solution" in t for t in out)
